from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from uuid import UUID

from app.core.errors import ForbiddenError


class Role(StrEnum):
    student = "student"
    mentor = "mentor"
    counselor = "counselor"
    employment_admin = "employment_admin"
    system_admin = "system_admin"
    admin = "admin"


@dataclass(frozen=True, slots=True)
class AccessContext:
    user_id: int | UUID
    role: Role


def ensure_roles(context: AccessContext, allowed_roles: set[Role]) -> None:
    if context.role not in allowed_roles:
        raise ForbiddenError("当前账号无权执行此操作")


class MentorRelationPolicy:
    @staticmethod
    def can_access(
        *,
        status: str,
        consent_status: str,
        valid_from: date,
        valid_to: date | None,
        access_scopes: list[str],
        data_categories: list[str],
        scope: str,
        category: str,
        on: date,
    ) -> bool:
        return (
            status == "ACTIVE"
            and consent_status == "ACTIVE"
            and valid_from <= on
            and (valid_to is None or valid_to >= on)
            and scope in access_scopes
            and category in data_categories
        )
