from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from docx import Document
from pypdf import PdfReader

from app.core.errors import DomainError, ForbiddenError, PayloadTooLargeError
from app.repositories.competencies import (
    ResumeCandidate,
    ResumeDraft,
)


class MemoryFileStore:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def save(self, content: bytes) -> str:
        key = str(uuid4())
        self.files[key] = content
        return key

    async def read(self, key: str) -> bytes | None:
        return self.files.get(key)

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)


class DiskFileStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    async def save(self, content: bytes) -> str:
        key = str(uuid4())
        (self.root / key).write_bytes(content)
        return key

    async def read(self, key: str) -> bytes | None:
        path = (self.root / key).resolve()
        if path.parent != self.root or not path.exists():
            return None
        return path.read_bytes()

    async def delete(self, key: str) -> None:
        path = (self.root / key).resolve()
        if path.parent != self.root:
            raise DomainError("文件标识无效")
        path.unlink(missing_ok=True)


class ResumeParser:
    KEYWORDS = {
        "programming": ("python", "java", "c++", "vue", "fastapi", "开发", "编程", "算法"),
        "data_analysis": ("数据分析", "sql", "统计", "机器学习", "模型"),
        "communication": ("沟通", "演讲", "汇报", "协作", "团队"),
        "project_execution": ("项目", "实习", "交付", "竞赛", "科研"),
        "research_analysis": ("科研", "论文", "实验", "研究"),
        "product_requirements": ("产品", "需求", "原型", "用户调研"),
    }

    def extract_text(self, file_name: str, content: bytes) -> str:
        suffix = Path(file_name).suffix.lower()
        try:
            if suffix in {".txt", ".md"}:
                return content.decode("utf-8", errors="ignore")
            if suffix == ".pdf":
                return "\n".join(
                    page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages
                )
            return "\n".join(p.text for p in Document(BytesIO(content)).paragraphs)
        except Exception as exc:
            raise DomainError("简历文件无法解析，请检查文件是否完整") from exc

    def parse(self, file_name: str, media_type: str, content: bytes) -> tuple[ResumeCandidate, ...]:
        text = self.extract_text(file_name, content)
        lowered = text.lower()
        seen: set[tuple[str, str]] = set()
        results: list[ResumeCandidate] = []
        for code, keywords in self.KEYWORDS.items():
            for keyword in keywords:
                if keyword.lower() in lowered and (code, keyword) not in seen:
                    seen.add((code, keyword))
                    results.append(ResumeCandidate(code, f"简历中识别到与“{keyword}”相关的经历"))
        return tuple(results)


class ResumeService:
    MEDIA_TYPES = {
        ".txt": "text/plain",
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }

    def __init__(self, *, repository, files, parser, max_bytes: int) -> None:
        self.repository = repository
        self.files = files
        self.parser = parser
        self.max_bytes = max_bytes

    async def upload(
        self, student_id: UUID, file_name: str, media_type: str, content: bytes
    ) -> ResumeDraft:
        if len(content) > self.max_bytes:
            raise PayloadTooLargeError("简历文件不能超过10 MB")
        suffix = Path(file_name).suffix.lower()
        if suffix not in self.MEDIA_TYPES:
            raise DomainError("仅支持PDF、DOCX和TXT简历")
        if self.MEDIA_TYPES[suffix] != media_type:
            raise DomainError("文件扩展名与MIME类型不一致")
        candidates = self.parser.parse(file_name, media_type, content)
        key = await self.files.save(content)
        draft = ResumeDraft(uuid4(), student_id, key, file_name, media_type, candidates)
        await self.repository.save_resume(draft)
        return draft

    async def delete(self, student_id: UUID, resume_id: UUID) -> None:
        draft = await self.repository.delete_resume(resume_id, student_id)
        if draft is None:
            raise ForbiddenError("无权删除该简历")
        await self.files.delete(draft.file_key)
