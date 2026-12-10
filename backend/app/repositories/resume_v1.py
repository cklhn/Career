from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.v1.exploration import CompetencyProfile, ResumeDocument


@dataclass(slots=True)
class ResumeDocumentRecord:
    document_id: int
    student_id: int
    file_name: str
    storage_key: str
    file_type: str
    file_size: int
    file_purpose: str | None = None
    parse_status: str = "QUEUED"
    parse_error: str | None = None
    parse_attempts: int = 0
    parsed_items: list[dict] = field(default_factory=list)
    extracted_text_hash: str | None = None
    item_count: int = 0
    confirmed_at: datetime | None = None


@dataclass(slots=True)
class CompetencyProfileRecord:
    profile_id: int
    student_id: int
    version_no: int
    dimension_scores: dict
    evidence: list[dict]
    coverage_rate: float
    rule_version: str
    created_reason: str
    is_current: bool
    evidence_count: int


class ResumeV1Repository(Protocol):
    async def create_document(self, item: ResumeDocumentRecord) -> ResumeDocumentRecord: ...
    async def get_document(self, document_id: int) -> ResumeDocumentRecord | None: ...
    async def save_document(self, item: ResumeDocumentRecord) -> ResumeDocumentRecord: ...
    async def list_documents(self, student_id: int) -> list[ResumeDocumentRecord]: ...
    async def current_profile(self, student_id: int) -> CompetencyProfileRecord | None: ...
    async def list_profiles(self, student_id: int) -> list[CompetencyProfileRecord]: ...
    async def add_profile(self, item: CompetencyProfileRecord) -> CompetencyProfileRecord: ...


class InMemoryResumeV1Repository:
    def __init__(self) -> None:
        self.documents: dict[int, ResumeDocumentRecord] = {}
        self.profiles: list[CompetencyProfileRecord] = []
        self.next_document_id = 1
        self.next_profile_id = 1

    async def create_document(self, item: ResumeDocumentRecord) -> ResumeDocumentRecord:
        item.document_id = self.next_document_id
        self.next_document_id += 1
        self.documents[item.document_id] = item
        return item

    async def get_document(self, document_id: int) -> ResumeDocumentRecord | None:
        return self.documents.get(document_id)

    async def save_document(self, item: ResumeDocumentRecord) -> ResumeDocumentRecord:
        self.documents[item.document_id] = item
        return item

    async def list_documents(self, student_id: int) -> list[ResumeDocumentRecord]:
        return [item for item in self.documents.values() if item.student_id == student_id]

    async def current_profile(self, student_id: int) -> CompetencyProfileRecord | None:
        return next(
            (item for item in reversed(self.profiles) if item.student_id == student_id), None
        )

    async def list_profiles(self, student_id: int) -> list[CompetencyProfileRecord]:
        return [item for item in self.profiles if item.student_id == student_id]

    async def add_profile(self, item: CompetencyProfileRecord) -> CompetencyProfileRecord:
        item.version_no = 1 + sum(
            profile.student_id == item.student_id for profile in self.profiles
        )
        for profile in self.profiles:
            if profile.student_id == item.student_id:
                profile.is_current = False
        item.profile_id = self.next_profile_id
        self.next_profile_id += 1
        self.profiles.append(item)
        return item


class SqlAlchemyResumeV1Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_document(self, item: ResumeDocumentRecord) -> ResumeDocumentRecord:
        model = ResumeDocument(
            student_id=item.student_id,
            file_name=item.file_name,
            storage_key=item.storage_key,
            file_type=item.file_type,
            file_size=item.file_size,
            file_purpose=item.file_purpose,
            parse_status=item.parse_status,
            parse_error=item.parse_error,
            parse_attempts=item.parse_attempts,
            parsed_items=item.parsed_items,
            extracted_text_hash=item.extracted_text_hash,
            item_count=item.item_count,
        )
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return _document(model)

    async def get_document(self, document_id: int) -> ResumeDocumentRecord | None:
        return _document(await self.session.get(ResumeDocument, document_id))

    async def save_document(self, item: ResumeDocumentRecord) -> ResumeDocumentRecord:
        model = await self.session.get(ResumeDocument, item.document_id)
        if model is None:
            raise RuntimeError("简历文档不存在")
        for name in (
            "file_purpose",
            "parse_status",
            "parse_error",
            "parse_attempts",
            "parsed_items",
            "extracted_text_hash",
            "item_count",
            "confirmed_at",
        ):
            setattr(model, name, getattr(item, name))
        await self.session.flush()
        await self.session.refresh(model)
        return _document(model)

    async def list_documents(self, student_id: int) -> list[ResumeDocumentRecord]:
        rows = (
            await self.session.scalars(
                select(ResumeDocument)
                .where(ResumeDocument.student_id == student_id)
                .order_by(ResumeDocument.created_at)
            )
        ).all()
        return [_document(item) for item in rows if item is not None]

    async def current_profile(self, student_id: int) -> CompetencyProfileRecord | None:
        model = await self.session.scalar(
            select(CompetencyProfile).where(
                CompetencyProfile.student_id == student_id,
                CompetencyProfile.is_current.is_(True),
            )
        )
        return _profile(model)

    async def list_profiles(self, student_id: int) -> list[CompetencyProfileRecord]:
        rows = (
            await self.session.scalars(
                select(CompetencyProfile)
                .where(CompetencyProfile.student_id == student_id)
                .order_by(CompetencyProfile.version_no)
            )
        ).all()
        return [_profile(item) for item in rows if item is not None]

    async def add_profile(self, item: CompetencyProfileRecord) -> CompetencyProfileRecord:
        await self.session.execute(
            update(CompetencyProfile)
            .where(CompetencyProfile.student_id == item.student_id)
            .values(is_current=False)
        )
        version = await self.session.scalar(
            select(func.max(CompetencyProfile.version_no)).where(
                CompetencyProfile.student_id == item.student_id
            )
        )
        model = CompetencyProfile(
            student_id=item.student_id,
            version_no=int(version or 0) + 1,
            dimension_scores=item.dimension_scores,
            evidence=item.evidence,
            coverage_rate=Decimal(str(item.coverage_rate)),
            rule_version=item.rule_version,
            created_reason=item.created_reason,
            is_current=True,
            evidence_count=item.evidence_count,
        )
        self.session.add(model)
        await self.session.flush()
        await self.session.refresh(model)
        return _profile(model)


def _document(model: ResumeDocument | None) -> ResumeDocumentRecord | None:
    if model is None:
        return None
    return ResumeDocumentRecord(
        document_id=model.document_id,
        student_id=model.student_id,
        file_name=model.file_name,
        storage_key=model.storage_key,
        file_type=model.file_type,
        file_size=model.file_size,
        file_purpose=model.file_purpose,
        parse_status=model.parse_status,
        parse_error=model.parse_error,
        parse_attempts=model.parse_attempts,
        parsed_items=list(model.parsed_items or []),
        extracted_text_hash=model.extracted_text_hash,
        item_count=model.item_count,
        confirmed_at=model.confirmed_at,
    )


def _profile(model: CompetencyProfile | None) -> CompetencyProfileRecord | None:
    if model is None:
        return None
    return CompetencyProfileRecord(
        profile_id=model.profile_id,
        student_id=model.student_id,
        version_no=model.version_no,
        dimension_scores=dict(model.dimension_scores),
        evidence=list(model.evidence or []),
        coverage_rate=float(model.coverage_rate),
        rule_version=model.rule_version,
        created_reason=model.created_reason,
        is_current=model.is_current,
        evidence_count=model.evidence_count,
    )
