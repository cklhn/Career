from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from app.core.errors import BizError, ForbiddenError
from app.repositories.resume_v1 import ResumeV1Repository
from app.repositories.target_v1 import TargetV1Record, TargetV1Repository
from app.services.events import EventService

COMPETENCY_LABELS: dict[str, str] = {
    "programming": "编程开发",
    "data_analysis": "数据分析",
    "communication": "沟通协作",
    "project_execution": "项目执行",
    "research_analysis": "科研与算法分析",
    "product_requirements": "产品需求分析",
}

SKILL_KEYWORD_TO_COMPETENCY: dict[str, tuple[str, ...]] = {
    "programming": (
        "python",
        "java",
        "c++",
        "golang",
        "go",
        "javascript",
        "typescript",
        "vue",
        "react",
        "fastapi",
        "spring",
        "node",
        "编程",
        "开发",
        "后端",
        "前端",
        "全栈",
        "代码",
        "软件",
    ),
    "data_analysis": (
        "sql",
        "excel",
        "pandas",
        "numpy",
        "tableau",
        "bi",
        "数据",
        "统计",
        "可视化",
        "数仓",
        "mysql",
        "postgres",
    ),
    "research_analysis": (
        "算法",
        "机器学习",
        "深度学习",
        "pytorch",
        "tensorflow",
        "大模型",
        "llm",
        "nlp",
        "cv",
        "科研",
        "论文",
        "建模",
        "数学建模",
        "acm",
    ),
    "product_requirements": (
        "产品",
        "需求",
        "原型",
        "prd",
        "axure",
        "figma",
        "交互",
        "竞品",
        "用户研究",
        "策划",
    ),
    "communication": (
        "沟通",
        "协作",
        "演讲",
        "答辩",
        "英语",
        "雅思",
        "托福",
        "主持",
        "团队",
        "运营",
        "表达",
        "写作",
    ),
    "project_execution": (
        "项目",
        "敏捷",
        "git",
        "docker",
        "linux",
        "部署",
        "运维",
        "测试",
        "竞赛",
        "管理",
        "交付",
    ),
}

TARGET_ASSESSMENT_HINTS: dict[str, dict[str, tuple[str, ...]]] = {
    "software-engineer": {"interests": ("I", "R", "C"), "values": ("成长成就", "自主性", "人际协作")},
    "data-analyst": {"interests": ("I", "C", "E"), "values": ("成长成就", "社会贡献", "稳定保障")},
    "product-manager": {"interests": ("E", "S", "I"), "values": ("自主性", "人际协作", "成长成就")},
    "algorithm-engineer": {"interests": ("I", "R", "C"), "values": ("成长成就", "自主性", "经济回报")},
    "domestic-cs-master": {"interests": ("I", "R", "C"), "values": ("成长成就", "稳定保障", "社会贡献")},
    "overseas-cs-msc": {"interests": ("I", "A", "E"), "values": ("成长成就", "自主性", "经济回报")},
}


def infer_competencies_from_skills(skills: list | None) -> dict[str, tuple[int, str]]:
    """将个人档案中自述技能映射为标准能力编码（保守估值 L2，提示建议简历核验）。"""
    inferred: dict[str, tuple[int, str]] = {}
    if not skills:
        return inferred
    for entry in skills:
        if isinstance(entry, dict):
            raw_text = str(entry.get("name") or entry.get("code") or "").strip()
            raw_level = int(entry.get("level") or 2)
        else:
            raw_text = str(entry).strip()
            raw_level = 2
        if not raw_text:
            continue
        lower = raw_text.lower()
        level = max(1, min(3, raw_level))
        if lower in COMPETENCY_LABELS:
            inferred[lower] = (max(inferred.get(lower, (0, ""))[0], level), f"个人档案技能「{raw_text}」（建议上传简历核验）")
            continue
        for code, keywords in SKILL_KEYWORD_TO_COMPETENCY.items():
            if any(kw in lower for kw in keywords):
                prev_lvl = inferred.get(code, (0, ""))[0]
                if level >= prev_lvl:
                    inferred[code] = (level, f"个人档案技能「{raw_text}」（建议上传简历核验）")
    return inferred


class TargetV1Service:
    def __init__(
        self,
        repository: TargetV1Repository,
        competencies: ResumeV1Repository,
        events: EventService,
        *,
        profiles=None,
        assessments=None,
    ) -> None:
        self.repository = repository
        self.competencies = competencies
        self.events = events
        self.profiles = profiles
        self.assessments = assessments

    async def search(
        self,
        target_type: str | None,
        category: str | None,
        keyword: str | None,
        include_drafts: bool,
    ) -> list[TargetV1Record]:
        items = await self.repository.search(target_type, category, keyword)
        return items if include_drafts else [item for item in items if item.status == "PUBLISHED"]

    async def get(self, target_id: int, include_drafts: bool) -> TargetV1Record:
        item = await self.repository.get(target_id)
        if item is None or (not include_drafts and item.status != "PUBLISHED"):
            raise BizError("TARGET_NOT_FOUND", "目标不存在或未发布", 404)
        return item

    async def create(self, payload: dict, operator: int, role: str, trace_id: str):
        self._admin(role)
        if await self.repository.code_version_exists(
            payload["target_code"], payload.get("version_no", "1.0")
        ):
            raise BizError("TARGET_VERSION_CONFLICT", "目标编码与版本已存在", 409)
        item = await self.repository.save(TargetV1Record(target_id=0, **payload))
        await self._event(item, operator, role, "TARGET_CREATE", trace_id)
        return item

    async def update(
        self, target_id: int, payload: dict, operator: int, role: str, trace_id: str
    ) -> TargetV1Record:
        self._admin(role)
        item = await self.get(target_id, True)
        if item.status == "PUBLISHED" and any(
            key in payload for key in {"target_code", "version_no", "requirements"}
        ):
            raise BizError("TARGET_STATE_CONFLICT", "已发布版本的核心要求不可直接修改", 409)
        for key, value in payload.items():
            setattr(item, key, value)
        saved = await self.repository.save(item)
        await self._event(saved, operator, role, "TARGET_UPDATE", trace_id)
        return saved

    async def change_status(
        self, target_id: int, new_status: str, operator: int, role: str, trace_id: str
    ) -> TargetV1Record:
        self._admin(role)
        item = await self.get(target_id, True)
        if new_status == "PUBLISHED" and (
            not item.requirements or not item.source_name or item.verified_at is None
        ):
            raise BizError("TARGET_PUBLISH_INVALID", "发布前必须完善要求、来源和核验时间", 422)
        item.status = new_status
        saved = await self.repository.save(item)
        await self._event(saved, operator, role, "TARGET_STATUS_CHANGE", trace_id)
        return saved

    async def _collect_evidence(self, student_id: int) -> dict[str, tuple[int, str]]:
        evidence_levels: dict[str, tuple[int, str]] = {}
        # 1. 优先读取能力画像中已确认的简历强证据
        profile = await self.competencies.current_profile(student_id)
        if profile is not None:
            for evidence in profile.evidence:
                code = str(evidence.get("competency_code") or "")
                lvl = int(evidence.get("demonstrated_level") or 0)
                if code and lvl > evidence_levels.get(code, (0, ""))[0]:
                    evidence_levels[code] = (lvl, f"能力画像 V{profile.version_no}（简历核验）")
        # 2. 兜底读取已确认但尚未点“更新能力画像”的简历证据，避免状态不同步
        docs = await self.competencies.list_documents(student_id)
        for doc in docs:
            if doc.parse_status != "CONFIRMED":
                continue
            for item in doc.parsed_items:
                if not item.get("confirmed") or item.get("demonstrated_level") is None:
                    continue
                code = str(item.get("competency_code") or "")
                lvl = int(item["demonstrated_level"])
                if code and lvl > evidence_levels.get(code, (0, ""))[0]:
                    evidence_levels[code] = (lvl, f"已确认简历《{doc.file_name}》")
        # 3. 对于仍缺失的能力项，参考学生个人档案自述技能做保守映射
        if self.profiles is not None:
            student_prof = await self.profiles.get(student_id)
            if student_prof is not None and student_prof.skills:
                for code, (lvl, src) in infer_competencies_from_skills(student_prof.skills).items():
                    if code not in evidence_levels:
                        evidence_levels[code] = (lvl, src)
        return evidence_levels

    async def _assessment_signals(self, student_id: int) -> dict:
        if self.assessments is None:
            return {"has_assessment": False, "interests": [], "values": [], "traits": []}
        records = await self.assessments.list_for_student(student_id)
        submitted = [r for r in records if r.record_status == "SUBMITTED"]
        if not submitted:
            return {"has_assessment": False, "interests": [], "values": [], "traits": []}
        scales = {s.scale_dict_id: s for s in await self.assessments.list_scales()}
        signals: dict[str, list[str]] = {"interests": [], "values": [], "traits": []}
        for rec in submitted:
            scale = scales.get(rec.scale_dict_id)
            kind = scale.kind if scale else ""
            top = list((rec.report_snapshot or {}).get("top_dimensions") or [])
            if not top and rec.dimension_scores:
                top = sorted(
                    rec.dimension_scores, key=lambda k: (-float(rec.dimension_scores[k]), k)
                )[:3]
            if kind == "interest" and not signals["interests"]:
                signals["interests"] = top
            elif kind == "work_values" and not signals["values"]:
                signals["values"] = top
            elif kind == "trait" and not signals["traits"]:
                signals["traits"] = top
        return {
            "has_assessment": bool(signals["interests"] or signals["values"] or signals["traits"]),
            **signals,
        }

    async def compare(self, student_id: int, target_ids: list[int]) -> list[dict]:
        evidence_levels = await self._collect_evidence(student_id)
        signals = await self._assessment_signals(student_id)
        skill_names = {s["code"]: s["name"] for s in await self.repository.list_skills(None)}
        result = []
        for target_id in target_ids:
            target = await self.get(target_id, False)
            requirements = []
            for requirement in target.requirements:
                code = requirement["code"]
                label_name = skill_names.get(code) or COMPETENCY_LABELS.get(code) or code
                found = evidence_levels.get(code)
                level = found[0] if found else None
                evidence_source = found[1] if found else None
                required = int(requirement.get("required_level", 1))
                if level is None:
                    status = "UNKNOWN"
                    gap_hint = (
                        f"暂未查到「{label_name}」相关能力证据，系统按规范不记 0 分；"
                        "可前往「能力画像」上传简历确认或先在「个人档案」补充技能标签。"
                    )
                elif level >= required:
                    status = "SATISFIED"
                    gap_hint = f"当前证据等级 L{level} 已达到目标要求 L{required}。"
                elif requirement.get("hard") or requirement.get("category") == "HARD":
                    status = "HARD_UNMET"
                    gap_hint = f"属于硬性核心门槛：当前 L{level}，目标要求 L{required}，建议优先补齐。"
                else:
                    status = "DEVELOPABLE_GAP"
                    gap_hint = f"属于可发展差距：当前 L{level}，目标要求 L{required}，可通过阶段任务提升。"
                requirements.append(
                    {
                        **requirement,
                        "name": label_name,
                        "required_level": required,
                        "current_level": level,
                        "evidence_source": evidence_source,
                        "gap_hint": gap_hint,
                        "status": status,
                    }
                )
            hints = TARGET_ASSESSMENT_HINTS.get(target.target_code, {})
            target_interests = list(hints.get("interests", ()))
            target_values = list(hints.get("values", ()))
            matched_interests = [x for x in signals["interests"] if x in target_interests]
            matched_values = [x for x in signals["values"] if x in target_values]
            if signals["has_assessment"]:
                parts = []
                if matched_interests:
                    parts.append(f"兴趣倾向命中 {'/'.join(matched_interests)}")
                if matched_values:
                    parts.append(f"价值观契合 {'、'.join(matched_values)}")
                fit_summary = (
                    "；".join(parts) + "（仅作自我探索参考）"
                    if parts
                    else "你的高分兴趣/价值观与该目标典型画像侧重点略有差异，建议结合实践经历综合判断。"
                )
            else:
                fit_summary = "尚未完成职业测评，完成 RIASEC / 价值观测评后将自动呈现兴趣与价值观契合参考。"
            result.append(
                {
                    "target_id": target.target_id,
                    "target_type": target.target_type,
                    "target_name": target.target_name,
                    "category": target.category,
                    "org_name": target.org_name,
                    "salary_range": target.salary_range,
                    "location_scope": target.location_scope,
                    "source_name": target.source_name,
                    "verified_at": target.verified_at,
                    "is_stale": self._is_stale(target),
                    "materials": target.materials,
                    "deadlines": target.deadlines,
                    "assessment_fit": {
                        "has_assessment": signals["has_assessment"],
                        "target_interests": target_interests,
                        "student_top_interests": signals["interests"],
                        "matched_interests": matched_interests,
                        "target_values": target_values,
                        "student_top_values": signals["values"],
                        "matched_values": matched_values,
                        "summary": fit_summary,
                    },
                    "requirements": requirements,
                }
            )
        return result

    async def skills(self, prefix: str | None) -> list[dict]:
        return await self.repository.list_skills(prefix)

    @classmethod
    def _is_stale(cls, item: TargetV1Record) -> bool:
        if item.verified_at is None:
            return True
        verified = (
            item.verified_at
            if item.verified_at.tzinfo is not None
            else item.verified_at.replace(tzinfo=UTC)
        )
        return verified < datetime.now(UTC) - timedelta(days=365)

    @classmethod
    def snapshot(cls, item: TargetV1Record) -> dict:
        return {**asdict(item), "is_stale": cls._is_stale(item)}

    @staticmethod
    def _admin(role: str) -> None:
        if role not in {"employment_admin", "system_admin", "admin"}:
            raise ForbiddenError("只有管理员可以维护目标库")

    async def _event(
        self, item: TargetV1Record, operator: int, role: str, action: str, trace_id: str
    ) -> None:
        await self.events.record(
            event_type="AUDIT",
            actor_id=operator,
            actor_role=role,
            module_code="M4",
            action_code=action,
            biz_type="career_target",
            biz_id=item.target_id,
            trace_id=trace_id,
            after_data={"target_code": item.target_code, "status": item.status},
        )
