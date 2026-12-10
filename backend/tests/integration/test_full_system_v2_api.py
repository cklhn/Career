from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.deepseek_agent import CareerAgentOrchestrator, DeepSeekClient, ToolRegistry
from app.core.config import Settings
from app.main import create_app


def _client() -> tuple[TestClient, dict[str, dict[str, str]]]:
    client = TestClient(
        create_app(
            Settings(
                _env_file=None,
                database_url="postgresql+asyncpg://u:p@localhost/db",
                redis_url="redis://localhost:6379/0",
                jwt_secret="s" * 32,
            )
        )
    )
    headers = {}
    for role, identifier in {
        "student": "20260001",
        "mentor": "T20260001",
        "employment": "E20260001",
        "admin": "admin",
    }.items():
        token = client.post(
            "/api/auth/login", json={"identifier": identifier, "password": "Demo!2026"}
        ).json()["data"]["access_token"]
        headers[role] = {"Authorization": f"Bearer {token}"}
    return client, headers


def test_student_grant_assessment_feedback_md_resume_and_programs() -> None:
    client, headers = _client()
    # M1: student self-grant to mentor by identifier
    granted = client.post(
        "/api/mentor-relations/student-grant",
        headers=headers["student"],
        json={"mentor_identifier": "T20260001", "purpose": "毕业规划辅导"},
    )
    assert granted.status_code == 201
    assert granted.json()["data"]["mentor_id"] == 1002

    # M2: 3 scales (interest, work_values, trait) + feedback on report
    scales = client.get("/api/scales", headers=headers["student"]).json()["data"]
    assert len(scales) >= 3
    scale = scales[2]
    detail = client.get(f"/api/scales/{scale['scale_dict_id']}", headers=headers["student"]).json()[
        "data"
    ]
    rec = client.post(
        "/api/assessments",
        headers=headers["student"],
        json={"scale_dict_id": scale["scale_dict_id"]},
    ).json()["data"]
    client.put(
        f"/api/assessments/{rec['record_id']}/answers",
        headers=headers["student"],
        json={"answers": {q["id"]: 4 for q in detail["questions"]}},
    )
    client.post(
        f"/api/assessments/{rec['record_id']}/submit",
        headers={**headers["student"], "Idempotency-Key": "v2-scale-feedback"},
    )
    fb = client.post(
        f"/api/assessments/{rec['record_id']}/feedback",
        headers=headers["student"],
        json={"student_feedback": "基本符合我的工作方式", "feedback_action": "ACCEPT"},
    )
    assert fb.status_code == 200
    assert fb.json()["data"]["feedback_action"] == "ACCEPT"

    # M3: markdown resume + list + retry
    md_up = client.post(
        "/api/resumes",
        headers=headers["student"],
        files={"file": ("cv.md", b"# Resume\nPython FastAPI project internship", "text/markdown")},
    )
    assert md_up.status_code == 201
    doc_id = md_up.json()["data"]["document_id"]
    listed = client.get("/api/resumes", headers=headers["student"])
    retried = client.post(f"/api/resumes/{doc_id}/retry", headers=headers["student"])
    assert listed.status_code == retried.status_code == 200
    assert retried.json()["data"]["parse_attempts"] == 2

    # M4: grad-school program targets + stale detection
    programs = client.get(
        "/api/targets", params={"target_type": "PROGRAM"}, headers=headers["student"]
    )
    assert programs.status_code == 200
    assert len(programs.json()["data"]["items"]) >= 2
    assert programs.json()["data"]["items"][0]["materials"]
    all_positions = client.get(
        "/api/targets", params={"target_type": "POSITION"}, headers=headers["student"]
    ).json()["data"]["items"]
    pm = next(x for x in all_positions if x["target_code"] == "product-manager")
    assert pm["is_stale"] is True


def test_draft_edit_replan_sse_chat_task_delay_and_report_feedback() -> None:
    client, headers = _client()
    targets = client.get("/api/targets", headers=headers["student"]).json()["data"]["items"]
    goal = client.post(
        "/api/goals",
        headers=headers["student"],
        json={
            "target_id": targets[0]["target_id"],
            "target_date": (date.today() + timedelta(days=90)).isoformat(),
            "weekly_hours": 10,
            "is_primary": True,
            "preference_weights": {"growth": 0.4, "salary": 0.3, "city": 0.3},
        },
    ).json()["data"]
    goal_id = goal["goal_id"]
    updated_goal = client.put(
        f"/api/goals/{goal_id}",
        headers=headers["student"],
        json={"weekly_hours": 12, "description": "聚焦后端研发"},
    )
    assert updated_goal.status_code == 200
    assert updated_goal.json()["data"]["weekly_hours"] == 12

    run_resp = client.post("/api/agent-runs", headers=headers["student"], json={"goal_id": goal_id})
    assert run_resp.status_code == 201
    run = run_resp.json()["data"]
    plan_id = run["plan_id"]

    # SSE stream
    stream = client.get(f"/api/agent-runs/{run['run_uuid']}/stream", headers=headers["student"])
    assert stream.status_code == 200
    assert "event: completed" in stream.text

    # Edit draft before activation
    edited = client.patch(
        f"/api/plans/{plan_id}/draft",
        headers=headers["student"],
        json={"title": "定制版后端开发成长规划"},
    )
    assert edited.status_code == 200
    assert edited.json()["data"]["plan_content"]["title"] == "定制版后端开发成长规划"

    # Activate + milestones
    act = client.post(
        f"/api/plans/{plan_id}/activate",
        headers={**headers["student"], "Idempotency-Key": "act-v2"},
    )
    assert act.status_code == 200
    milestones = client.get(f"/api/plans/{plan_id}/milestones", headers=headers["student"])
    assert milestones.status_code == 200
    assert len(milestones.json()["data"]["items"]) >= 1

    # Manual task + delay with reason
    manual = client.post(
        "/api/tasks",
        headers=headers["student"],
        json={"task_title": "补充刷题 20 道", "priority": "P0", "estimated_hours": 3},
    )
    assert manual.status_code == 201
    manual_id = manual.json()["data"]["task_id"]
    delayed = client.post(
        f"/api/tasks/{manual_id}/delay",
        headers=headers["student"],
        json={"action": "DELAYED", "reason": "期末考试周课程冲突"},
    )
    assert delayed.status_code == 200
    assert delayed.json()["data"]["status"] == "DELAYED"
    assert delayed.json()["data"]["delay_reason"] == "期末考试周课程冲突"

    # Replan preserves completed history and increments version
    replanned = client.post(
        f"/api/plans/{plan_id}/replan",
        headers=headers["student"],
        json={"change_reason": "准备期末考，下调工时", "weekly_hours": 6},
    )
    assert replanned.status_code == 201
    assert replanned.json()["data"]["plan"]["version_no"] == "2.0"

    # AI career chat
    chat_resp = client.post(
        "/api/agent/chat",
        headers=headers["student"],
        json={"message": "我现在每周只有6小时，怎么安排优先级？"},
    )
    assert chat_resp.status_code == 200
    assert chat_resp.json()["data"]["reply"]
    history = client.get("/api/agent/chat", headers=headers["student"])
    assert len(history.json()["data"]["messages"]) == 2

    # Weekly report feedback + alert resolve
    rep = client.post(
        "/api/weekly-reports",
        headers=headers["student"],
        json={"week_start": date.today().isoformat(), "force": True},
    ).json()["data"]
    fb = client.post(
        f"/api/weekly-reports/{rep['report_id']}/feedback",
        headers=headers["student"],
        json={"action": "ACCEPT", "action_text": "下周按建议执行"},
    )
    assert fb.status_code == 200
    assert fb.json()["data"]["action"] == "ACCEPT"
    alerts = client.get("/api/events/alerts", headers=headers["student"]).json()["data"]["items"]
    if alerts:
        resolved = client.patch(
            f"/api/events/alerts/{alerts[0]['event_id']}",
            headers=headers["student"],
            json={"status": "RESOLVED"},
        )
        assert resolved.status_code == 200
        assert resolved.json()["data"]["status"] == "RESOLVED"


def test_outcome_calendar_conflict_review_mentor_ticket_and_admin_config() -> None:
    client, headers = _client()
    # M8: two outcomes with overlapping interview schedules -> conflict detected
    t1 = client.post(
        "/api/outcomes",
        headers=headers["student"],
        json={"track_type": "JOB", "org_name": "A公司", "role_name": "后端", "current_stage": "INTERVIEW"},
    ).json()["data"]["track_id"]
    t2 = client.post(
        "/api/outcomes",
        headers=headers["student"],
        json={"track_type": "PROGRAM", "org_name": "B大学", "role_name": "计算机硕士", "current_stage": "SUBMITTED"},
    ).json()["data"]["track_id"]

    start = datetime(2027, 3, 10, 14, 0, tzinfo=timezone.utc)
    client.post(
        f"/api/outcomes/{t1}/events",
        headers=headers["student"],
        json={
            "event_type": "INTERVIEW",
            "title": "A公司一面",
            "start_at": start.isoformat(),
            "end_at": (start + timedelta(hours=1)).isoformat(),
        },
    )
    client.post(
        f"/api/outcomes/{t2}/events",
        headers=headers["student"],
        json={
            "event_type": "INTERVIEW",
            "title": "B大学复试",
            "start_at": (start + timedelta(minutes=30)).isoformat(),
            "end_at": (start + timedelta(hours=1, minutes=30)).isoformat(),
        },
    )
    cal = client.get("/api/outcomes/calendar", headers=headers["student"]).json()["data"]
    assert cal["conflict_count"] == 2

    # Materials + interview review creating follow-up task
    mat = client.post(
        f"/api/outcomes/{t2}/materials",
        headers=headers["student"],
        json={"materials": [{"name": "成绩单", "status": "DONE"}, {"name": "推荐信", "status": "TODO"}]},
    )
    assert mat.status_code == 200
    rev = client.post(
        f"/api/outcomes/{t1}/review",
        headers=headers["student"],
        json={
            "round": "一面",
            "questions": ["Redis 持久化机制"],
            "self_rating": 4,
            "reflection": "回答较清晰",
            "improvements": "补充分布式锁与并发实战",
            "create_followup_task": True,
        },
    )
    assert rev.status_code == 200
    assert rev.json()["data"]["followup_task"] is not None

    # M9: mentor ticket + close requires result_note
    client.post(
        "/api/mentor-relations/student-grant",
        headers=headers["student"],
        json={"mentor_identifier": "T20260001", "purpose": "帮扶指导"},
    )
    ticket = client.post(
        "/api/mentor/students/1001/tickets",
        headers=headers["mentor"],
        json={"title": "秋招投递帮扶", "measures": "梳理项目亮点并安排模拟面试"},
    )
    assert ticket.status_code == 200
    ticket_id = ticket.json()["data"]["event_id"]
    bad_close = client.patch(
        f"/api/mentor/engagements/{ticket_id}",
        headers=headers["mentor"],
        json={"status": "CLOSED"},
    )
    assert bad_close.status_code == 422
    closed = client.patch(
        f"/api/mentor/engagements/{ticket_id}",
        headers=headers["mentor"],
        json={"status": "CLOSED", "result_note": "已完成2次模拟面试，状态改善"},
    )
    assert closed.status_code == 200

    # M10: dict publish, warning rule update, AI config masked, CSV export
    dicts = client.get("/api/admin/dict", headers=headers["admin"])
    assert dicts.status_code == 200
    pub = client.post(
        "/api/admin/dict",
        headers=headers["admin"],
        json={"dict_type": "COLLEGE", "item_code": "MATH", "item_name": "数学学院"},
    )
    assert pub.status_code == 201
    ai_cfg = client.get("/api/admin/ai-config", headers=headers["admin"])
    assert ai_cfg.status_code == 200
    assert "api_key_masked" in ai_cfg.json()["data"]
    csv_resp = client.get("/api/admin/export/students.csv", headers=headers["admin"])
    assert csv_resp.status_code == 200
    assert "****" in csv_resp.text


@pytest.mark.asyncio
async def test_deepseek_orchestrator_uses_llm_and_enforces_whitelist_tools() -> None:
    today = date.today()
    d1 = (today + timedelta(days=10)).isoformat()
    d2 = (today + timedelta(days=20)).isoformat()
    d3 = (today + timedelta(days=30)).isoformat()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "deepseek-chat",
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"title":"DeepSeek后端研发规划","summary":"基于差距定制3阶段方案",'
                                '"feasibility_score":88,'
                                f'"milestones":[{{"no":1,"title":"核心后端巩固","due_date":"{d1}","acceptance_criteria":["完成API设计"]}},'
                                f'{{"no":2,"title":"项目落地","due_date":"{d2}","acceptance_criteria":["上线演示"]}},'
                                f'{{"no":3,"title":"模拟面试","due_date":"{d3}","acceptance_criteria":["2次复盘"]}}],'
                                f'"draft_tasks":[{{"week_no":1,"milestone_no":1,"task_title":"实现FastAPI接口","task_detail":"编写路由与测试","priority":"P0","estimated_hours":3,"due_date":"{d1}","acceptance_criteria":"pytest通过"}},'
                                f'{{"week_no":2,"milestone_no":2,"task_title":"容器化部署","task_detail":"编写Dockerfile","priority":"P1","estimated_hours":3,"due_date":"{d2}","acceptance_criteria":"容器healthy"}},'
                                f'{{"week_no":3,"milestone_no":3,"task_title":"技术面模拟","task_detail":"整理八股与项目亮点","priority":"P1","estimated_hours":2,"due_date":"{d3}","acceptance_criteria":"完成复盘笔记"}}],'
                                '"risks":["时间偏紧"],"unknowns":["distributed_systems"],"sources":["教学演示岗位数据"]}'
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 180, "total_tokens": 300},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        llm = DeepSeekClient(
            base_url="https://api.deepseek.com/v1",
            api_key="sk-test-valid-key",
            model_name="deepseek-chat",
            client=http_client,
        )
        orchestrator = CareerAgentOrchestrator(llm)
        outcome = await orchestrator.generate_plan(
            goal={"target_title": "软件开发工程师", "weekly_hours": 8, "target_date": d3},
            target={"target_name": "软件开发工程师", "source_name": "教学演示岗位数据"},
            profile={"major_code": "SE"},
            competency=None,
            gap_items=[{"code": "programming", "status": "DEVELOPABLE_GAP", "required_level": 3}],
            knowledge_chunks=[{"doc_id": "t1", "title": "软件开发标准"}],
        )
        assert outcome.generation_mode == "AGENT"
        assert outcome.model_name == "deepseek-chat"
        assert outcome.token_usage["total"] == 300
        assert len(outcome.milestones) == 3

    # Whitelist tool security guard rejects unauthorized tools
    registry = ToolRegistry({})
    with pytest.raises(PermissionError):
        await registry.invoke("drop_database", {})
