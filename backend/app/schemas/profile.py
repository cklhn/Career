from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class ProfileUpdate(BaseModel):
    department: str | None = Field(default=None, max_length=64)
    major: str | None = Field(default=None, max_length=64)
    grade_level: str | None = Field(default=None, max_length=16)
    gpa: float | None = Field(default=None, ge=0, le=5)
    available_hours: float = Field(default=0, ge=0, le=168)
    constraints: dict[str, Any] = Field(default_factory=dict)


class ProfileResponse(ProfileUpdate):
    student_id: UUID


class StudentProfileUpdate(BaseModel):
    college_code: str | None = Field(default=None, max_length=64)
    major_code: str | None = Field(default=None, max_length=64)
    grade_level: str | None = Field(default=None, max_length=16)
    degree_level: str | None = Field(default=None, max_length=16)
    gpa_value: float | None = Field(default=None, ge=0)
    gpa_scale: float | None = Field(default=None, gt=0)
    rank_percent: float | None = Field(default=None, ge=0, le=100)
    available_hours: float | None = Field(default=None, ge=0, le=168)
    constraints: dict[str, Any] | None = None
    experiences: list[dict[str, Any]] | None = None
    skills: list[dict[str, Any]] | None = None
    career_preference: dict[str, Any] | None = None
    self_reflection: str | None = None
    contact_visibility: str | None = Field(default=None, max_length=16)
    consent_status: str | None = Field(default=None, max_length=16)


class StudentProfileResponse(StudentProfileUpdate):
    student_id: int
    student_no: str
    cohort_year: int
    profile_completeness: float
    content_version: int
    preference_version: str
    updated_at: datetime
