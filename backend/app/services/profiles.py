from copy import deepcopy
from dataclasses import asdict
from uuid import UUID

from app.core.dependencies import CurrentUser
from app.core.errors import BizError, ForbiddenError
from app.domain.access import AccessContext, Role
from app.repositories.profiles import (
    ProfileRepository,
    StudentProfileRecord,
    V1ProfileRepository,
    V1StudentProfileRecord,
)
from app.schemas.profile import ProfileUpdate, StudentProfileUpdate
from app.services.events import EventService


class ProfileService:
    def __init__(self, repository: ProfileRepository) -> None:
        self.repository = repository

    async def get(self, context: AccessContext, student_id: UUID) -> StudentProfileRecord:
        if context.role is not Role.student or context.user_id != student_id:
            raise ForbiddenError("完整学生档案仅限本人访问")
        profile = await self.repository.get(student_id)
        return profile or StudentProfileRecord(student_id=student_id)

    async def update_own(
        self, context: AccessContext, payload: ProfileUpdate
    ) -> StudentProfileRecord:
        if context.role is not Role.student:
            raise ForbiddenError("只有学生可以修改本人档案")
        profile = StudentProfileRecord(student_id=context.user_id, **payload.model_dump())
        await self.repository.save(profile)
        return profile


class StudentProfileService:
    def __init__(self, repository: V1ProfileRepository, events: EventService) -> None:
        self.repository = repository
        self.events = events

    async def get_own(self, user: CurrentUser) -> V1StudentProfileRecord:
        student_id = self._student_id(user)
        profile = await self.repository.get(student_id)
        if profile is None:
            raise ForbiddenError("学生档案尚未初始化")
        return profile

    async def update_own(
        self,
        user: CurrentUser,
        payload: StudentProfileUpdate,
        *,
        trace_id: str,
    ) -> V1StudentProfileRecord:
        profile = deepcopy(await self.get_own(user))
        before = self.snapshot(profile)
        nullable_fields = {
            "college_code",
            "major_code",
            "grade_level",
            "gpa_value",
            "rank_percent",
            "self_reflection",
        }
        json_defaults = {
            "constraints": {},
            "experiences": [],
            "skills": [],
            "career_preference": {},
        }
        for name, value in payload.model_dump(exclude_unset=True).items():
            if value is None and name in nullable_fields:
                setattr(profile, name, None)
            elif value is None and name in json_defaults:
                setattr(profile, name, json_defaults[name])
            elif value is not None:
                setattr(profile, name, value)
        if profile.gpa_value is not None and profile.gpa_value > profile.gpa_scale:
            raise BizError("VALIDATION_422", "GPA 不得超过满分值", 422)
        profile.profile_version += 1
        profile.profile_completeness = self._completeness(profile)
        saved = await self.repository.save(profile)
        after = self.snapshot(saved)
        await self.events.record(
            event_type="AUDIT",
            actor_id=saved.student_id,
            actor_role=user.role_code,
            module_code="M1",
            action_code="PROFILE_UPDATE",
            biz_type="student_profile",
            biz_id=saved.student_id,
            trace_id=trace_id,
            before_data=before,
            after_data=after,
        )
        return saved

    async def get_preferences(self, user: CurrentUser) -> dict:
        profile = await self.get_own(user)
        preference = dict(profile.career_preference or {})
        return {
            "career_preference": {
                key: value for key, value in preference.items() if not key.startswith("_")
            },
            "self_reflection": profile.self_reflection,
            "preference_version": profile.preference_version,
            "revision_note": preference.get("_revision_note"),
        }

    async def update_preferences(
        self, user: CurrentUser, payload: dict, trace_id: str
    ) -> dict:
        profile = deepcopy(await self.get_own(user))
        before = await self.get_preferences(user)
        if "career_preference" in payload:
            profile.career_preference = dict(payload["career_preference"] or {})
        preference = dict(profile.career_preference or {})
        preference["_revision_note"] = payload["revision_note"]
        profile.career_preference = preference
        if "self_reflection" in payload:
            profile.self_reflection = payload["self_reflection"]
        profile.preference_version = self._next_version(profile.preference_version)
        profile.profile_version += 1
        saved = await self.repository.save(profile)
        after = await self.get_preferences(user)
        await self.events.record(
            event_type="AUDIT",
            actor_id=saved.student_id,
            actor_role=user.role_code,
            module_code="M2",
            action_code="PREFERENCE_UPDATE",
            biz_type="student_profile",
            biz_id=saved.student_id,
            trace_id=trace_id,
            before_data=before,
            after_data=after,
        )
        return after

    @staticmethod
    def _next_version(version: str) -> str:
        try:
            return f"{int(version.split('.', 1)[0]) + 1}.0"
        except (TypeError, ValueError):
            return "1.0"

    @staticmethod
    def snapshot(profile: V1StudentProfileRecord) -> dict:
        data = asdict(profile)
        data["content_version"] = data.pop("profile_version")
        data["updated_at"] = profile.updated_at.isoformat()
        return data

    @staticmethod
    def _student_id(user: CurrentUser) -> int:
        if user.role_code != Role.student.value or not isinstance(user.user_id, int):
            raise ForbiddenError("只有学生可以访问本人档案")
        return user.user_id

    @staticmethod
    def _completeness(profile: V1StudentProfileRecord) -> float:
        values = (
            profile.college_code,
            profile.major_code,
            profile.grade_level,
            profile.gpa_value,
            profile.available_hours,
            profile.experiences,
            profile.skills,
            profile.career_preference,
        )
        completed = sum(value not in (None, "", [], {}) for value in values)
        return round(completed / len(values) * 100, 2)
