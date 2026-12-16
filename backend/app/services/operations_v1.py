from __future__ import annotations

import csv
import io
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.core.errors import BizError, ForbiddenError
from app.repositories.operations_v1 import InMemoryOperationsV1Repository, OutcomeData
from app.repositories.planning_v1 import InMemoryPlanningV1Repository, TaskData


class OperationsV1Service:
    def __init__(
        self,
        repository,
        planning,
        relations,
        events,
        *,
        profiles=None,
        resumes=None,
        llm_client=None,
        users=None,
    ) -> None:
        self.repository = repository
        self.planning = planning
        self.relations = relations
        self.events = events
        self.profiles = profiles
        self.resumes = resumes
        self.llm_client = llm_client
        self.users = users

    # ---------------- M8 Outcomes, Calendar, Materials & Interview Reviews ----------------
    async def create_outcome(
        self, student_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        self._student(role)
        now = datetime.now(UTC).isoformat()
        item = await self.repository.save_outcome(
            OutcomeData(
                student_id=student_id,
                events=[{"stage": payload["current_stage"], "at": now, "note": "创建记录"}],
                **payload,
            )
        )
        await self._audit(
            student_id, role, "M8", "OUTCOME_CREATE", "outcome_track", item.track_id, trace_id
        )
        return asdict(item)

    async def list_outcomes(self, student_id: int, role: str) -> list[dict]:
        self._student(role)
        return [asdict(x) for x in await self.repository.list_outcomes(student_id)]

    async def advance_outcome(
        self, student_id: int, track_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        self._student(role)
        item = await self.repository.get_outcome(student_id, track_id)
        if item is None:
            raise BizError("OUTCOME_NOT_FOUND", "去向记录不存在", 404)
        item.current_stage = payload["current_stage"]
        if payload.get("review") is not None:
            item.review = payload["review"]
        item.events = [
            *item.events,
            {
                "stage": item.current_stage,
                "at": datetime.now(UTC).isoformat(),
                "note": payload.get("note"),
            },
        ]
        saved = await self.repository.save_outcome(item)
        await self._audit(
            student_id, role, "M8", "OUTCOME_STAGE_CHANGE", "outcome_track", track_id, trace_id
        )
        return asdict(saved)

    async def add_schedule_event(
        self, student_id: int, track_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        self._student(role)
        item = await self.repository.get_outcome(student_id, track_id)
        if item is None:
            raise BizError("OUTCOME_NOT_FOUND", "去向记录不存在", 404)
        start_at = payload["start_at"]
        end_at = payload.get("end_at") or (start_at + timedelta(hours=1))
        if end_at <= start_at:
            raise BizError("INVALID_SCHEDULE", "结束时间必须晚于开始时间", 422)
        event_entry = {
            "event_id": str(uuid4()),
            "kind": "SCHEDULE",
            "event_type": payload.get("event_type", "INTERVIEW"),
            "title": payload["title"],
            "start_at": start_at.isoformat(),
            "end_at": end_at.isoformat(),
            "location": payload.get("location") or "",
            "note": payload.get("note") or "",
        }
        item.events = [*item.events, event_entry]
        saved = await self.repository.save_outcome(item)
        await self._audit(
            student_id, role, "M8", "OUTCOME_EVENT_ADD", "outcome_track", track_id, trace_id
        )
        return asdict(saved)

    async def calendar(self, student_id: int, role: str) -> list[dict]:
        self._student(role)
        outcomes = await self.repository.list_outcomes(student_id)
        schedule_items: list[dict[str, Any]] = []
        for track in outcomes:
            if track.deadline:
                schedule_items.append(
                    {
                        "event_id": f"deadline-{track.track_id}",
                        "track_id": track.track_id,
                        "org_name": track.org_name,
                        "role_name": track.role_name,
                        "track_type": track.track_type,
                        "event_type": "DEADLINE",
                        "title": f"截止：{track.org_name} · {track.role_name}",
                        "start_at": datetime.combine(
                            track.deadline, datetime.min.time(), UTC
                        ).isoformat(),
                        "end_at": datetime.combine(
                            track.deadline, datetime.min.time(), UTC
                        ).isoformat(),
                        "location": "",
                        "has_conflict": False,
                        "conflict_with": [],
                    }
                )
            for ev in track.events or []:
                if ev.get("kind") == "SCHEDULE" and ev.get("start_at"):
                    schedule_items.append(
                        {
                            "event_id": ev.get("event_id"),
                            "track_id": track.track_id,
                            "org_name": track.org_name,
                            "role_name": track.role_name,
                            "track_type": track.track_type,
                            "event_type": ev.get("event_type", "INTERVIEW"),
                            "title": ev.get("title") or f"{track.org_name} 面试/笔试",
                            "start_at": ev["start_at"],
                            "end_at": ev.get("end_at") or ev["start_at"],
                            "location": ev.get("location", ""),
                            "has_conflict": False,
                            "conflict_with": [],
                        }
                    )

        # 检测有时间段的面试/笔试事件之间的冲突
        timed = [
            (idx, datetime.fromisoformat(it["start_at"]), datetime.fromisoformat(it["end_at"]))
            for idx, it in enumerate(schedule_items)
            if it["event_type"] != "DEADLINE"
        ]
        for i in range(len(timed)):
            idx_a, sa, ea = timed[i]
            for j in range(i + 1, len(timed)):
                idx_b, sb, eb = timed[j]
                if sa < eb and sb < ea:
                    schedule_items[idx_a]["has_conflict"] = True
                    schedule_items[idx_b]["has_conflict"] = True
                    schedule_items[idx_a]["conflict_with"].append(schedule_items[idx_b]["title"])
                    schedule_items[idx_b]["conflict_with"].append(schedule_items[idx_a]["title"])

        schedule_items.sort(key=lambda x: x["start_at"])
        return schedule_items

    async def update_materials(
        self, student_id: int, track_id: int, materials: list[dict], role: str, trace_id: str
    ) -> dict:
        self._student(role)
        item = await self.repository.get_outcome(student_id, track_id)
        if item is None:
            raise BizError("OUTCOME_NOT_FOUND", "去向记录不存在", 404)
        item.materials = materials
        saved = await self.repository.save_outcome(item)
        await self._audit(
            student_id, role, "M8", "OUTCOME_MATERIALS_UPDATE", "outcome_track", track_id, trace_id
        )
        return asdict(saved)

    async def save_review(
        self, student_id: int, track_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        self._student(role)
        item = await self.repository.get_outcome(student_id, track_id)
        if item is None:
            raise BizError("OUTCOME_NOT_FOUND", "去向记录不存在", 404)
        review_entry = {
            "round": payload.get("round", "一面"),
            "questions": payload.get("questions", []),
            "self_rating": payload.get("self_rating", 3),
            "reflection": payload.get("reflection", ""),
            "improvements": payload.get("improvements", ""),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        reviews_history = list((item.review or {}).get("history") or [])
        reviews_history.append(review_entry)
        item.review = {**review_entry, "history": reviews_history}
        saved = await self.repository.save_outcome(item)

        created_task = None
        if payload.get("create_followup_task") and payload.get("improvements"):
            plans = await self.planning.list_plans(student_id)
            active = next((p for p in plans if p.plan_status == "ACTIVE"), None)
            task = await self.planning.create_task(
                TaskData(
                    student_id=student_id,
                    plan_id=active.plan_id if active else None,
                    week_no=1,
                    task_title=f"面试补强：{item.org_name}（{payload['improvements'][:40]}）",
                    task_detail=payload["improvements"],
                    priority="P0",
                    estimated_hours=2.0,
                    due_date=date.today() + timedelta(days=7),
                    acceptance_criteria="整理薄弱知识点笔记并完成一轮针对性演练",
                    source_type="MANUAL",
                )
            )
            created_task = asdict(task)

        await self._audit(
            student_id, role, "M8", "OUTCOME_REVIEW_SAVE", "outcome_track", track_id, trace_id
        )
        return {**asdict(saved), "followup_task": created_task}

    # ---------------- M9 Mentor Collaboration & Help Tickets ----------------
    async def mentor_students(self, mentor_id: int, role: str) -> list[dict]:
        self._mentor(role)
        today = date.today()
        relations = await self.relations.list_for(mentor_id, "mentor")
        items: list[dict] = []
        for x in relations:
            if not (
                x.status == "ACTIVE"
                and x.consent_status == "ACTIVE"
                and x.valid_from <= today
                and (x.valid_to is None or x.valid_to >= today)
            ):
                continue
            user = await self.users.get_by_id(x.student_id) if self.users is not None else None
            prof = await self.profiles.get(x.student_id) if self.profiles is not None else None
            student_no = (
                f"****{prof.student_no[-4:]}"
                if prof and prof.student_no
                else f"****{str(x.student_id)[-4:]}"
            )
            real_name = (user.real_name if user and user.real_name else "") or f"学生 #{x.student_id}"
            candidates: list[datetime] = []
            for dt in (
                getattr(user, "last_login_at", None),
                getattr(prof, "updated_at", None),
            ):
                if isinstance(dt, datetime):
                    candidates.append(dt if dt.tzinfo else dt.replace(tzinfo=UTC))
            if self.planning is not None:
                for task in await self.planning.list_tasks(x.student_id):
                    if isinstance(task.completed_at, datetime):
                        dt = task.completed_at
                        candidates.append(dt if dt.tzinfo else dt.replace(tzinfo=UTC))
                for rep in await self.planning.list_reports(x.student_id):
                    gen = rep.get("generated_at") if isinstance(rep, dict) else None
                    if isinstance(gen, datetime):
                        candidates.append(gen if gen.tzinfo else gen.replace(tzinfo=UTC))
            last_active_at = max(candidates).isoformat() if candidates else None
            items.append(
                {
                    "student_id": x.student_id,
                    "relation_id": x.relation_id,
                    "real_name": real_name,
                    "student_no": student_no,
                    "last_active_at": last_active_at,
                    "access_scopes": x.access_scopes,
                    "data_categories": x.data_categories,
                    "valid_to": x.valid_to,
                }
            )
        return items

    async def mentor_detail(self, mentor_id: int, student_id: int, role: str) -> dict:
        self._mentor(role)
        await self._mentor_access(mentor_id, student_id)
        goals = await self.planning.list_goals(student_id)
        plans = await self.planning.list_plans(student_id)
        tasks = await self.planning.list_tasks(student_id)
        reports = await self.planning.list_reports(student_id)
        profile_summary = None
        if self.profiles is not None:
            prof = await self.profiles.get(student_id)
            if prof is not None:
                profile_summary = {
                    "student_no": f"****{prof.student_no[-4:]}",
                    "college_code": prof.college_code,
                    "major_code": prof.major_code,
                    "grade_level": prof.grade_level,
                    "available_hours": prof.available_hours,
                    "profile_completeness": prof.profile_completeness,
                }
        competency_summary = None
        if self.resumes is not None:
            comp = await self.resumes.current_profile(student_id)
            if comp is not None:
                competency_summary = {
                    "version_no": comp.version_no,
                    "coverage_rate": comp.coverage_rate,
                    "dimension_scores": comp.dimension_scores,
                }
        engagements = [
            self._event(x)
            for x in await self.events.list_recent(200)
            if x.user_id == student_id and x.event_type == "COLLAB"
        ]
        return {
            "student_id": student_id,
            "profile_summary": profile_summary,
            "competency_summary": competency_summary,
            "goals": [asdict(x) for x in goals],
            "plans": [asdict(x) for x in plans],
            "task_summary": {
                "total": len(tasks),
                "done": sum(x.status == "DONE" for x in tasks),
                "delayed": sum(x.status == "DELAYED" for x in tasks),
            },
            "weekly_reports": reports[:4],
            "engagements": engagements[:20],
        }

    async def add_comment(
        self, mentor_id: int, student_id: int, plan_id: int, content: str, role: str, trace_id: str
    ) -> dict:
        self._mentor(role)
        await self._mentor_access(mentor_id, student_id)
        if await self.planning.get_plan(student_id, plan_id) is None:
            raise BizError("PLAN_NOT_FOUND", "计划不存在", 404)
        event = await self.events.record(
            event_type="COLLAB",
            action_code="MENTOR_COMMENT",
            user_id=student_id,
            actor_id=mentor_id,
            actor_role=role,
            module_code="M9",
            biz_type="career_plan",
            biz_id=plan_id,
            title="导师规划批注",
            content=content,
            trace_id=trace_id,
        )
        return self._event(event)

    async def appointment(
        self, mentor_id: int, student_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        self._mentor(role)
        await self._mentor_access(mentor_id, student_id)
        event = await self.events.record(
            event_type="COLLAB",
            action_code="MENTOR_APPOINTMENT",
            user_id=student_id,
            actor_id=mentor_id,
            actor_role=role,
            module_code="M9",
            biz_type="mentor_appointment",
            title=payload["topic"],
            content=payload.get("note"),
            payload=payload,
            trace_id=trace_id,
        )
        return {**self._event(event), **payload}

    async def create_ticket(
        self, mentor_id: int, student_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        self._mentor(role)
        await self._mentor_access(mentor_id, student_id)
        event = await self.events.record(
            event_type="COLLAB",
            action_code="HELP_TICKET",
            user_id=student_id,
            actor_id=mentor_id,
            actor_role=role,
            module_code="M9",
            biz_type="help_ticket",
            title=payload["title"],
            content=payload["measures"],
            payload=payload,
            severity=payload.get("severity", "MEDIUM"),
            status="OPEN",
            trace_id=trace_id,
        )
        return self._event(event)

    async def update_engagement(
        self, user_id: int, role: str, event_id: int, payload: dict, trace_id: str
    ) -> dict:
        recent = await self.events.list_recent(200)
        target = next((x for x in recent if x.event_id == event_id and x.event_type == "COLLAB"), None)
        if target is None:
            raise BizError("ENGAGEMENT_NOT_FOUND", "协同事项不存在", 404)

        if role == "student":
            if target.user_id != user_id:
                raise ForbiddenError("无权回复他人的协同记录")
            merged_payload = {
                **(target.payload or {}),
                "student_reply": payload.get("reply"),
                "student_decision": payload.get("decision", "ADOPT"),
                "replied_at": datetime.now(UTC).isoformat(),
            }
            new_status = "REPLIED"
        elif role in {"mentor", "counselor"}:
            await self._mentor_access(user_id, int(target.user_id or 0))
            if payload.get("status") == "CLOSED" and not payload.get("result_note"):
                raise BizError("TICKET_RESULT_REQUIRED", "关闭帮扶工单前必须填写处置结论", 422)
            merged_payload = {
                **(target.payload or {}),
                "result_note": payload.get("result_note"),
                "closed_at": datetime.now(UTC).isoformat() if payload.get("status") == "CLOSED" else None,
            }
            new_status = payload.get("status") or "CLOSED"
        else:
            raise ForbiddenError("当前角色不支持更新协同事项")

        updated = await self.repository.update_event(
            event_id, {"payload": merged_payload, "status": new_status}
        )
        if updated is None:
            # InMemory fallback
            target.payload = merged_payload
            target.status = new_status
            return self._event(target)
        return updated

    async def collaboration(self, user_id: int) -> list[dict]:
        return [
            self._event(x)
            for x in await self.events.list_recent(200)
            if x.user_id == user_id and x.event_type == "COLLAB"
        ]

    # ---------------- M10 Admin Dashboard, Dicts, Rules, AI Config & CSV Export ----------------
    async def dashboard(self, role: str) -> dict:
        self._admin(role)
        result = await self.repository.dashboard()
        if isinstance(self.repository, InMemoryOperationsV1Repository):
            if self.users is not None and hasattr(self.users, "list_users"):
                all_users = await self.users.list_users()
                result["users"] = len(all_users)
            if self.profiles is not None and hasattr(self.profiles, "_records"):
                profile_list = list(self.profiles._records.values())
                result["students"] = len(profile_list)
                by_college: dict[str, int] = {}
                by_major: dict[str, int] = {}
                for prof in profile_list:
                    ck = prof.college_code or "未填写"
                    mk = prof.major_code or "未填写"
                    by_college[ck] = by_college.get(ck, 0) + 1
                    by_major[mk] = by_major.get(mk, 0) + 1
                result["by_college"] = by_college
                result["by_major"] = by_major
            if isinstance(self.planning, InMemoryPlanningV1Repository):
                result["active_goals"] = sum(
                    1 for g in self.planning.goals.values() if g.goal_status == "ACTIVE"
                )
                result["active_plans"] = sum(
                    1 for p in self.planning.plans.values() if p.plan_status == "ACTIVE"
                )
                result["open_tasks"] = sum(
                    1
                    for t in self.planning.tasks.values()
                    if t.status in {"TODO", "DOING", "DELAYED"}
                )
                ai_modes: dict[str, int] = {"AGENT": 0, "RULES": 0}
                for run in self.planning.runs.values():
                    mode = str(run.generation_mode or "RULES")
                    ai_modes[mode] = ai_modes.get(mode, 0) + 1
                result["ai_mode_counts"] = ai_modes
                result["ai_runs_total"] = len(self.planning.runs)
        return result

    async def dashboard_trend(self, role: str) -> list[dict]:
        self._admin(role)
        return await self.repository.dashboard_trend()

    async def export_students(self, role: str, actor_id: int | None = None, trace_id: str | None = None) -> list[dict]:
        self._admin(role)
        items = await self.repository.export_students()
        if actor_id is not None:
            await self.events.record(
                event_type="AUDIT",
                action_code="STUDENT_EXPORT_MASKED",
                actor_id=actor_id,
                actor_role=role,
                module_code="M10",
                biz_type="export",
                title="脱敏学生统计导出",
                content=f"导出 {len(items)} 条脱敏学生记录",
                trace_id=trace_id,
            )
        return items

    async def export_students_csv(self, role: str, actor_id: int, trace_id: str) -> str:
        items = await self.export_students(role, actor_id=actor_id, trace_id=trace_id)
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf,
            fieldnames=[
                "student_id",
                "student_no",
                "real_name",
                "college_code",
                "major_code",
                "grade_level",
                "profile_completeness",
            ],
        )
        writer.writeheader()
        for row in items:
            writer.writerow({k: row.get(k, "") for k in writer.fieldnames})
        return buf.getvalue()

    async def list_dicts(self, role: str, dict_type: str | None) -> list[dict]:
        self._admin(role)
        return await self.repository.list_dicts(dict_type)

    async def publish_dict(self, role: str, actor_id: int, payload: dict, trace_id: str) -> dict:
        self._system_admin(role)
        item = await self.repository.publish_dict(payload)
        await self._audit(
            actor_id, role, "M10", "DICT_PUBLISH", "sys_dict", item["dict_id"], trace_id
        )
        return item

    async def update_warning_rule(
        self, role: str, actor_id: int, dict_id: int, payload: dict, trace_id: str
    ) -> dict:
        self._admin(role)
        item = await self.repository.update_warning_rule(dict_id, payload)
        if item is None:
            raise BizError("WARNING_RULE_NOT_FOUND", "预警规则不存在", 404)
        await self._audit(
            actor_id, role, "M10", "WARNING_RULE_UPDATE", "sys_dict", dict_id, trace_id
        )
        return item

    async def get_ai_config(self, role: str) -> dict:
        self._system_admin(role)
        if self.llm_client is None:
            return {"configured": False, "provider": "DeepSeek", "api_key_masked": ""}
        return self.llm_client.masked_config()

    async def update_ai_config(
        self, role: str, actor_id: int, payload: dict, trace_id: str
    ) -> dict:
        self._system_admin(role)
        if self.llm_client is None:
            raise BizError("AI_CLIENT_UNAVAILABLE", "模型客户端未初始化", 500)
        self.llm_client.update_runtime(**payload)
        await self._audit(actor_id, role, "M10", "AI_CONFIG_UPDATE", "ai_config", 0, trace_id)
        return self.llm_client.masked_config()

    async def test_ai_config(self, role: str, actor_id: int, trace_id: str) -> dict:
        self._system_admin(role)
        if self.llm_client is None:
            return {"ok": False, "message": "模型客户端未初始化"}
        result = await self.llm_client.test_connection()
        await self._audit(actor_id, role, "M10", "AI_CONFIG_TEST", "ai_config", 0, trace_id)
        return result

    async def list_users(self, role: str) -> list[dict]:
        self._system_admin(role)
        if self.users is None or not hasattr(self.users, "list_users"):
            return []
        records = await self.users.list_users()
        return [
            {
                "user_id": u.id,
                "login_name": u.identifier,
                "real_name": u.real_name,
                "role_code": u.role.value,
                "department": u.department,
                "account_status": u.account_status,
                "failed_login_count": u.failed_login_count,
                "last_login_at": u.last_login_at,
            }
            for u in records
        ]

    async def update_user_status(
        self, role: str, actor_id: int, target_user_id: int, account_status: str, trace_id: str
    ) -> dict:
        self._system_admin(role)
        if self.users is None:
            raise BizError("USER_STORE_UNAVAILABLE", "用户仓储未初始化", 500)
        if target_user_id == actor_id and account_status != "ACTIVE":
            raise BizError("CANNOT_DISABLE_SELF", "不能停用当前正在登录的系统管理员账号", 422)
        user = await self.users.get_by_id(target_user_id)
        if user is None:
            raise BizError("USER_NOT_FOUND", "用户不存在", 404)
        user.account_status = account_status
        user.is_active = account_status == "ACTIVE"
        if account_status == "ACTIVE":
            user.failed_login_count = 0
            user.locked_until = None
        await self.users.save(user)
        await self._audit(
            actor_id, role, "M1", "USER_STATUS_UPDATE", "sys_user", target_user_id, trace_id
        )
        return {
            "user_id": user.id,
            "login_name": user.identifier,
            "real_name": user.real_name,
            "role_code": user.role.value,
            "account_status": user.account_status,
        }

    async def _mentor_access(self, mentor_id: int, student_id: int) -> None:
        allowed = await self.relations.can_access(
            mentor_id, student_id, "PLAN_READ", "PLAN", date.today()
        )
        if not allowed:
            raise ForbiddenError("导师关系、授权范围或有效期不满足访问要求")

    async def _audit(
        self,
        actor: int,
        role: str,
        module: str,
        action: str,
        biz_type: str,
        biz_id: int,
        trace_id: str,
    ) -> None:
        await self.events.record(
            event_type="AUDIT",
            action_code=action,
            actor_id=actor,
            actor_role=role,
            module_code=module,
            biz_type=biz_type,
            biz_id=biz_id,
            trace_id=trace_id,
        )

    @staticmethod
    def _event(item) -> dict:
        return {
            "event_id": item.event_id,
            "action_code": item.action_code,
            "student_id": item.user_id,
            "actor_id": item.actor_id,
            "title": item.title,
            "content": item.content,
            "payload": item.payload,
            "status": item.status,
            "created_at": item.created_at,
        }

    @staticmethod
    def _student(role: str) -> None:
        if role != "student":
            raise ForbiddenError("只有学生可以维护个人去向")

    @staticmethod
    def _mentor(role: str) -> None:
        if role not in {"mentor", "counselor"}:
            raise ForbiddenError("只有导师可以执行协同操作")

    @staticmethod
    def _admin(role: str) -> None:
        if role not in {"employment_admin", "system_admin", "admin"}:
            raise ForbiddenError("只有管理员可以访问管理中心")

    @staticmethod
    def _system_admin(role: str) -> None:
        if role not in {"system_admin", "admin"}:
            raise ForbiddenError("该功能仅限系统管理员操作，就业指导中心管理员无权修改系统参数或审计配置")
