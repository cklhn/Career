from datetime import UTC, datetime

from app.core.errors import BizError, ForbiddenError
from app.repositories.assessment_v1 import AssessmentDraft, AssessmentV1Repository, ScaleSpec
from app.services.events import EventService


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

    async def start(self, student_id: int, scale_dict_id: int) -> AssessmentDraft:
        return await self.repository.start(student_id, await self.get_scale(scale_dict_id))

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
        if len(record.answers) != len(scale.questions):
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
        record.record_status = "SUBMITTED"
        record.dimension_scores = scores
        record.report_snapshot = {
            "dimension_scores": scores,
            "top_dimensions": top,
            "scale_version": scale.version,
            "scoring_version": scale.scoring_rule.get("version", "1.0"),
            "interpretation_version": "1.0",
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
