from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.profile import StudentProfile
from app.models.v1.identity import StudentProfile as V1StudentProfile


@dataclass(slots=True)
class StudentProfileRecord:
    student_id: UUID
    department: str | None = None
    major: str | None = None
    grade_level: str | None = None
    gpa: float | None = None
    available_hours: float = 0
    constraints: dict[str, Any] = field(default_factory=dict)


class ProfileRepository(Protocol):
    async def get(self, student_id: UUID) -> StudentProfileRecord | None: ...
    async def save(self, profile: StudentProfileRecord) -> None: ...


class InMemoryProfileRepository:
    def __init__(self) -> None:
        self._records: dict[UUID, StudentProfileRecord] = {}

    async def get(self, student_id: UUID) -> StudentProfileRecord | None:
        return self._records.get(student_id)

    async def save(self, profile: StudentProfileRecord) -> None:
        self._records[profile.student_id] = profile


class SqlAlchemyProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, student_id: UUID) -> StudentProfileRecord | None:
        model = await self.session.get(StudentProfile, student_id)
        if model is None:
            return None
        return StudentProfileRecord(
            student_id=model.student_id,
            department=model.department,
            major=model.major,
            grade_level=model.grade_level,
            gpa=model.gpa,
            available_hours=model.available_hours,
            constraints=model.constraints,
        )

    async def save(self, profile: StudentProfileRecord) -> None:
        model = await self.session.get(StudentProfile, profile.student_id)
        if model is None:
            model = StudentProfile(student_id=profile.student_id)
            self.session.add(model)
        model.department = profile.department
        model.major = profile.major
        model.grade_level = profile.grade_level
        model.gpa = profile.gpa
        model.available_hours = profile.available_hours
        model.constraints = profile.constraints
        await self.session.commit()


@dataclass(slots=True)
class V1StudentProfileRecord:
    student_id: int
    student_no: str
    cohort_year: int
    college_code: str | None = None
    major_code: str | None = None
    grade_level: str | None = None
    degree_level: str = "BACHELOR"
    gpa_value: float | None = None
    gpa_scale: float = 5.0
    rank_percent: float | None = None
    available_hours: float = 10.0
    constraints: dict[str, Any] = field(default_factory=dict)
    profile_completeness: float = 0.0
    consent_status: str = "PENDING"
    profile_version: int = 1
    experiences: list[dict[str, Any]] = field(default_factory=list)
    skills: list[dict[str, Any]] = field(default_factory=list)
    contact_visibility: str = "MASKED"
    career_preference: dict[str, Any] = field(default_factory=dict)
    self_reflection: str | None = None
    preference_version: str = "1.0"
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class V1ProfileRepository(Protocol):
    async def get(self, student_id: int) -> V1StudentProfileRecord | None: ...

    async def save(self, profile: V1StudentProfileRecord) -> V1StudentProfileRecord: ...


class InMemoryV1ProfileRepository:
    def __init__(self) -> None:
        self._records: dict[int, V1StudentProfileRecord] = {}

    def add(self, profile: V1StudentProfileRecord) -> None:
        self._records[profile.student_id] = profile

    async def get(self, student_id: int) -> V1StudentProfileRecord | None:
        return self._records.get(student_id)

    async def save(self, profile: V1StudentProfileRecord) -> V1StudentProfileRecord:
        profile.updated_at = datetime.now(UTC)
        self._records[profile.student_id] = profile
        return profile


class V1SqlAlchemyProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, student_id: int) -> V1StudentProfileRecord | None:
        return _v1_to_record(await self.session.get(V1StudentProfile, student_id))

    async def save(self, profile: V1StudentProfileRecord) -> V1StudentProfileRecord:
        model = await self.session.get(V1StudentProfile, profile.student_id)
        if model is None:
            model = V1StudentProfile(
                student_id=profile.student_id,
                student_no=profile.student_no,
                cohort_year=profile.cohort_year,
            )
            self.session.add(model)
        for name in (
            "student_no",
            "cohort_year",
            "college_code",
            "major_code",
            "grade_level",
            "degree_level",
            "gpa_value",
            "gpa_scale",
            "rank_percent",
            "available_hours",
            "constraints",
            "profile_completeness",
            "consent_status",
            "profile_version",
            "experiences",
            "skills",
            "contact_visibility",
            "career_preference",
            "self_reflection",
            "preference_version",
        ):
            setattr(model, name, getattr(profile, name))
        await self.session.flush()
        await self.session.refresh(model)
        record = _v1_to_record(model)
        if record is None:
            raise RuntimeError("档案保存失败")
        return record


def _v1_to_record(model: V1StudentProfile | None) -> V1StudentProfileRecord | None:
    if model is None:
        return None
    return V1StudentProfileRecord(
        student_id=model.student_id,
        student_no=model.student_no,
        cohort_year=model.cohort_year,
        college_code=model.college_code,
        major_code=model.major_code,
        grade_level=model.grade_level,
        degree_level=model.degree_level,
        gpa_value=float(model.gpa_value) if model.gpa_value is not None else None,
        gpa_scale=float(model.gpa_scale),
        rank_percent=float(model.rank_percent) if model.rank_percent is not None else None,
        available_hours=float(model.available_hours),
        constraints=model.constraints or {},
        profile_completeness=float(model.profile_completeness),
        consent_status=model.consent_status,
        profile_version=model.profile_version,
        experiences=model.experiences or [],
        skills=model.skills or [],
        contact_visibility=model.contact_visibility,
        career_preference=model.career_preference or {},
        self_reflection=model.self_reflection,
        preference_version=model.preference_version,
        updated_at=model.updated_at,
    )
