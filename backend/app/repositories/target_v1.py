from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.v1.exploration import CareerTarget
from app.models.v1.identity import SysDict


@dataclass(slots=True)
class TargetV1Record:
    target_id: int
    target_type: str
    target_code: str
    target_name: str
    category: str | None = None
    org_name: str | None = None
    industry_code: str | None = None
    requirements: list[dict] = field(default_factory=list)
    materials: list[dict] = field(default_factory=list)
    deadlines: list[dict] = field(default_factory=list)
    location_scope: list[str] = field(default_factory=list)
    salary_range: str | None = None
    source_name: str = ""
    source_date: date | None = None
    verified_at: datetime | None = None
    academic_year: str | None = None
    version_no: str = "1.0"
    status: str = "DRAFT"
    source_type: str = "OFFICIAL"
    source_url: str | None = None
    collected_at: datetime | None = None
    requirement_version: str = "1.0"


class TargetV1Repository(Protocol):
    async def search(
        self, target_type: str | None, category: str | None, keyword: str | None
    ) -> list[TargetV1Record]: ...
    async def get(self, target_id: int) -> TargetV1Record | None: ...
    async def save(self, item: TargetV1Record) -> TargetV1Record: ...
    async def code_version_exists(
        self, code: str, version: str, excluding: int | None = None
    ) -> bool: ...
    async def list_skills(self, prefix: str | None) -> list[dict]: ...


class InMemoryTargetV1Repository:
    def __init__(self, targets: list[TargetV1Record], skills: list[dict]) -> None:
        self.targets = {item.target_id: item for item in targets}
        self.skills = skills
        self.next_id = max(self.targets, default=0) + 1

    async def search(
        self, target_type: str | None, category: str | None, keyword: str | None
    ) -> list[TargetV1Record]:
        query = (keyword or "").strip().lower()
        return [
            item
            for item in self.targets.values()
            if (not target_type or item.target_type == target_type)
            and (not category or item.category == category)
            and (not query or query in f"{item.target_name} {item.org_name or ''}".lower())
        ]

    async def get(self, target_id: int) -> TargetV1Record | None:
        return self.targets.get(target_id)

    async def save(self, item: TargetV1Record) -> TargetV1Record:
        if not item.target_id:
            item.target_id = self.next_id
            self.next_id += 1
        self.targets[item.target_id] = replace(item)
        return item

    async def code_version_exists(
        self, code: str, version: str, excluding: int | None = None
    ) -> bool:
        return any(
            item.target_code == code
            and item.version_no == version
            and item.target_id != excluding
            for item in self.targets.values()
        )

    async def list_skills(self, prefix: str | None) -> list[dict]:
        query = (prefix or "").lower()
        return [item for item in self.skills if not query or item["code"].lower().startswith(query)]


class SqlAlchemyTargetV1Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(
        self, target_type: str | None, category: str | None, keyword: str | None
    ) -> list[TargetV1Record]:
        statement = select(CareerTarget)
        if target_type:
            statement = statement.where(CareerTarget.target_type == target_type)
        if category:
            statement = statement.where(CareerTarget.category == category)
        if keyword and keyword.strip():
            pattern = f"%{keyword.strip()}%"
            statement = statement.where(
                or_(
                    CareerTarget.target_name.ilike(pattern),
                    CareerTarget.org_name.ilike(pattern),
                )
            )
        rows = (await self.session.scalars(statement.order_by(CareerTarget.target_name))).all()
        return [_record(item) for item in rows]

    async def get(self, target_id: int) -> TargetV1Record | None:
        return _record(await self.session.get(CareerTarget, target_id))

    async def save(self, item: TargetV1Record) -> TargetV1Record:
        model = await self.session.get(CareerTarget, item.target_id) if item.target_id else None
        if model is None:
            model = CareerTarget()
            self.session.add(model)
        for name in (
            "target_type",
            "target_code",
            "target_name",
            "category",
            "org_name",
            "industry_code",
            "requirements",
            "materials",
            "deadlines",
            "location_scope",
            "salary_range",
            "source_name",
            "source_date",
            "verified_at",
            "academic_year",
            "version_no",
            "status",
            "source_type",
            "source_url",
            "collected_at",
            "requirement_version",
        ):
            setattr(model, name, getattr(item, name))
        await self.session.flush()
        await self.session.refresh(model)
        return _record(model)

    async def code_version_exists(
        self, code: str, version: str, excluding: int | None = None
    ) -> bool:
        statement = select(CareerTarget.target_id).where(
            CareerTarget.target_code == code, CareerTarget.version_no == version
        )
        if excluding:
            statement = statement.where(CareerTarget.target_id != excluding)
        return await self.session.scalar(statement) is not None

    async def list_skills(self, prefix: str | None) -> list[dict]:
        statement = select(SysDict).where(
            SysDict.dict_type == "SKILL", SysDict.status == "ACTIVE"
        )
        if prefix:
            statement = statement.where(SysDict.item_code.ilike(f"{prefix}%"))
        rows = (await self.session.scalars(statement.order_by(SysDict.sort_no))).all()
        return [
            {
                "code": item.item_code,
                "name": item.item_name,
                "parent_code": item.parent_code,
                "prerequisites": (item.extra or {}).get("prerequisites", []),
            }
            for item in rows
        ]


def _record(model: CareerTarget | None) -> TargetV1Record | None:
    if model is None:
        return None
    return TargetV1Record(
        target_id=model.target_id,
        target_type=model.target_type,
        target_code=model.target_code,
        target_name=model.target_name,
        category=model.category,
        org_name=model.org_name,
        industry_code=model.industry_code,
        requirements=list(model.requirements or []),
        materials=list(model.materials or []),
        deadlines=list(model.deadlines or []),
        location_scope=list(model.location_scope or []),
        salary_range=model.salary_range,
        source_name=model.source_name,
        source_date=model.source_date,
        verified_at=model.verified_at,
        academic_year=model.academic_year,
        version_no=model.version_no,
        status=model.status,
        source_type=model.source_type,
        source_url=model.source_url,
        collected_at=model.collected_at,
        requirement_version=model.requirement_version,
    )
