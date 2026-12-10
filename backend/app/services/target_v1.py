from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from app.core.errors import BizError, ForbiddenError
from app.repositories.resume_v1 import ResumeV1Repository
from app.repositories.target_v1 import TargetV1Record, TargetV1Repository
from app.services.events import EventService


class TargetV1Service:
    def __init__(
        self,
        repository: TargetV1Repository,
        competencies: ResumeV1Repository,
        events: EventService,
    ) -> None:
        self.repository = repository
        self.competencies = competencies
        self.events = events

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

    async def compare(self, student_id: int, target_ids: list[int]) -> list[dict]:
        profile = await self.competencies.current_profile(student_id)
        evidence_levels: dict[str, int] = {}
        if profile is not None:
            for evidence in profile.evidence:
                code = evidence["competency_code"]
                evidence_levels[code] = max(
                    evidence_levels.get(code, 0), int(evidence["demonstrated_level"])
                )
        result = []
        for target_id in target_ids:
            target = await self.get(target_id, False)
            requirements = []
            for requirement in target.requirements:
                level = evidence_levels.get(requirement["code"])
                required = int(requirement.get("required_level", 1))
                if level is None:
                    status = "UNKNOWN"
                elif level >= required:
                    status = "SATISFIED"
                elif requirement.get("hard") or requirement.get("category") == "HARD":
                    status = "HARD_UNMET"
                else:
                    status = "DEVELOPABLE_GAP"
                requirements.append({**requirement, "current_level": level, "status": status})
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
