from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol
from uuid import uuid4

from sqlalchemy import func, select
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
    description: str = ""
    status: str = "ACTIVE"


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
    async def list_all_scales(self) -> list[ScaleSpec]: ...
    async def get_scale(self, scale_dict_id: int) -> ScaleSpec | None: ...
    async def get_scale_any(self, scale_dict_id: int) -> ScaleSpec | None: ...
    async def create_scale(
        self,
        *,
        code: str,
        name: str,
        kind: str,
        description: str,
        questions: list[dict],
        scoring_rule: dict,
    ) -> ScaleSpec: ...
    async def update_scale(
        self,
        scale_dict_id: int,
        *,
        name: str | None = None,
        kind: str | None = None,
        description: str | None = None,
        questions: list[dict] | None = None,
        status: str | None = None,
        change_note: str | None = None,
    ) -> ScaleSpec | None: ...
    async def delete_scale(self, scale_dict_id: int) -> dict | None: ...
    async def start(self, student_id: int, scale: ScaleSpec) -> AssessmentDraft: ...
    async def get(self, record_id: int) -> AssessmentDraft | None: ...
    async def save(self, record: AssessmentDraft) -> AssessmentDraft: ...
    async def find_by_key(self, student_id: int, key: str) -> AssessmentDraft | None: ...
    async def list_for_student(self, student_id: int) -> list[AssessmentDraft]: ...


def _normalize_questions(questions: list[dict]) -> tuple[dict, ...]:
    normalized = []
    for item in questions:
        qid = str(item.get("id") or uuid4())
        normalized.append(
            {
                "id": qid,
                "dimension": str(item["dimension"]).strip(),
                "prompt": str(item["prompt"]).strip(),
                "reverse": bool(item.get("reverse", False)),
                "options": list(item.get("options") or [1, 2, 3, 4, 5]),
            }
        )
    return tuple(normalized)


def _bump_version(version: str) -> str:
    parts = version.split(".")
    try:
        major = int(parts[0])
        minor = int(parts[1]) + 1 if len(parts) > 1 else 1
        return f"{major}.{minor}"
    except ValueError:
        return "1.1"


class InMemoryAssessmentV1Repository:
    def __init__(self, scales: list[ScaleSpec]) -> None:
        self.scales = {item.scale_dict_id: item for item in scales}
        self.records: dict[int, AssessmentDraft] = {}
        self.next_id = 1
        self.next_scale_id = max(self.scales.keys(), default=2000) + 1

    async def list_scales(self) -> list[ScaleSpec]:
        return [item for item in self.scales.values() if item.status == "ACTIVE"]

    async def list_all_scales(self) -> list[ScaleSpec]:
        return list(self.scales.values())

    async def get_scale(self, scale_dict_id: int) -> ScaleSpec | None:
        item = self.scales.get(scale_dict_id)
        if item is None or item.status != "ACTIVE":
            return None
        return item

    async def get_scale_any(self, scale_dict_id: int) -> ScaleSpec | None:
        return self.scales.get(scale_dict_id)

    async def create_scale(
        self,
        *,
        code: str,
        name: str,
        kind: str,
        description: str,
        questions: list[dict],
        scoring_rule: dict,
    ) -> ScaleSpec:
        scale_id = self.next_scale_id
        self.next_scale_id += 1
        spec = ScaleSpec(
            scale_dict_id=scale_id,
            code=code.upper(),
            name=name,
            kind=kind,
            version="1.0",
            questions=_normalize_questions(questions),
            scoring_rule=scoring_rule,
            description=description,
            status="ACTIVE",
        )
        self.scales[scale_id] = spec
        return spec

    async def update_scale(
        self,
        scale_dict_id: int,
        *,
        name: str | None = None,
        kind: str | None = None,
        description: str | None = None,
        questions: list[dict] | None = None,
        status: str | None = None,
        change_note: str | None = None,
    ) -> ScaleSpec | None:
        current = self.scales.get(scale_dict_id)
        if current is None:
            return None
        new_questions = (
            _normalize_questions(questions) if questions is not None else current.questions
        )
        new_version = _bump_version(current.version) if questions is not None else current.version
        updated = ScaleSpec(
            scale_dict_id=current.scale_dict_id,
            code=current.code,
            name=name if name is not None else current.name,
            kind=kind if kind is not None else current.kind,
            version=new_version,
            questions=new_questions,
            scoring_rule=current.scoring_rule,
            description=description if description is not None else current.description,
            status=status if status is not None else current.status,
        )
        self.scales[scale_dict_id] = updated
        return updated

    async def delete_scale(self, scale_dict_id: int) -> dict | None:
        current = self.scales.get(scale_dict_id)
        if current is None:
            return None
        has_records = any(r.scale_dict_id == scale_dict_id for r in self.records.values())
        if has_records:
            self.scales[scale_dict_id] = ScaleSpec(
                scale_dict_id=current.scale_dict_id,
                code=current.code,
                name=current.name,
                kind=current.kind,
                version=current.version,
                questions=current.questions,
                scoring_rule=current.scoring_rule,
                description=current.description,
                status="DISABLED",
            )
            return {"scale_dict_id": scale_dict_id, "deleted": True, "archived": True}
        del self.scales[scale_dict_id]
        return {"scale_dict_id": scale_dict_id, "deleted": True, "archived": False}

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

    async def list_all_scales(self) -> list[ScaleSpec]:
        rows = (
            await self.session.scalars(
                select(SysDict)
                .where(SysDict.dict_type == "SCALE")
                .order_by(SysDict.sort_no, SysDict.dict_id)
            )
        ).all()
        return [_scale_from_model(item) for item in rows]

    async def get_scale(self, scale_dict_id: int) -> ScaleSpec | None:
        model = await self.session.get(SysDict, scale_dict_id)
        if model is None or model.dict_type != "SCALE" or model.status != "ACTIVE":
            return None
        return _scale_from_model(model)

    async def get_scale_any(self, scale_dict_id: int) -> ScaleSpec | None:
        model = await self.session.get(SysDict, scale_dict_id)
        if model is None or model.dict_type != "SCALE":
            return None
        return _scale_from_model(model)

    async def create_scale(
        self,
        *,
        code: str,
        name: str,
        kind: str,
        description: str,
        questions: list[dict],
        scoring_rule: dict,
    ) -> ScaleSpec:
        max_sort = await self.session.scalar(
            select(func.coalesce(func.max(SysDict.sort_no), 0)).where(SysDict.dict_type == "SCALE")
        )
        normalized = list(_normalize_questions(questions))
        model = SysDict(
            dict_type="SCALE",
            item_code=code.upper(),
            item_name=name,
            sort_no=int(max_sort or 0) + 1,
            extra={
                "kind": kind,
                "description": description,
                "questions": normalized,
                "scoring_rule": scoring_rule,
            },
            status="ACTIVE",
            source_ref="管理员自定义套卷",
            version_no="1.0",
            is_current=True,
            effective_at=datetime.now(UTC),
            change_note="新建自定义测评套卷",
        )
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return _scale_from_model(model)

    async def update_scale(
        self,
        scale_dict_id: int,
        *,
        name: str | None = None,
        kind: str | None = None,
        description: str | None = None,
        questions: list[dict] | None = None,
        status: str | None = None,
        change_note: str | None = None,
    ) -> ScaleSpec | None:
        model = await self.session.get(SysDict, scale_dict_id)
        if model is None or model.dict_type != "SCALE":
            return None
        extra = dict(model.extra or {})
        if name is not None:
            model.item_name = name
        if kind is not None:
            extra["kind"] = kind
        if description is not None:
            extra["description"] = description
        if questions is not None:
            extra["questions"] = list(_normalize_questions(questions))
            model.version_no = _bump_version(model.version_no)
        if status is not None:
            model.status = status
            model.is_current = status == "ACTIVE"
        if change_note is not None:
            model.change_note = change_note
        model.extra = extra
        model.updated_at = datetime.now(UTC)
        await self.session.commit()
        await self.session.refresh(model)
        return _scale_from_model(model)

    async def delete_scale(self, scale_dict_id: int) -> dict | None:
        model = await self.session.get(SysDict, scale_dict_id)
        if model is None or model.dict_type != "SCALE":
            return None
        record_count = int(
            await self.session.scalar(
                select(func.count())
                .select_from(AssessmentRecordModel)
                .where(AssessmentRecordModel.scale_dict_id == scale_dict_id)
            )
            or 0
        )
        if record_count > 0:
            model.status = "DISABLED"
            model.is_current = False
            model.change_note = "管理员归档下架（保留历史测评快照）"
            model.updated_at = datetime.now(UTC)
            await self.session.commit()
            return {"scale_dict_id": scale_dict_id, "deleted": True, "archived": True}
        await self.session.delete(model)
        await self.session.commit()
        return {"scale_dict_id": scale_dict_id, "deleted": True, "archived": False}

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
        description=str(extra.get("description") or ""),
        status=model.status,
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
