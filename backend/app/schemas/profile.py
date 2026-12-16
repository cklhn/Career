from datetime import date, datetime
import re
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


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
    college_code: str | None = Field(default=None, max_length=50)
    major_code: str | None = Field(default=None, max_length=50)
    grade_level: str | None = Field(default=None, max_length=16)
    degree_level: str | None = Field(default=None, max_length=16)
    gpa_value: float | None = Field(default=None, ge=0)
    gpa_scale: float | None = Field(default=None, gt=0)
    rank_percent: float | None = Field(default=None, ge=0, le=100)
    available_hours: float | None = Field(default=None, ge=1, le=40)
    constraints: dict[str, Any] | None = None
    experiences: list[dict[str, Any]] | None = None
    skills: list[dict[str, Any]] | None = None
    career_preference: dict[str, Any] | None = None
    self_reflection: str | None = None
    contact_visibility: str | None = Field(default=None, max_length=16)
    consent_status: str | None = Field(default=None, max_length=16)

    @field_validator("grade_level")
    @classmethod
    def validate_grade_level(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        match = re.fullmatch(r"(\d+)级?", cleaned)
        if match:
            digits = match.group(1)
            current_year = date.today().year
            if len(digits) != 4 or not (2000 <= int(digits) <= current_year):
                raise ValueError(f"入学年份须在 2000 至 {current_year} 之间")
        return cleaned


class StudentProfileResponse(BaseModel):
    college_code: str | None = None
    major_code: str | None = None
    grade_level: str | None = None
    degree_level: str | None = None
    gpa_value: float | None = None
    gpa_scale: float | None = None
    rank_percent: float | None = None
    available_hours: float | None = None
    constraints: dict[str, Any] | None = None
    experiences: list[dict[str, Any]] | None = None
    skills: list[dict[str, Any]] | None = None
    career_preference: dict[str, Any] | None = None
    self_reflection: str | None = None
    contact_visibility: str | None = None
    consent_status: str | None = None
    student_id: int
    student_no: str
    cohort_year: int
    profile_completeness: float
    content_version: int
    preference_version: str
    updated_at: datetime
