from datetime import date, datetime

from pydantic import BaseModel, Field


class MentorRelationCreate(BaseModel):
    mentor_id: int
    student_id: int
    mentor_role: str = Field(max_length=16)
    access_scopes: list[str]
    valid_from: date
    valid_to: date | None = None
    data_categories: list[str]
    purpose: str = Field(min_length=1, max_length=255)


class MentorConsentUpdate(BaseModel):
    consent_status: str = Field(pattern="^(ACTIVE|REVOKED)$")
    reason: str | None = Field(default=None, max_length=255)


class MentorRelationResponse(MentorRelationCreate):
    relation_id: int
    assigned_by: int
    status: str
    consent_version: str
    consent_status: str
    granted_at: datetime
    revoked_at: datetime | None
    revoke_reason: str | None
    created_at: datetime
    updated_at: datetime


class AuditEventResponse(BaseModel):
    event_id: int | None
    event_type: str
    actor_id: int | None
    actor_role: str | None
    module_code: str | None
    action_code: str
    biz_type: str | None
    biz_id: int | None
    result: str
    trace_id: str | None
    from_status: str | None
    to_status: str | None
    reason: str | None
    created_at: datetime
