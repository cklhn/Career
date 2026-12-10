from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.v1.exploration import AssessmentRecord as AssessmentRecordModel
from app.models.v1.identity import SysDict


@dataclass(frozen=True, slots=True)
class ScaleSpec:
    scale_dict_id: int
    code: str
    name: str
    kind: str
    version: str
    questions: tuple[dict, ...]
    scoring_rule: dict = field(default_factory=dict)


@dataclass(slots=True)
class AssessmentDraft:
    record_id: int
    student_id: int
    scale_dict_id: int
    scale_version: str
    record_status: str = "DRAFT"
    answers: dict[str, int] = field(default_factory=dict)
    answered_count: int = 0
    progress_percent: float = 0.0
    dimension_scores: dict[str, float] = field(default_factory=dict)
    report_snapshot: dict = field(default_factory=dict)
    idempotency_key: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    submitted_at: datetime | None = None
    visibility: str = "PRIVATE"
    student_feedback: str | None = None
    feedback_action: str | None = None


class AssessmentV1Repository(Protocol):
    async def list_scales(self) -> list[ScaleSpec]: ...
    async def get_scale(self, scale_dict_id: int) -> ScaleSpec | None: ...
    async def start(self, student_id: int, scale: ScaleSpec) -> AssessmentDraft: ...
    async def get(self, record_id: int) -> AssessmentDraft | None: ...
    async def save(self, record: AssessmentDraft) -> AssessmentDraft: ...
    async def find_by_key(self, student_id: int, key: str) -> AssessmentDraft | None: ...
    async def list_for_student(self, student_id: int) -> list[AssessmentDraft]: ...


class InMemoryAssessmentV1Repository:
    def __init__(self, scales: list[ScaleSpec]) -> None:
        self.scales = {item.scale_dict_id: item for item in scales}
        self.records: dict[int, AssessmentDraft] = {}
        self.next_id = 1

    async def list_scales(self) -> list[ScaleSpec]:
        return list(self.scales.values())

    async def get_scale(self, scale_dict_id: int) -> ScaleSpec | None:
        return self.scales.get(scale_dict_id)

    async def start(self, student_id: int, scale: ScaleSpec) -> AssessmentDraft:
        for item in self.records.values():
            if (
                item.student_id == student_id
                and item.scale_dict_id == scale.scale_dict_id
                and item.record_status == "DRAFT"
            ):
                return item
        record = AssessmentDraft(self.next_id, student_id, scale.scale_dict_id, scale.version)
        self.records[record.record_id] = record
        self.next_id += 1
        return record

    async def get(self, record_id: int) -> AssessmentDraft | None:
        return self.records.get(record_id)

    async def save(self, record: AssessmentDraft) -> AssessmentDraft:
        self.records[record.record_id] = record
        return record

    async def find_by_key(self, student_id: int, key: str) -> AssessmentDraft | None:
        return next(
            (
                item
                for item in self.records.values()
                if item.student_id == student_id and item.idempotency_key == key
            ),
            None,
        )

    async def list_for_student(self, student_id: int) -> list[AssessmentDraft]:
        return [item for item in self.records.values() if item.student_id == student_id]


class SqlAlchemyAssessmentV1Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_scales(self) -> list[ScaleSpec]:
        rows = (
            await self.session.scalars(
                select(SysDict)
                .where(
                    SysDict.dict_type == "SCALE",
                    SysDict.status == "ACTIVE",
                    SysDict.is_current.is_(True),
                )
                .order_by(SysDict.sort_no, SysDict.dict_id)
            )
        ).all()
        return [_scale_from_model(item) for item in rows]

    async def get_scale(self, scale_dict_id: int) -> ScaleSpec | None:
        model = await self.session.get(SysDict, scale_dict_id)
        if model is None or model.dict_type != "SCALE" or model.status != "ACTIVE":
            return None
        return _scale_from_model(model)

    async def start(self, student_id: int, scale: ScaleSpec) -> AssessmentDraft:
        model = await self.session.scalar(
            select(AssessmentRecordModel).where(
                AssessmentRecordModel.student_id == student_id,
                AssessmentRecordModel.scale_dict_id == scale.scale_dict_id,
                AssessmentRecordModel.record_status == "DRAFT",
            )
        )
        if model is None:
            model = AssessmentRecordModel(
                student_id=student_id,
                scale_dict_id=scale.scale_dict_id,
                scale_version=scale.version,
                started_at=datetime.now(UTC),
            )
            self.session.add(model)
            await self.session.commit()
            await self.session.refresh(model)
        return _record_from_model(model)

    async def get(self, record_id: int) -> AssessmentDraft | None:
        return _record_from_model(await self.session.get(AssessmentRecordModel, record_id))

    async def save(self, record: AssessmentDraft) -> AssessmentDraft:
        model = await self.session.get(AssessmentRecordModel, record.record_id)
        if model is None:
            raise RuntimeError("测评记录不存在")
        for name in (
            "record_status",
            "answers",
            "answered_count",
            "dimension_scores",
            "report_snapshot",
            "idempotency_key",
            "started_at",
            "submitted_at",
            "visibility",
            "student_feedback",
            "feedback_action",
        ):
            setattr(model, name, getattr(record, name))
        model.progress_percent = Decimal(str(record.progress_percent))
        await self.session.flush()
        await self.session.refresh(model)
        return _record_from_model(model)

    async def find_by_key(self, student_id: int, key: str) -> AssessmentDraft | None:
        model = await self.session.scalar(
            select(AssessmentRecordModel).where(
                AssessmentRecordModel.student_id == student_id,
                AssessmentRecordModel.idempotency_key == key,
            )
        )
        return _record_from_model(model)

    async def list_for_student(self, student_id: int) -> list[AssessmentDraft]:
        rows = (
            await self.session.scalars(
                select(AssessmentRecordModel)
                .where(AssessmentRecordModel.student_id == student_id)
                .order_by(AssessmentRecordModel.created_at.desc())
            )
        ).all()
        return [_record_from_model(item) for item in rows if item is not None]


def _scale_from_model(model: SysDict) -> ScaleSpec:
    extra = model.extra or {}
    return ScaleSpec(
        scale_dict_id=model.dict_id,
        code=model.item_code,
        name=model.item_name,
        kind=extra.get("kind", "general"),
        version=model.version_no,
        questions=tuple(extra.get("questions", [])),
        scoring_rule=extra.get("scoring_rule", {}),
    )


def _record_from_model(model: AssessmentRecordModel | None) -> AssessmentDraft | None:
    if model is None:
        return None
    return AssessmentDraft(
        record_id=model.record_id,
        student_id=model.student_id,
        scale_dict_id=model.scale_dict_id,
        scale_version=model.scale_version,
        record_status=model.record_status,
        answers=dict(model.answers or {}),
        answered_count=model.answered_count,
        progress_percent=float(model.progress_percent),
        dimension_scores=dict(model.dimension_scores or {}),
        report_snapshot=dict(model.report_snapshot or {}),
        idempotency_key=model.idempotency_key,
        started_at=model.started_at,
        submitted_at=model.submitted_at,
        visibility=model.visibility,
        student_feedback=model.student_feedback,
        feedback_action=model.feedback_action,
    )
