from io import BytesIO

from fastapi.testclient import TestClient
from pypdf import PdfWriter

from app.core.config import Settings
from app.main import create_app


def build_client() -> TestClient:
    app = create_app(
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://user:pass@localhost/career",
            redis_url="redis://localhost:6379/0",
            jwt_secret="s" * 32,
        )
    )
    client = TestClient(app)
    token = client.post(
        "/api/auth/login",
        json={"identifier": "20260001", "password": "Demo!2026"},
    ).json()["data"]["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    return client


def test_resume_items_are_confirmed_before_profile_recompute() -> None:
    client = build_client()
    uploaded = client.post(
        "/api/resumes",
        files={"file": ("resume.md", "Python 项目开发与数据分析".encode("utf-8"), "text/markdown")},
        data={"purpose": "能力画像"},
    )

    assert uploaded.status_code == 201
    document = uploaded.json()["data"]
    assert document["parse_status"] == "PARSED"
    assert document["parsed_items"]
    assert client.get("/api/competency/profiles/current").status_code == 404

    items = [
        {**item, "demonstrated_level": 3, "confirmed": True}
        for item in document["parsed_items"]
    ]
    corrected = client.put(
        f"/api/resumes/{document['document_id']}/items", json={"items": items}
    )
    confirmed = client.post(f"/api/resumes/{document['document_id']}/confirm")
    profile = client.post(
        "/api/competency/profiles/recompute", json={"reason": "RESUME_CONFIRMED"}
    )

    assert corrected.status_code == confirmed.status_code == profile.status_code == 200
    assert confirmed.json()["data"]["parse_status"] == "CONFIRMED"
    assert profile.json()["data"]["version_no"] == 1
    assert profile.json()["data"]["evidence_count"] == len(items)
    assert profile.json()["data"]["dimension_scores"]["professional_knowledge"]["score"]


def test_resume_upload_rejects_unsafe_files_without_partial_document() -> None:
    client = build_client()
    invalid = client.post(
        "/api/resumes",
        files={"file": ("resume.exe", b"x", "application/octet-stream")},
    )
    txt_rejected = client.post(
        "/api/resumes",
        files={"file": ("resume.txt", b"Python", "text/plain")},
    )
    oversized = client.post(
        "/api/resumes",
        files={"file": ("resume.md", b"x" * (10_485_760 + 1), "text/markdown")},
    )
    pdf = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf)
    valid_pdf = client.post(
        "/api/resumes",
        files={"file": ("resume.pdf", pdf.getvalue(), "application/pdf")},
    )

    assert invalid.status_code == 400
    assert txt_rejected.status_code == 400
    assert oversized.status_code == 413
    assert valid_pdf.status_code == 201
    assert valid_pdf.json()["data"]["parse_status"] == "PARSED"
