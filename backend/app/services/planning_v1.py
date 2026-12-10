from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from app.agents.deepseek_agent import CareerAgentOrchestrator, ToolQuery, ToolRegistry
from app.core.errors import BizError
from app.repositories.planning_v1 import GoalData, PlanData, RunData, TaskData
from app.repositories.target_v1 import TargetV1Repository
from app.services.events import EventService
from app.services.target_v1 import infer_competencies_from_skills


class PlanningV1Service:
    def __init__(
        self,
        repository,
        targets: TargetV1Repository,
        events: EventService,
        *,
        agent: CareerAgentOrchestrator | None = None,
        profiles=None,
        resumes=None,
        assessments=None,
    ) -> None:
        self.repository = repository
        self.targets = targets
        self.events = events
        self.agent = agent
        self.profiles = profiles
        self.resumes = resumes
        self.assessments = assessments

    # ---------------- M5 Goals ----------------
    async def create_goal(self, student_id: int, payload: dict, role: str, trace_id: str) -> dict:
        target = await self.targets.get(payload["target_id"])
        if target is None or target.status != "PUBLISHED":
            raise BizError("TARGET_NOT_FOUND", "目标不存在或未发布", 404)
        goal = await self.repository.save_goal(
            GoalData(
                student_id=student_id,
                goal_type=target.target_type,
                target_id=target.target_id,
                target_title=target.target_name,
                is_primary=payload.get("is_primary", True),
                priority_weight=payload.get("priority_weight", 1),
                target_date=payload.get("target_date"),
                weekly_hours=payload.get("weekly_hours", 5),
                constraints=payload.get("constraints"),
                description=payload.get("description"),
                preference_weights=payload.get("preference_weights"),
                hard_constraints=payload.get("hard_constraints"),
                soft_preferences=payload.get("soft_preferences"),
            )
        )
        await self._event(
            student_id, role, "M5", "GOAL_CREATE", "career_goal", goal.goal_id, trace_id
        )
        return asdict(goal)

    async def update_goal(
        self, student_id: int, goal_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        goal = await self.repository.get_goal(student_id, goal_id)
        if goal is None:
            raise BizError("GOAL_NOT_FOUND", "目标不存在", 404)
        for key in (
            "is_primary",
            "priority_weight",
            "target_date",
            "weekly_hours",
            "constraints",
            "goal_status",
            "description",
            "preference_weights",
            "hard_constraints",
            "soft_preferences",
        ):
            if key in payload and payload[key] is not None:
                setattr(goal, key, payload[key])
        saved = await self.repository.save_goal(goal)
        await self._event(
            student_id, role, "M5", "GOAL_UPDATE", "career_goal", saved.goal_id, trace_id
        )
        return asdict(saved)

    async def delete_goal(self, student_id: int, goal_id: int, role: str, trace_id: str) -> dict:
        deleted = await self.repository.delete_goal(student_id, goal_id)
        if not deleted:
            raise BizError("GOAL_NOT_FOUND", "目标不存在", 404)
        await self._event(student_id, role, "M5", "GOAL_DELETE", "career_goal", goal_id, trace_id)
        return {"goal_id": goal_id, "deleted": True}

    async def list_goals(self, student_id: int) -> list[dict]:
        return [asdict(x) for x in await self.repository.list_goals(student_id)]

    # ---------------- M5 Agent Planning & Replan ----------------
    def _build_tools(self) -> ToolRegistry:
        async def read_profile(q: ToolQuery) -> dict | None:
            if q.student_id is None:
                return None
            result: dict[str, Any] = {}
            if self.profiles is not None:
                prof = await self.profiles.get(q.student_id)
                if prof is not None:
                    result.update(
                        {
                            "college_code": prof.college_code,
                            "major_code": prof.major_code,
                            "grade_level": prof.grade_level,
                            "available_hours": prof.available_hours,
                            "skills": prof.skills,
                            "career_preference": prof.career_preference,
                            "constraints": prof.constraints,
                        }
                    )
            if self.assessments is not None:
                records = await self.assessments.list_for_student(q.student_id)
                submitted = [r for r in records if r.record_status == "SUBMITTED"]
                if submitted:
                    seen_scales: set[int] = set()
                    summaries: list[dict[str, Any]] = []
                    for rec in submitted:
                        if rec.scale_dict_id in seen_scales:
                            continue
                        seen_scales.add(rec.scale_dict_id)
                        snap = rec.report_snapshot or {}
                        summaries.append(
                            {
                                "scale_name": snap.get("scale_name") or f"量表#{rec.scale_dict_id}",
                                "scale_kind": snap.get("scale_kind") or "",
                                "top_dimensions": snap.get("top_dimensions") or [],
                                "dimension_scores": rec.dimension_scores,
                                "student_feedback": rec.student_feedback,
                            }
                        )
                    result["assessment_summary"] = summaries
            return result or None

        async def read_goal(q: ToolQuery) -> dict | None:
            if q.student_id is None or q.goal_id is None:
                return None
            g = await self.repository.get_goal(q.student_id, q.goal_id)
            return asdict(g) if g else None

        async def read_target_requirement(q: ToolQuery) -> dict | None:
            if q.target_id is None:
                return None
            t = await self.targets.get(q.target_id)
            return asdict(t) if t else None

        async def search_knowledge(q: ToolQuery) -> list[dict]:
            all_targets = await self.targets.search(None, None, q.keyword)
            chunks = []
            for idx, item in enumerate(all_targets[: q.top_k], start=1):
                req_text = "、".join(
                    f"{r.get('code')}(L{r.get('required_level', 1)})"
                    for r in (item.requirements or [])
                )
                chunks.append(
                    {
                        "doc_id": f"target:{item.target_code}",
                        "chunk_id": f"chunk-{idx}",
                        "title": f"{item.target_name}（{item.target_type}）要求标准",
                        "source": item.source_name,
                        "verified_at": item.verified_at.isoformat() if item.verified_at else None,
                        "score": round(max(0.5, 1.0 - idx * 0.08), 2),
                        "snippet": f"要求项：{req_text}；地域：{item.location_scope}；薪资/类型：{item.salary_range}",
                    }
                )
            return chunks

        return ToolRegistry(
            {
                "read_profile": read_profile,
                "read_goal": read_goal,
                "read_target_requirement": read_target_requirement,
                "search_knowledge": search_knowledge,
            }
        )

    async def _compute_gap(self, student_id: int, target_dict: dict | None) -> tuple[dict | None, list[dict]]:
        competency_dict: dict | None = None
        evidence_levels: dict[str, int] = {}
        if self.resumes is not None:
            comp = await self.resumes.current_profile(student_id)
            if comp is not None:
                competency_dict = {
                    "version_no": comp.version_no,
                    "dimension_scores": comp.dimension_scores,
                    "coverage_rate": comp.coverage_rate,
                }
                for ev in comp.evidence:
                    code = ev.get("competency_code")
                    if code:
                        evidence_levels[code] = max(
                            evidence_levels.get(code, 0), int(ev.get("demonstrated_level") or 1)
                        )
            for doc in await self.resumes.list_documents(student_id):
                if doc.parse_status != "CONFIRMED":
                    continue
                for item in doc.parsed_items:
                    if not item.get("confirmed") or item.get("demonstrated_level") is None:
                        continue
                    code = item.get("competency_code")
                    if code:
                        evidence_levels[code] = max(
                            evidence_levels.get(code, 0), int(item["demonstrated_level"])
                        )
        if self.profiles is not None:
            student_prof = await self.profiles.get(student_id)
            if student_prof is not None and student_prof.skills:
                for code, (lvl, _src) in infer_competencies_from_skills(student_prof.skills).items():
                    if code not in evidence_levels:
                        evidence_levels[code] = lvl
        gap_items: list[dict] = []
        for req in (target_dict or {}).get("requirements") or []:
            code = req.get("code", "")
            required = int(req.get("required_level", 1))
            level = evidence_levels.get(code)
            if level is None:
                status = "UNKNOWN"
            elif level >= required:
                status = "SATISFIED"
            elif req.get("hard") or req.get("category") == "HARD":
                status = "HARD_UNMET"
            else:
                status = "DEVELOPABLE_GAP"
            gap_items.append({**req, "current_level": level, "status": status})
        return competency_dict, gap_items

    async def generate(
        self,
        student_id: int,
        goal_id: int,
        role: str,
        trace_id: str,
        *,
        replan_context: dict[str, Any] | None = None,
        parent_plan_id: int | None = None,
    ) -> dict:
        goal = await self.repository.get_goal(student_id, goal_id)
        if goal is None or goal.goal_status != "ACTIVE":
            raise BizError("GOAL_NOT_FOUND", "有效目标不存在", 404)

        tools = self._build_tools()
        profile_dict = await tools.invoke("read_profile", {"student_id": student_id})
        target_dict = (
            await tools.invoke("read_target_requirement", {"target_id": goal.target_id})
            if goal.target_id
            else None
        )
        knowledge_chunks = await tools.invoke(
            "search_knowledge", {"keyword": goal.target_title[:8], "top_k": 4}
        )
        if not knowledge_chunks:
            knowledge_chunks = await tools.invoke("search_knowledge", {"top_k": 4})
        competency_dict, gap_items = await self._compute_gap(student_id, target_dict)

        now = datetime.now(UTC)
        goal_snapshot = asdict(goal)
        goal_snapshot["weekly_hours"] = float(goal.weekly_hours)
        goal_snapshot["priority_weight"] = float(goal.priority_weight)
        if goal.target_date:
            goal_snapshot["target_date"] = goal.target_date.isoformat()

        if self.agent is not None:
            outcome = await self.agent.generate_plan(
                goal=goal_snapshot,
                target=target_dict,
                profile=profile_dict,
                competency=competency_dict,
                gap_items=gap_items,
                knowledge_chunks=knowledge_chunks,
                replan_context=replan_context,
            )
            run = await self.repository.save_run(
                RunData(
                    run_uuid=str(uuid4()),
                    student_id=student_id,
                    goal_id=goal_id,
                    run_type="PLAN",
                    run_status="COMPLETED",
                    current_step="WAITING_CONFIRMATION",
                    generation_mode=outcome.generation_mode,
                    fallback_reason=outcome.fallback_reason,
                    model_name=outcome.model_name,
                    prompt_version=outcome.prompt_version,
                    messages=outcome.steps,
                    token_usage=outcome.token_usage,
                    latency_ms=outcome.latency_ms,
                    input_snapshot={
                        "goal": goal_snapshot,
                        "profile_summary": profile_dict,
                        "replan": replan_context,
                    },
                    retrieval_sources=outcome.retrieval_sources,
                    validation_result=outcome.validation_result,
                    match_score=outcome.match_score,
                    match_result=outcome.match_result,
                    started_at=now,
                    finished_at=datetime.now(UTC),
                )
            )
            existing = await self.repository.list_plans(student_id)
            version = f"{sum(x.goal_id == goal_id for x in existing) + 1}.0"
            plan = await self.repository.save_plan(
                PlanData(
                    student_id=student_id,
                    goal_id=goal_id,
                    version_no=version,
                    parent_version_id=parent_plan_id,
                    agent_run_id=run.run_id,
                    plan_content=outcome.plan_content,
                    feasibility_score=outcome.feasibility_score,
                    change_reason=(replan_context or {}).get("change_reason"),
                    change_reason_code=(replan_context or {}).get("change_reason_code") or "INIT",
                    milestone_count=len(outcome.milestones),
                    milestones=outcome.milestones,
                )
            )
        else:
            run = await self.repository.save_run(
                RunData(
                    run_uuid=str(uuid4()),
                    student_id=student_id,
                    goal_id=goal_id,
                    input_snapshot={"goal": goal_snapshot},
                    validation_result={"valid": True, "mode": "RULES"},
                    started_at=now,
                    finished_at=now,
                )
            )
            existing = await self.repository.list_plans(student_id)
            version = f"{sum(x.goal_id == goal_id for x in existing) + 1}.0"
            milestones = self._milestones(goal)
            plan = await self.repository.save_plan(
                PlanData(
                    student_id=student_id,
                    goal_id=goal_id,
                    version_no=version,
                    parent_version_id=parent_plan_id,
                    agent_run_id=run.run_id,
                    plan_content={
                        "title": f"{goal.target_title}成长规划",
                        "summary": "按目标倒排，以学习、实践、复盘形成可执行闭环。",
                        "weekly_hours": float(goal.weekly_hours),
                        "generation_mode": "RULES",
                    },
                    milestone_count=len(milestones),
                    milestones=milestones,
                )
            )

        await self._event(
            student_id,
            role,
            "M5",
            "PLAN_REPLAN" if replan_context else "PLAN_GENERATE",
            "career_plan",
            plan.plan_id,
            trace_id,
        )
        return {**asdict(run), "plan_id": plan.plan_id, "plan": asdict(plan)}

    async def get_run(self, student_id: int, run_uuid: str) -> dict:
        run = await self.repository.get_run(student_id, run_uuid)
        if run is None:
            raise BizError("RUN_NOT_FOUND", "规划运行不存在", 404)
        plans = await self.repository.list_plans(student_id)
        plan = next((x for x in plans if x.agent_run_id == run.run_id), None)
        return {
            **asdict(run),
            "plan_id": plan.plan_id if plan else None,
            "plan": asdict(plan) if plan else None,
        }

    async def list_runs(self, student_id: int) -> list[dict]:
        return [asdict(x) for x in await self.repository.list_runs(student_id, "PLAN")]

    async def list_plans(self, student_id: int) -> list[dict]:
        return [asdict(x) for x in await self.repository.list_plans(student_id)]

    async def get_plan(self, student_id: int, plan_id: int) -> dict:
        plan = await self._plan(student_id, plan_id)
        return asdict(plan)

    async def update_draft(
        self, student_id: int, plan_id: int, payload: dict, role: str, trace_id: str
    ) -> dict:
        plan = await self._plan(student_id, plan_id)
        if plan.plan_status != "DRAFT":
            raise BizError("PLAN_STATE_CONFLICT", "只有草稿状态的规划支持直接编辑", 409)
        content = dict(plan.plan_content or {})
        for key in ("title", "summary", "draft_tasks", "risks"):
            if key in payload and payload[key] is not None:
                content[key] = payload[key]
        plan.plan_content = content
        if payload.get("milestones") is not None:
            plan.milestones = payload["milestones"]
            plan.milestone_count = len(plan.milestones)
        saved = await self.repository.save_plan(plan)
        await self._event(student_id, role, "M5", "PLAN_DRAFT_EDIT", "career_plan", plan_id, trace_id)
        return asdict(saved)

    async def replan(
        self,
        student_id: int,
        plan_id: int,
        payload: dict,
        role: str,
        trace_id: str,
    ) -> dict:
        old_plan = await self._plan(student_id, plan_id)
        all_tasks = await self.repository.list_tasks(student_id)
        done_titles = [t.task_title for t in all_tasks if t.status == "DONE"]
        delayed_titles = [t.task_title for t in all_tasks if t.status == "DELAYED"]
        goal = await self.repository.get_goal(student_id, old_plan.goal_id)
        if goal is None:
            raise BizError("GOAL_NOT_FOUND", "关联目标不存在", 404)
        if payload.get("weekly_hours") is not None:
            goal.weekly_hours = float(payload["weekly_hours"])
        if payload.get("target_date") is not None:
            goal.target_date = payload["target_date"]
        await self.repository.save_goal(goal)

        return await self.generate(
            student_id,
            old_plan.goal_id,
            role,
            trace_id,
            replan_context={
                "parent_version": old_plan.version_no,
                "change_reason": payload["change_reason"],
                "change_reason_code": payload.get("change_reason_code", "STUDENT_EDIT"),
                "preserved_completed_tasks": done_titles,
                "delayed_tasks": delayed_titles,
            },
            parent_plan_id=old_plan.plan_id,
        )

    async def activate(self, student_id: int, plan_id: int, role: str, trace_id: str) -> dict:
        plan = await self._plan(student_id, plan_id)
        if plan.plan_status == "ACTIVE":
            tasks = [
                x for x in await self.repository.list_tasks(student_id) if x.plan_id == plan_id
            ]
            return {**asdict(plan), "task_count": len(tasks)}
        if plan.plan_status != "DRAFT":
            raise BizError("PLAN_STATE_CONFLICT", "只有草案可以激活", 409)
        tasks = self._tasks_from_plan(plan)
        activated = await self.repository.activate(plan, tasks)
        await self._event(student_id, role, "M5", "PLAN_ACTIVATE", "career_plan", plan_id, trace_id)
        return {**asdict(activated), "task_count": len(tasks)}

    # ---------------- M5 Interactive Career Chat ----------------
    async def chat(
        self,
        student_id: int,
        message: str,
        run_uuid: str | None,
        role: str,
        trace_id: str,
    ) -> dict:
        run: RunData | None = None
        if run_uuid:
            run = await self.repository.get_run(student_id, run_uuid)
        if run is None:
            existing_chats = await self.repository.list_runs(student_id, "CHAT")
            run = existing_chats[0] if existing_chats else None
        if run is None:
            run = await self.repository.save_run(
                RunData(
                    run_uuid=str(uuid4()),
                    student_id=student_id,
                    run_type="CHAT",
                    run_status="COMPLETED",
                    current_step="CHAT",
                    generation_mode="AGENT",
                    messages=[],
                    started_at=datetime.now(UTC),
                )
            )

        tools = self._build_tools()
        profile_dict = await tools.invoke("read_profile", {"student_id": student_id})
        goals = await self.list_goals(student_id)
        plans = await self.list_plans(student_id)
        tasks = await self.list_tasks(student_id)
        keyword = goals[0]["target_title"][:8] if goals else None
        knowledge = await tools.invoke("search_knowledge", {"keyword": keyword, "top_k": 4})

        context_summary = {
            "profile": profile_dict,
            "goals": goals[:3],
            "active_plan": next((p for p in plans if p["plan_status"] == "ACTIVE"), None),
            "task_stats": {
                "total": len(tasks),
                "done": sum(t["status"] == "DONE" for t in tasks),
                "delayed": sum(t["status"] == "DELAYED" for t in tasks),
            },
        }
        history = list(run.messages or [])
        if self.agent is not None:
            result = await self.agent.chat(
                user_message=message,
                history=history,
                context_summary=context_summary,
                knowledge_chunks=knowledge,
            )
        else:
            result = {
                "reply": "已收到你的咨询，建议先完善能力画像并生成可执行规划。",
                "mode": "RULES",
                "model_name": "rules-fallback",
                "token_usage": {"prompt": 0, "completion": 0, "total": 0},
                "latency_ms": 0,
                "refs": [],
            }

        now_iso = datetime.now(UTC).isoformat()
        seq = len(history) + 1
        history.append({"seq": seq, "role": "user", "content": message, "created_at": now_iso})
        history.append(
            {
                "seq": seq + 1,
                "role": "assistant",
                "content": result["reply"],
                "refs": result["refs"],
                "mode": result["mode"],
                "model_name": result["model_name"],
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        run.messages = history
        run.generation_mode = result["mode"]
        run.model_name = result["model_name"]
        run.token_usage = result["token_usage"]
        run.latency_ms = result["latency_ms"]
        run.retrieval_sources = knowledge
        run.finished_at = datetime.now(UTC)
        saved = await self.repository.save_run(run)
        await self._event(student_id, role, "M5", "AGENT_CHAT", "agent_run", saved.run_id, trace_id)
        return {
            "run_uuid": saved.run_uuid,
            "reply": result["reply"],
            "mode": result["mode"],
            "model_name": result["model_name"],
            "token_usage": result["token_usage"],
            "latency_ms": result["latency_ms"],
            "refs": result["refs"],
            "messages": saved.messages,
        }

    async def get_chat_history(self, student_id: int) -> dict:
        existing_chats = await self.repository.list_runs(student_id, "CHAT")
        if not existing_chats:
            return {"run_uuid": None, "messages": []}
        latest = existing_chats[0]
        return {"run_uuid": latest.run_uuid, "messages": latest.messages}

    # ---------------- M6 Tasks & Milestones ----------------
    async def list_tasks(
        self,
        student_id: int,
        status: str | None = None,
        week_no: int | None = None,
    ) -> list[dict]:
        tasks = await self.repository.list_tasks(student_id)
        return [
            asdict(x)
            for x in tasks
            if (not status or x.status == status) and (week_no is None or x.week_no == week_no)
        ]

    async def create_task(self, student_id: int, payload: dict, role: str, trace_id: str) -> dict:
        plan_id = payload.get("plan_id")
        if plan_id is None:
            plans = await self.repository.list_plans(student_id)
            active = next((p for p in plans if p.plan_status == "ACTIVE"), None)
            plan_id = active.plan_id if active else None
        task = await self.repository.create_task(
            TaskData(
                student_id=student_id,
                plan_id=plan_id,
                week_no=payload.get("week_no", 1),
                task_title=payload["task_title"],
                task_detail=payload.get("task_detail") or payload["task_title"],
                priority=payload.get("priority", "P1"),
                estimated_hours=float(payload.get("estimated_hours", 1.5)),
                due_date=payload.get("due_date") or (date.today() + timedelta(days=7)),
                acceptance_criteria=payload.get("acceptance_criteria") or "完成任务并记录心得",
                status="TODO",
                source_type="MANUAL",
                milestone_no=payload.get("milestone_no"),
            )
        )
        await self._event(
            student_id, role, "M6", "TASK_CREATE", "growth_task", task.task_id, trace_id
        )
        return asdict(task)

    async def update_task(
        self,
        student_id: int,
        task_id: int,
        status: str,
        role: str,
        trace_id: str,
        *,
        delay_reason: str | None = None,
        due_date: date | None = None,
    ) -> dict:
        task = await self._task(student_id, task_id)
        allowed = {
            "TODO": {"DOING", "DONE", "DELAYED", "CANCELLED"},
            "DOING": {"TODO", "DONE", "DELAYED", "CANCELLED"},
            "DELAYED": {"DOING", "DONE", "CANCELLED"},
            "CANCELLED": set(),
            "DONE": set(),
        }
        if status != task.status and status not in allowed.get(task.status, set()):
            raise BizError("TASK_STATE_CONFLICT", "任务状态流转不合法（已完成或已取消任务不可退回）", 409)
        task.status = status
        if delay_reason is not None:
            task.delay_reason = delay_reason
        if due_date is not None:
            task.due_date = due_date
        saved = await self.repository.save_task(task)
        await self._event(student_id, role, "M6", "TASK_UPDATE", "growth_task", task_id, trace_id)
        return asdict(saved)

    async def delay_task(
        self,
        student_id: int,
        task_id: int,
        payload: dict,
        role: str,
        trace_id: str,
    ) -> dict:
        new_status = payload.get("action", "DELAYED")
        if new_status not in {"DELAYED", "CANCELLED"}:
            raise BizError("TASK_ACTION_INVALID", "仅支持延期（DELAYED）或取消（CANCELLED）", 422)
        return await self.update_task(
            student_id,
            task_id,
            new_status,
            role,
            trace_id,
            delay_reason=payload["reason"],
            due_date=payload.get("new_due_date"),
        )

    async def plan_milestones(self, student_id: int, plan_id: int) -> list[dict]:
        plan = await self._plan(student_id, plan_id)
        tasks = [t for t in await self.repository.list_tasks(student_id) if t.plan_id == plan_id]
        result = []
        for idx, m in enumerate(plan.milestones or [], start=1):
            m_no = m.get("no") or m.get("seq") or idx
            m_tasks = [t for t in tasks if t.milestone_no == m_no]
            done = sum(t.status == "DONE" for t in m_tasks)
            result.append(
                {
                    **m,
                    "no": m_no,
                    "task_total": len(m_tasks),
                    "task_done": done,
                    "progress_percent": round(done * 100 / len(m_tasks), 1) if m_tasks else 0.0,
                }
            )
        return result

    async def checkin(
        self,
        student_id: int,
        task_id: int,
        payload: dict,
        key: str | None,
        role: str,
        trace_id: str,
    ) -> dict:
        task = await self._task(student_id, task_id)
        if payload.get("checkin_type") == "MAKEUP" and not payload.get("makeup_reason"):
            raise BizError("MAKEUP_REASON_REQUIRED", "补卡必须填写补卡原因", 422)
        item = await self.repository.add_checkin(task, payload, key)
        await self._event(
            student_id, role, "M6", "TASK_CHECKIN", "task_checkin", item["checkin_id"], trace_id
        )
        return item

    async def list_checkins(self, student_id: int, task_id: int) -> list[dict]:
        await self._task(student_id, task_id)
        return await self.repository.list_checkins(student_id, task_id)

    # ---------------- M7 Weekly Reports & Alerts ----------------
    async def generate_report(
        self,
        student_id: int,
        week_start: date,
        role: str,
        trace_id: str,
        *,
        force: bool = False,
    ) -> dict:
        start = week_start - timedelta(days=week_start.weekday())
        end = start + timedelta(days=6)
        metrics = await self.repository.weekly_metrics(student_id, start, end)
        advice: str | None = None
        advice_mode = "RULES"
        meta: dict[str, Any] = {}

        if self.agent is not None:
            self_reflection = None
            if self.profiles is not None:
                prof = await self.profiles.get(student_id)
                self_reflection = prof.self_reflection if prof else None
            tasks_summary = [
                {
                    "title": t.task_title,
                    "status": t.status,
                    "priority": t.priority,
                    "estimated_hours": t.estimated_hours,
                    "delay_reason": t.delay_reason,
                }
                for t in metrics["tasks"]
            ]
            advice, advice_mode, meta = await self.agent.advise_weekly_report(
                metrics={
                    "task_count": metrics["task_count"],
                    "completed_count": metrics["completed_count"],
                    "delayed_count": metrics["delayed_count"],
                    "completion_rate": metrics["completion_rate"],
                    "estimated_hours": metrics["estimated_hours"],
                    "actual_hours": metrics["actual_hours"],
                },
                tasks_summary=tasks_summary,
                self_reflection=self_reflection,
            )

        report = await self.repository.save_report(
            student_id,
            start,
            end,
            advice=advice,
            advice_mode=advice_mode,
            metrics_ext={"delayed_count": metrics["delayed_count"], **meta},
            force=force,
        )
        await self._event(
            student_id,
            role,
            "M7",
            "WEEKLY_REPORT_GENERATE",
            "growth_weekly_report",
            report["report_id"],
            trace_id,
        )
        return report

    async def report_feedback(
        self,
        student_id: int,
        report_id: int,
        action: str,
        action_text: str | None,
        role: str,
        trace_id: str,
    ) -> dict:
        updated = await self.repository.submit_report_feedback(
            student_id, report_id, action, action_text
        )
        if updated is None:
            raise BizError("REPORT_NOT_FOUND", "成长周报不存在", 404)
        await self._event(
            student_id,
            role,
            "M7",
            "WEEKLY_REPORT_FEEDBACK",
            "growth_weekly_report",
            report_id,
            trace_id,
        )
        return updated

    async def list_reports(self, student_id: int) -> list[dict]:
        return await self.repository.list_reports(student_id)

    async def list_alerts(self, student_id: int) -> list[dict]:
        return await self.repository.list_alerts(student_id)

    async def update_alert(
        self, student_id: int, event_id: int, new_status: str
    ) -> dict:
        updated = await self.repository.update_alert_status(student_id, event_id, new_status)
        if updated is None:
            raise BizError("ALERT_NOT_FOUND", "提醒记录不存在", 404)
        return updated

    # ---------------- Internal Helpers ----------------
    async def _plan(self, student_id: int, plan_id: int):
        plan = await self.repository.get_plan(student_id, plan_id)
        if plan is None:
            raise BizError("PLAN_NOT_FOUND", "规划不存在", 404)
        return plan

    async def _task(self, student_id: int, task_id: int):
        task = await self.repository.get_task(student_id, task_id)
        if task is None:
            raise BizError("TASK_NOT_FOUND", "任务不存在", 404)
        return task

    @staticmethod
    def _milestones(goal: GoalData) -> list[dict]:
        end = goal.target_date or date.today() + timedelta(days=180)
        span = max((end - date.today()).days, 21)
        names = ("夯实核心能力", "完成项目实践", "整理成果并模拟应聘")
        return [
            {
                "no": i,
                "title": name,
                "due_date": (date.today() + timedelta(days=span * i // 3)).isoformat(),
                "acceptance_criteria": ["提交可核验的阶段产出记录"],
            }
            for i, name in enumerate(names, 1)
        ]

    @staticmethod
    def _tasks_from_plan(plan: PlanData) -> list[TaskData]:
        draft_tasks = (plan.plan_content or {}).get("draft_tasks")
        if isinstance(draft_tasks, list) and draft_tasks:
            result: list[TaskData] = []
            for idx, item in enumerate(draft_tasks, start=1):
                raw_due = item.get("due_date")
                try:
                    parsed_due = (
                        date.fromisoformat(raw_due)
                        if isinstance(raw_due, str)
                        else (raw_due or date.today() + timedelta(days=7 * idx))
                    )
                except ValueError:
                    parsed_due = date.today() + timedelta(days=7 * idx)
                priority = item.get("priority", "P1")
                if priority not in {"P0", "P1", "P2"}:
                    priority = "P1"
                result.append(
                    TaskData(
                        student_id=plan.student_id,
                        plan_id=plan.plan_id,
                        week_no=int(item.get("week_no") or min(idx, 4)),
                        task_title=str(item.get("task_title") or f"阶段任务 {idx}")[:250],
                        task_detail=str(item.get("task_detail") or item.get("task_title") or ""),
                        priority=priority,
                        estimated_hours=round(max(float(item.get("estimated_hours") or 1.5), 0.5), 1),
                        due_date=parsed_due,
                        acceptance_criteria=str(
                            item.get("acceptance_criteria") or "提交可核验的学习或实践记录"
                        ),
                        source_type="REPLAN" if plan.parent_version_id else "AGENT",
                        sort_no=idx,
                        milestone_no=int(item.get("milestone_no") or min(idx, 3)),
                    )
                )
            return result

        hours = max(float(plan.plan_content.get("weekly_hours", 5)) / 3, 0.5)
        titles = ("学习目标岗位核心知识", "完成一个可展示的实践成果", "复盘进展并更新求职材料")
        return [
            TaskData(
                student_id=plan.student_id,
                plan_id=plan.plan_id,
                week_no=i,
                task_title=title,
                task_detail=title,
                priority="P0" if i == 1 else "P1",
                estimated_hours=round(hours, 1),
                due_date=date.today() + timedelta(days=7 * i),
                acceptance_criteria="提交可核验的学习或实践记录",
                sort_no=i,
                milestone_no=i,
            )
            for i, title in enumerate(titles, 1)
        ]

    async def _event(
        self,
        student_id: int,
        role: str,
        module: str,
        action: str,
        biz_type: str,
        biz_id: int,
        trace_id: str,
    ) -> None:
        await self.events.record(
            event_type="AUDIT",
            actor_id=student_id,
            actor_role=role,
            module_code=module,
            action_code=action,
            biz_type=biz_type,
            biz_id=biz_id,
            trace_id=trace_id,
        )
