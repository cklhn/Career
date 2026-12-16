from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from app.core.errors import BizError, ForbiddenError, PayloadTooLargeError
from app.repositories.resume_v1 import (
    CompetencyProfileRecord,
    ResumeDocumentRecord,
    ResumeV1Repository,
)
from app.services.events import EventService
from app.services.resumes import ResumeParser


class ResumeV1Service:
    MEDIA_TYPES = {
        ".md": {"text/markdown", "text/plain", "text/x-markdown", "application/octet-stream", ""},
        ".pdf": {"application/pdf"},
        ".docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
    }
    DIMENSION_MAP = {
        "professional_knowledge": {"programming", "data_analysis", "research_analysis"},
        "practical_research": {"data_analysis", "project_execution", "research_analysis"},
        "problem_solving": {"programming", "project_execution", "product_requirements"},
        "communication_collaboration": {"communication", "product_requirements"},
        "self_management": {"project_execution"},
    }
    DIMENSION_LABELS = {
        "professional_knowledge": "专业知识",
        "practical_research": "实践研究",
        "problem_solving": "问题解决",
        "communication_collaboration": "沟通协作",
        "self_management": "自我管理",
    }
    MIN_COVERAGE_RATE = 60.0

    def __init__(
        self,
        repository: ResumeV1Repository,
        files,
        parser: ResumeParser,
        events: EventService,
        max_bytes: int,
        agent=None,
    ) -> None:
        self.repository = repository
        self.files = files
        self.parser = parser
        self.events = events
        self.max_bytes = max_bytes
        self.agent = agent

    async def upload(
        self,
        student_id: int,
        file_name: str,
        media_type: str,
        content: bytes,
        purpose: str | None,
    ) -> ResumeDocumentRecord:
        if len(content) > self.max_bytes:
            raise PayloadTooLargeError("简历文件不能超过10 MB")
        suffix = Path(file_name).suffix.lower()
        if suffix not in self.MEDIA_TYPES:
            raise BizError("RESUME_FILE_INVALID", "仅支持PDF、DOCX和MD简历", 400)
        if media_type not in self.MEDIA_TYPES[suffix]:
            raise BizError("RESUME_FILE_INVALID", "文件扩展名与MIME类型不一致", 400)
        items = await self._parse_items(file_name, media_type, content)
        key = await self.files.save(content)
        return await self.repository.create_document(
            ResumeDocumentRecord(
                0,
                student_id,
                file_name,
                key,
                suffix.removeprefix("."),
                len(content),
                purpose,
                "PARSED",
                parse_attempts=1,
                parsed_items=items,
                extracted_text_hash=sha256(content).hexdigest(),
                item_count=len(items),
            )
        )

    async def list_documents(self, student_id: int) -> list[ResumeDocumentRecord]:
        return await self.repository.list_documents(student_id)

    async def retry(
        self, student_id: int, document_id: int, trace_id: str
    ) -> ResumeDocumentRecord:
        document = await self.get(student_id, document_id)
        if document.parse_status == "CONFIRMED":
            raise BizError("RESUME_STATE_CONFLICT", "已确认简历无需重新解析", 409)
        raw = await self.files.read(document.storage_key)
        if raw is None:
            raise BizError("RESUME_FILE_MISSING", "原简历文件不存在，请重新上传", 404)
        media = next(iter(self.MEDIA_TYPES.get(f".{document.file_type}", {"text/plain"})))
        document.parsed_items = await self._parse_items(document.file_name, media, raw)
        document.item_count = len(document.parsed_items)
        document.parse_attempts += 1
        document.parse_status = "PARSED"
        document.parse_error = None
        saved = await self.repository.save_document(document)
        await self._event(student_id, "RESUME_RETRY", saved, trace_id)
        return saved

    async def _parse_items(self, file_name: str, media_type: str, content: bytes) -> list[dict]:
        text = self.parser.extract_text(file_name, content)
        if self.agent is not None:
            ai_items, _model = await self.agent.extract_resume_items(text)
            if ai_items:
                return [
                    {
                        "item_id": str(uuid4()),
                        "type": item.get("type", "PROJECT"),
                        "competency_code": item.get("competency_code", "project_execution"),
                        "title": item.get("title", "能力经历"),
                        "org": item.get("org"),
                        "description": item.get("description", ""),
                        "demonstrated_level": item.get("demonstrated_level", 3),
                        "confidence": item.get("confidence", 0.8),
                        "low_confidence": float(item.get("confidence", 0.8)) < 0.6,
                        "confirmed": False,
                    }
                    for item in ai_items
                ]
        candidates = self.parser.parse(file_name, media_type, content)
        return [
            {
                "item_id": str(uuid4()),
                "type": "PROJECT",
                "competency_code": item.competency_code,
                "title": item.competency_code,
                "description": item.description,
                "demonstrated_level": None,
                "confidence": 0.75,
                "low_confidence": False,
                "confirmed": False,
            }
            for item in candidates
        ]

    async def get(self, student_id: int, document_id: int) -> ResumeDocumentRecord:
        item = await self.repository.get_document(document_id)
        if item is None or item.student_id != student_id:
            raise ForbiddenError("无权访问该简历文档")
        return item

    async def update_items(
        self, student_id: int, document_id: int, items: list[dict], trace_id: str
    ) -> ResumeDocumentRecord:
        document = await self.get(student_id, document_id)
        for item in items:
            level = item.get("demonstrated_level")
            if level is not None and (level < 1 or level > 5):
                raise BizError("RESUME_ITEM_INVALID", "能力等级必须在1到5之间", 422)
        document.parsed_items = items
        document.item_count = len(items)
        saved = await self.repository.save_document(document)
        await self._event(student_id, "RESUME_ITEMS_UPDATE", saved, trace_id)
        return saved

    async def confirm(
        self, student_id: int, document_id: int, trace_id: str
    ) -> ResumeDocumentRecord:
        document = await self.get(student_id, document_id)
        confirmed = [item for item in document.parsed_items if item.get("confirmed")]
        if not confirmed or any(item.get("demonstrated_level") is None for item in confirmed):
            raise BizError("RESUME_CONFIRM_INVALID", "请确认至少一条完整能力证据", 422)
        document.parse_status = "CONFIRMED"
        document.confirmed_at = datetime.now(UTC)
        saved = await self.repository.save_document(document)
        await self._event(student_id, "RESUME_CONFIRM", saved, trace_id)
        return saved

    async def current_profile(self, student_id: int) -> CompetencyProfileRecord:
        profile = await self.repository.current_profile(student_id)
        if profile is None:
            raise BizError("COMPETENCY_PROFILE_NOT_FOUND", "能力画像尚未生成", 404)
        return profile

    async def profile_history(self, student_id: int) -> list[CompetencyProfileRecord]:
        return await self.repository.list_profiles(student_id)

    async def compare_profiles(
        self, student_id: int, from_version: int, to_version: int
    ) -> dict:
        profiles = {item.version_no: item for item in await self.profile_history(student_id)}
        before = profiles.get(from_version)
        after = profiles.get(to_version)
        if before is None or after is None:
            raise BizError("COMPETENCY_VERSION_NOT_FOUND", "画像版本不存在", 404)
        changes = {
            name: {
                "before": before.dimension_scores.get(name, {}).get("score"),
                "after": after.dimension_scores.get(name, {}).get("score"),
            }
            for name in self.DIMENSION_MAP
        }
        return {
            "from_version": from_version,
            "to_version": to_version,
            "dimension_changes": changes,
            "evidence_count_change": after.evidence_count - before.evidence_count,
        }

    async def recompute(
        self, student_id: int, reason: str, trace_id: str
    ) -> CompetencyProfileRecord:
        documents = await self.repository.list_documents(student_id)
        evidence = [
            {**item, "document_id": document.document_id}
            for document in documents
            if document.parse_status == "CONFIRMED"
            for item in document.parsed_items
            if item.get("confirmed")
        ]
        if not evidence:
            raise BizError("COMPETENCY_EVIDENCE_REQUIRED", "缺少已确认能力证据", 422)
        dimensions = {}
        covered = 0
        for name, codes in self.DIMENSION_MAP.items():
            matched = [item for item in evidence if item["competency_code"] in codes]
            score = None
            if matched:
                covered += 1
                score = round(
                    sum(int(item["demonstrated_level"]) for item in matched)
                    / len(matched)
                    * 20,
                    2,
                )
            dimensions[name] = {"score": score, "evidence_count": len(matched)}
        coverage_rate = round(covered / len(self.DIMENSION_MAP) * 100, 2)
        if coverage_rate < self.MIN_COVERAGE_RATE:
            missing = [
                self.DIMENSION_LABELS.get(name, name)
                for name, detail in dimensions.items()
                if detail["score"] is None
            ]
            raise BizError(
                "COMPETENCY_COVERAGE_INSUFFICIENT",
                f"当前已确认证据仅覆盖 {covered}/{len(self.DIMENSION_MAP)} 个维度（{coverage_rate:.1f}%），"
                f"低于 60% 门槛，暂不生成能力画像。请补充以下缺失维度的证据：{'、'.join(missing)}",
                422,
            )
        profile = await self.repository.add_profile(
            CompetencyProfileRecord(
                0,
                student_id,
                0,
                dimensions,
                evidence,
                coverage_rate,
                "1.0",
                reason,
                True,
                len(evidence),
            )
        )
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role="student",
            module_code="M3",
            action_code="COMPETENCY_PROFILE_RECOMPUTE",
            biz_type="competency_profile",
            biz_id=profile.profile_id,
            trace_id=trace_id,
            after_data={"version_no": profile.version_no, "evidence_count": len(evidence)},
        )
        return profile

    async def _event(
        self, student_id: int, action: str, document: ResumeDocumentRecord, trace_id: str
    ) -> None:
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role="student",
            module_code="M3",
            action_code=action,
            biz_type="resume_document",
            biz_id=document.document_id,
            trace_id=trace_id,
            after_data={
                "parse_status": document.parse_status,
                "item_count": document.item_count,
            },
        )
