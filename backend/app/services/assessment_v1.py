from datetime import UTC, datetime, timedelta

from app.core.errors import BizError, ForbiddenError
from app.repositories.assessment_v1 import AssessmentDraft, AssessmentV1Repository, ScaleSpec
from app.seed.assessments import DIMENSION_META
from app.services.events import EventService


def _build_interpretations(scores: dict[str, float], top: list[str]) -> tuple[list[dict], list[str]]:
    interpretations: list[dict] = []
    directions: list[str] = []
    for dim, score in sorted(scores.items(), key=lambda pair: (-pair[1], pair[0])):
        meta = DIMENSION_META.get(dim)
        if score >= 75:
            band = "高倾向"
        elif score >= 45:
            band = "中等倾向"
        else:
            band = "较低倾向"
        label = meta["label"] if meta else dim
        summary = (
            meta["summary"]
            if meta
            else f"你在「{dim}」维度得分为 {score}（{band}），建议结合实际课程与项目体验进一步验证。"
        )
        interpretations.append(
            {
                "dimension": dim,
                "label": label,
                "score": score,
                "band": band,
                "summary": summary,
            }
        )
        if dim in top and meta and meta.get("directions"):
            directions.append(f"{label}：{meta['directions']}")
    if not directions and top:
        directions.append(f"优势维度为 {'、'.join(top)}，建议优先在目标库检索与之契合的岗位或升学方向。")
    return interpretations, directions


class AssessmentV1Service:
    def __init__(self, repository: AssessmentV1Repository, events: EventService) -> None:
        self.repository = repository
        self.events = events

    async def list_scales(self) -> list[ScaleSpec]:
        return await self.repository.list_scales()

    async def get_scale(self, scale_dict_id: int) -> ScaleSpec:
        scale = await self.repository.get_scale(scale_dict_id)
        if scale is None:
            raise BizError("SCALE_NOT_FOUND", "量表不存在或未发布", 404)
        return scale

    # ---------------- Admin Custom Scale Management ----------------
    async def list_admin_scales(self, role: str) -> list[ScaleSpec]:
        self._system_admin(role)
        return await self.repository.list_all_scales()

    async def create_scale(
        self, role: str, actor_id: int, payload: dict, trace_id: str
    ) -> ScaleSpec:
        self._system_admin(role)
        code = payload["code"].strip().upper()
        existing = await self.repository.list_all_scales()
        if any(item.code.upper() == code and item.status == "ACTIVE" for item in existing):
            raise BizError("SCALE_CODE_CONFLICT", f"套卷编码 {code} 已存在，请更换编码", 409)
        questions = payload.get("questions") or []
        if not questions:
            raise BizError("SCALE_QUESTIONS_EMPTY", "测评套卷至少需要包含 1 道题目", 422)
        created = await self.repository.create_scale(
            code=code,
            name=payload["name"].strip(),
            kind=payload.get("kind", "custom").strip() or "custom",
            description=(payload.get("description") or "").strip(),
            questions=questions,
            scoring_rule={"version": "1.0", "method": "LIKERT"},
        )
        await self.events.record(
            event_type="AUDIT",
            actor_id=actor_id,
            actor_role=role,
            module_code="M10",
            action_code="SCALE_CREATE",
            biz_type="sys_dict",
            biz_id=created.scale_dict_id,
            trace_id=trace_id,
            after_data={
                "code": created.code,
                "name": created.name,
                "item_count": len(created.questions),
            },
        )
        return created

    async def update_scale(
        self, role: str, actor_id: int, scale_dict_id: int, payload: dict, trace_id: str
    ) -> ScaleSpec:
        self._system_admin(role)
        if "questions" in payload and payload["questions"] is not None:
            if len(payload["questions"]) == 0:
                raise BizError("SCALE_QUESTIONS_EMPTY", "测评套卷至少需要保留 1 道题目", 422)
        updated = await self.repository.update_scale(
            scale_dict_id,
            name=payload.get("name"),
            kind=payload.get("kind"),
            description=payload.get("description"),
            questions=payload.get("questions"),
            status=payload.get("status"),
            change_note=payload.get("change_note"),
        )
        if updated is None:
            raise BizError("SCALE_NOT_FOUND", "量表不存在", 404)
        await self.events.record(
            event_type="AUDIT",
            actor_id=actor_id,
            actor_role=role,
            module_code="M10",
            action_code="SCALE_UPDATE",
            biz_type="sys_dict",
            biz_id=updated.scale_dict_id,
            trace_id=trace_id,
            after_data={
                "name": updated.name,
                "version": updated.version,
                "status": updated.status,
                "item_count": len(updated.questions),
            },
        )
        return updated

    async def delete_scale(
        self, role: str, actor_id: int, scale_dict_id: int, trace_id: str
    ) -> dict:
        self._system_admin(role)
        result = await self.repository.delete_scale(scale_dict_id)
        if result is None:
            raise BizError("SCALE_NOT_FOUND", "量表不存在", 404)
        await self.events.record(
            event_type="AUDIT",
            actor_id=actor_id,
            actor_role=role,
            module_code="M10",
            action_code="SCALE_DELETE",
            biz_type="sys_dict",
            biz_id=scale_dict_id,
            trace_id=trace_id,
            after_data=result,
        )
        return result

    COOLDOWN_DAYS = 90

    # ---------------- Student Assessment Taking & Reports ----------------
    async def cooldown_map(self, student_id: int) -> dict[int, dict]:
        records = await self.repository.list_for_student(student_id)
        now = datetime.now(UTC)
        latest_submitted: dict[int, tuple[datetime, int]] = {}
        for rec in records:
            if rec.record_status != "SUBMITTED" or rec.submitted_at is None:
                continue
            ts = rec.submitted_at if rec.submitted_at.tzinfo else rec.submitted_at.replace(tzinfo=UTC)
            prev = latest_submitted.get(rec.scale_dict_id)
            if prev is None or ts > prev[0]:
                latest_submitted[rec.scale_dict_id] = (ts, rec.record_id)
        result: dict[int, dict] = {}
        for scale_id, (submitted_at, record_id) in latest_submitted.items():
            until = submitted_at + timedelta(days=self.COOLDOWN_DAYS)
            if now < until:
                delta = until - now
                remaining_days = max(1, delta.days + (1 if delta.seconds > 0 else 0))
                result[scale_id] = {
                    "in_cooldown": True,
                    "cooldown_until": until.isoformat(),
                    "cooldown_remaining_days": remaining_days,
                    "latest_record_id": record_id,
                }
        return result

    async def start(self, student_id: int, scale_dict_id: int) -> AssessmentDraft:
        scale = await self.get_scale(scale_dict_id)
        records = await self.repository.list_for_student(student_id)
        has_draft = any(
            rec.scale_dict_id == scale_dict_id and rec.record_status == "DRAFT"
            for rec in records
        )
        if not has_draft:
            cooldown = (await self.cooldown_map(student_id)).get(scale_dict_id)
            if cooldown is not None:
                raise BizError(
                    "ASSESSMENT_COOLDOWN",
                    f"该量表需间隔 {self.COOLDOWN_DAYS} 天才可重测，冷却期剩余 "
                    f"{cooldown['cooldown_remaining_days']} 天"
                    f"（预计可于 {cooldown['cooldown_until'][:10]} 重新作答）",
                    409,
                )
        return await self.repository.start(student_id, scale)

    async def save_answers(
        self, student_id: int, record_id: int, answers: dict[str, int], trace_id: str
    ) -> AssessmentDraft:
        record = await self._own(student_id, record_id)
        if record.record_status != "DRAFT":
            raise BizError("ASSESSMENT_STATE_CONFLICT", "已提交答卷不能修改", 409)
        scale = await self.get_scale(record.scale_dict_id)
        valid_ids = {str(item["id"]) for item in scale.questions}
        invalid_choice = any(value < 1 or value > 5 for value in answers.values())
        if not set(answers).issubset(valid_ids) or invalid_choice:
            raise BizError("ASSESSMENT_ANSWER_INVALID", "答题内容不合法", 422)
        record.answers.update(answers)
        record.answered_count = len(record.answers)
        record.progress_percent = round(record.answered_count * 100 / len(valid_ids), 2)
        saved = await self.repository.save(record)
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role="student",
            module_code="M2",
            action_code="ASSESSMENT_PROGRESS_SAVE",
            biz_type="assessment_record",
            biz_id=saved.record_id,
            trace_id=trace_id,
            after_data={
                "answered_count": saved.answered_count,
                "progress_percent": saved.progress_percent,
            },
        )
        return saved

    async def submit(
        self, student_id: int, record_id: int, key: str, trace_id: str
    ) -> AssessmentDraft:
        replay = await self.repository.find_by_key(student_id, key)
        if replay is not None:
            if replay.record_id != record_id:
                raise BizError("IDEMPOTENCY_CONFLICT", "幂等键对应其他答卷", 409)
            return replay
        record = await self._own(student_id, record_id)
        if record.record_status == "SUBMITTED":
            return record
        scale = await self.get_scale(record.scale_dict_id)
        valid_ids = {str(item["id"]) for item in scale.questions}
        if not valid_ids.issubset(set(record.answers)):
            raise BizError("ASSESSMENT_INCOMPLETE", "请完成全部题目后再提交", 422)
        totals: dict[str, list[int]] = {}
        for item in scale.questions:
            value = record.answers[str(item["id"])]
            if item.get("reverse"):
                value = 6 - value
            totals.setdefault(item["dimension"], []).append(value)
        scores = {
            name: round((sum(values) / len(values) - 1) * 25, 2)
            for name, values in totals.items()
        }
        top = sorted(scores, key=lambda name: (-scores[name], name))[:3]
        interpretations, directions = _build_interpretations(scores, top)
        record.record_status = "SUBMITTED"
        record.dimension_scores = scores
        record.report_snapshot = {
            "scale_name": scale.name,
            "scale_kind": scale.kind,
            "dimension_scores": scores,
            "top_dimensions": top,
            "dimension_interpretations": interpretations,
            "career_directions": directions,
            "planning_impact_summary": (
                f"本次《{scale.name}》结果（优势倾向：{'、'.join(top)}）已自动同步至你的生涯画像，"
                "将在「目标库对照」中呈现兴趣/价值观契合度，并在「DeepSeek 智能规划与 AI 对话」中作为个性化任务设计依据。"
            ),
            "scale_version": scale.version,
            "scoring_version": scale.scoring_rule.get("version", "1.0"),
            "interpretation_version": "2.0",
            "disclaimer": "结果用于自我探索，不代表能力，也不构成职业结论。",
            "data_date": datetime.now(UTC).date().isoformat(),
        }
        record.idempotency_key = key
        record.submitted_at = datetime.now(UTC)
        saved = await self.repository.save(record)
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role="student",
            module_code="M2",
            action_code="ASSESSMENT_SUBMIT",
            biz_type="assessment_record",
            biz_id=saved.record_id,
            trace_id=trace_id,
            after_data={"record_status": "SUBMITTED", "scale_version": scale.version},
            dedup_key=f"assessment:{key}",
        )
        return saved

    async def report(self, student_id: int, record_id: int) -> dict:
        record = await self._own(student_id, record_id)
        if record.record_status != "SUBMITTED":
            raise BizError("ASSESSMENT_NOT_SUBMITTED", "答卷尚未提交", 409)
        return {
            "record_id": record.record_id,
            **record.report_snapshot,
            "student_feedback": record.student_feedback,
            "feedback_action": record.feedback_action,
        }

    async def submit_feedback(
        self,
        student_id: int,
        record_id: int,
        feedback: str,
        action: str,
        trace_id: str,
    ) -> dict:
        record = await self._own(student_id, record_id)
        if record.record_status != "SUBMITTED":
            raise BizError("ASSESSMENT_NOT_SUBMITTED", "答卷尚未提交，无法提交反馈", 409)
        record.student_feedback = feedback
        record.feedback_action = action
        saved = await self.repository.save(record)
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role="student",
            module_code="M2",
            action_code="ASSESSMENT_FEEDBACK",
            biz_type="assessment_record",
            biz_id=saved.record_id,
            trace_id=trace_id,
            after_data={"feedback_action": action},
        )
        return {
            "record_id": saved.record_id,
            "student_feedback": saved.student_feedback,
            "feedback_action": saved.feedback_action,
        }

    async def history(self, student_id: int) -> list[AssessmentDraft]:
        return await self.repository.list_for_student(student_id)

    async def _own(self, student_id: int, record_id: int) -> AssessmentDraft:
        record = await self.repository.get(record_id)
        if record is None or record.student_id != student_id:
            raise ForbiddenError("无权访问该测评记录")
        return record

    @staticmethod
    def _system_admin(role: str) -> None:
        if role not in {"system_admin", "admin"}:
            raise ForbiddenError("仅系统管理员有权新增、编辑或删减测评套卷")
