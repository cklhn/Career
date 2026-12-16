from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.v1.growth import GrowthTask, GrowthWeeklyReport, SysEvent, TaskCheckin
from app.models.v1.planning import AgentRun, CareerGoal, CareerPlan


@dataclass(slots=True)
class GoalData:
    goal_id: int = 0
    student_id: int = 0
    goal_type: str = "POSITION"
    target_id: int | None = None
    target_title: str = ""
    is_primary: bool = True
    priority_weight: float = 1.0
    target_date: date | None = None
    weekly_hours: float = 5
    constraints: dict | None = None
    goal_status: str = "ACTIVE"
    description: str | None = None
    preference_weights: dict | None = None
    hard_constraints: dict | None = None
    soft_preferences: dict | None = None


@dataclass(slots=True)
class RunData:
    run_id: int = 0
    run_uuid: str = ""
    student_id: int = 0
    goal_id: int | None = None
    run_type: str = "PLAN"
    run_status: str = "COMPLETED"
    current_step: str = "FINISHED"
    generation_mode: str = "RULES"
    fallback_reason: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    messages: list[dict] = field(default_factory=list)
    token_usage: dict | None = None
    latency_ms: int | None = None
    input_snapshot: dict = field(default_factory=dict)
    retrieval_sources: list[dict] = field(default_factory=list)
    validation_result: dict = field(default_factory=dict)
    match_score: float | None = None
    match_result: dict | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass(slots=True)
class PlanData:
    plan_id: int = 0
    student_id: int = 0
    goal_id: int = 0
    version_no: str = "1.0"
    parent_version_id: int | None = None
    agent_run_id: int | None = None
    plan_content: dict = field(default_factory=dict)
    feasibility_score: float = 80
    change_reason: str | None = None
    change_reason_code: str | None = None
    plan_status: str = "DRAFT"
    is_current: bool = False
    milestone_count: int = 0
    milestones: list[dict] = field(default_factory=list)
    confirmed_at: datetime | None = None
    activated_at: datetime | None = None


@dataclass(slots=True)
class TaskData:
    task_id: int = 0
    student_id: int = 0
    plan_id: int | None = None
    week_no: int = 1
    task_title: str = ""
    task_detail: str = ""
    priority: str = "P1"
    estimated_hours: float = 1
    due_date: date | None = None
    acceptance_criteria: str = ""
    status: str = "TODO"
    delay_reason: str | None = None
    source_type: str = "AGENT"
    completed_at: datetime | None = None
    checkin_count: int = 0
    sort_no: int = 0
    milestone_no: int | None = None
    depends_on: list[int] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def _local_date(dt: datetime) -> date:
    return dt.astimezone().date() if dt.tzinfo else dt.date()


def _task_in_week(task: TaskData, start: date, end: date, checked_task_ids: set[int]) -> bool:
    if task.task_id in checked_task_ids:
        return True
    if task.completed_at is not None and start <= _local_date(task.completed_at) <= end:
        return True
    created_date = _local_date(task.created_at) if task.created_at is not None else date.today()
    if created_date > end:
        return False
    if task.due_date is not None and start <= task.due_date <= end:
        return True
    if start <= created_date <= end:
        return True
    return False


class InMemoryPlanningV1Repository:
    def __init__(self) -> None:
        self.goals: dict[int, GoalData] = {}
        self.runs: dict[int, RunData] = {}
        self.plans: dict[int, PlanData] = {}
        self.tasks: dict[int, TaskData] = {}
        self.checkins: dict[int, dict] = {}
        self.reports: dict[int, dict] = {}
        self.alerts: dict[int, dict] = {}
        self.ids = {
            "goal": 1,
            "run": 1,
            "plan": 1,
            "task": 1,
            "checkin": 1,
            "report": 1,
            "alert": 1,
        }

    def _id(self, kind: str) -> int:
        value = self.ids[kind]
        self.ids[kind] += 1
        return value

    async def save_goal(self, item: GoalData) -> GoalData:
        if item.is_primary:
            for old in self.goals.values():
                if old.student_id == item.student_id and old.goal_id != item.goal_id:
                    old.is_primary = False
        if not item.goal_id:
            item.goal_id = self._id("goal")
        self.goals[item.goal_id] = item
        return item

    async def delete_goal(self, student_id: int, goal_id: int) -> bool:
        item = self.goals.get(goal_id)
        if item is None or item.student_id != student_id:
            return False
        self.goals.pop(goal_id, None)
        return True

    async def list_goals(self, student_id: int) -> list[GoalData]:
        return [x for x in self.goals.values() if x.student_id == student_id]

    async def get_goal(self, student_id: int, goal_id: int) -> GoalData | None:
        item = self.goals.get(goal_id)
        return item if item and item.student_id == student_id else None

    async def save_run(self, item: RunData) -> RunData:
        item.run_id = item.run_id or self._id("run")
        self.runs[item.run_id] = item
        return item

    async def get_run(self, student_id: int, run_uuid: str) -> RunData | None:
        return next(
            (
                x
                for x in self.runs.values()
                if x.student_id == student_id and x.run_uuid == run_uuid
            ),
            None,
        )

    async def list_runs(self, student_id: int, run_type: str | None = None) -> list[RunData]:
        items = [
            x
            for x in self.runs.values()
            if x.student_id == student_id and (run_type is None or x.run_type == run_type)
        ]
        return list(reversed(items))

    async def save_plan(self, item: PlanData) -> PlanData:
        item.plan_id = item.plan_id or self._id("plan")
        self.plans[item.plan_id] = item
        return item

    async def get_plan(self, student_id: int, plan_id: int) -> PlanData | None:
        item = self.plans.get(plan_id)
        return item if item and item.student_id == student_id else None

    async def list_plans(self, student_id: int) -> list[PlanData]:
        return list(reversed([x for x in self.plans.values() if x.student_id == student_id]))

    async def activate(self, plan: PlanData, tasks: list[TaskData]) -> PlanData:
        now = datetime.now(UTC)
        for old in self.plans.values():
            if old.student_id == plan.student_id and old.goal_id == plan.goal_id:
                old.is_current = False
                if old.plan_id != plan.plan_id and old.plan_status == "ACTIVE":
                    old.plan_status = "ARCHIVED"
        plan.plan_status, plan.is_current = "ACTIVE", True
        plan.confirmed_at = now
        plan.activated_at = now
        for task in tasks:
            task.task_id = self._id("task")
            self.tasks[task.task_id] = task
        return plan

    async def create_task(self, item: TaskData) -> TaskData:
        item.task_id = self._id("task")
        self.tasks[item.task_id] = item
        return item

    async def list_tasks(self, student_id: int) -> list[TaskData]:
        return [x for x in self.tasks.values() if x.student_id == student_id]

    async def get_task(self, student_id: int, task_id: int) -> TaskData | None:
        item = self.tasks.get(task_id)
        return item if item and item.student_id == student_id else None

    async def save_task(self, item: TaskData) -> TaskData:
        if item.status == "DONE" and item.completed_at is None:
            item.completed_at = datetime.now(UTC)
        self.tasks[item.task_id] = item
        return item

    async def add_checkin(self, task: TaskData, payload: dict, key: str | None) -> dict:
        if key:
            found = next((x for x in self.checkins.values() if x["idempotency_key"] == key), None)
            if found:
                return found
        checkin = {
            "checkin_id": self._id("checkin"),
            "task_id": task.task_id,
            "student_id": task.student_id,
            **payload,
            "idempotency_key": key,
            "checkin_date": date.today(),
            "created_at": datetime.now(UTC),
        }
        self.checkins[checkin["checkin_id"]] = checkin
        task.checkin_count += 1
        return checkin

    async def list_checkins(self, student_id: int, task_id: int) -> list[dict]:
        return [
            x
            for x in self.checkins.values()
            if x["student_id"] == student_id and x["task_id"] == task_id
        ]

    async def weekly_metrics(self, student_id: int, start: date, end: date) -> dict:
        checked_task_ids = {
            int(x["task_id"])
            for x in self.checkins.values()
            if x["student_id"] == student_id and start <= x["checkin_date"] <= end
        }
        all_tasks = await self.list_tasks(student_id)
        tasks = [x for x in all_tasks if _task_in_week(x, start, end, checked_task_ids)]
        completed = sum(x.status == "DONE" for x in tasks)
        delayed = sum(x.status == "DELAYED" for x in tasks)
        actual = sum(
            float(x["actual_hours"])
            for x in self.checkins.values()
            if x["student_id"] == student_id and start <= x["checkin_date"] <= end
        )
        estimated = round(sum(float(x.estimated_hours or 0) for x in tasks), 1)
        rate = round(completed * 100 / len(tasks), 2) if tasks else 0.0
        return {
            "tasks": tasks,
            "task_count": len(tasks),
            "completed_count": completed,
            "delayed_count": delayed,
            "completion_rate": rate,
            "estimated_hours": estimated,
            "actual_hours": round(actual, 1),
        }

    async def save_report(
        self,
        student_id: int,
        start: date,
        end: date,
        *,
        advice: str | None = None,
        advice_mode: str = "RULES",
        metrics_ext: dict | None = None,
        force: bool = False,
    ) -> dict:
        existing = [
            x
            for x in self.reports.values()
            if x["student_id"] == student_id and x["week_start"] == start
        ]
        if existing and not force:
            return sorted(existing, key=lambda x: x["version_no"], reverse=True)[0]
        version = max((x["version_no"] for x in existing), default=0) + 1
        m = await self.weekly_metrics(student_id, start, end)
        advice_text = advice or (
            "保持当前节奏" if m["completed_count"] else "先完成一项最高优先级任务"
        )
        report = {
            "report_id": self._id("report"),
            "student_id": student_id,
            "week_start": start,
            "week_end": end,
            "task_count": m["task_count"],
            "completed_count": m["completed_count"],
            "completion_rate": m["completion_rate"],
            "estimated_hours": m["estimated_hours"],
            "actual_hours": m["actual_hours"],
            "advice": advice_text,
            "advice_mode": advice_mode,
            "action": None,
            "action_text": None,
            "metrics_ext": metrics_ext or {"delayed_count": m["delayed_count"]},
            "version_no": version,
            "generated_at": datetime.now(UTC),
        }
        self.reports[report["report_id"]] = report
        if m["task_count"] and (not m["completed_count"] or m["delayed_count"] >= 2):
            alert = {
                "event_id": self._id("alert"),
                "event_type": "ALERT",
                "title": "本周任务进度滞后提醒" if m["delayed_count"] else "本周任务尚未完成",
                "content": advice_text[:500],
                "severity": "MEDIUM",
                "status": "OPEN",
                "created_at": datetime.now(UTC),
            }
            self.alerts[alert["event_id"]] = alert
        return report

    async def submit_report_feedback(
        self, student_id: int, report_id: int, action: str, action_text: str | None
    ) -> dict | None:
        item = self.reports.get(report_id)
        if item is None or item["student_id"] != student_id:
            return None
        item["action"] = action
        item["action_text"] = action_text
        item["confirmed_at"] = datetime.now(UTC)
        return item

    async def list_reports(self, student_id: int) -> list[dict]:
        return sorted(
            [x for x in self.reports.values() if x["student_id"] == student_id],
            key=lambda x: (x["week_start"], x["version_no"]),
            reverse=True,
        )

    async def list_alerts(self, student_id: int) -> list[dict]:
        return list(reversed(list(self.alerts.values())))

    async def update_alert_status(
        self, student_id: int, event_id: int, new_status: str
    ) -> dict | None:
        alert = self.alerts.get(event_id)
        if alert is None:
            return None
        alert["status"] = new_status
        return alert


class SqlAlchemyPlanningV1Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save_goal(self, item: GoalData) -> GoalData:
        if item.is_primary:
            await self.session.execute(
                update(CareerGoal)
                .where(
                    CareerGoal.student_id == item.student_id,
                    CareerGoal.deleted_at.is_(None),
                    CareerGoal.goal_id != item.goal_id,
                )
                .values(is_primary=False)
            )
        model = await self.session.get(CareerGoal, item.goal_id) if item.goal_id else None
        if model is None:
            model = CareerGoal(**{k: v for k, v in asdict(item).items() if k != "goal_id"})
            self.session.add(model)
        else:
            for k, v in asdict(item).items():
                if k != "goal_id":
                    setattr(model, k, v)
        await self.session.flush()
        return _goal(model)

    async def delete_goal(self, student_id: int, goal_id: int) -> bool:
        model = await self.session.get(CareerGoal, goal_id)
        if model is None or model.student_id != student_id or model.deleted_at is not None:
            return False
        model.deleted_at = datetime.now(UTC)
        model.is_primary = False
        await self.session.flush()
        return True

    async def list_goals(self, student_id: int) -> list[GoalData]:
        rows = (
            await self.session.scalars(
                select(CareerGoal)
                .where(CareerGoal.student_id == student_id, CareerGoal.deleted_at.is_(None))
                .order_by(CareerGoal.is_primary.desc(), CareerGoal.created_at.desc())
            )
        ).all()
        return [_goal(x) for x in rows]

    async def get_goal(self, student_id: int, goal_id: int) -> GoalData | None:
        model = await self.session.get(CareerGoal, goal_id)
        return (
            _goal(model)
            if model and model.student_id == student_id and model.deleted_at is None
            else None
        )

    async def save_run(self, item: RunData) -> RunData:
        model = await self.session.get(AgentRun, item.run_id) if item.run_id else None
        data = {k: v for k, v in asdict(item).items() if k != "run_id"}
        if data.get("match_score") is not None:
            data["match_score"] = Decimal(str(data["match_score"]))
        if model is None:
            model = AgentRun(**data)
            self.session.add(model)
        else:
            for k, v in data.items():
                setattr(model, k, v)
        await self.session.flush()
        return _run(model)

    async def get_run(self, student_id: int, run_uuid: str) -> RunData | None:
        model = await self.session.scalar(
            select(AgentRun).where(AgentRun.student_id == student_id, AgentRun.run_uuid == run_uuid)
        )
        return _run(model) if model else None

    async def list_runs(self, student_id: int, run_type: str | None = None) -> list[RunData]:
        stmt = select(AgentRun).where(AgentRun.student_id == student_id)
        if run_type:
            stmt = stmt.where(AgentRun.run_type == run_type)
        rows = (await self.session.scalars(stmt.order_by(AgentRun.created_at.desc()).limit(20))).all()
        return [_run(x) for x in rows]

    async def save_plan(self, item: PlanData) -> PlanData:
        model = await self.session.get(CareerPlan, item.plan_id) if item.plan_id else None
        data = {k: v for k, v in asdict(item).items() if k != "plan_id"}
        if data.get("feasibility_score") is not None:
            data["feasibility_score"] = Decimal(str(data["feasibility_score"]))
        if model is None:
            model = CareerPlan(**data)
            self.session.add(model)
        else:
            for k, v in data.items():
                setattr(model, k, v)
        await self.session.flush()
        return _plan(model)

    async def get_plan(self, student_id: int, plan_id: int) -> PlanData | None:
        model = await self.session.get(CareerPlan, plan_id)
        return _plan(model) if model and model.student_id == student_id else None

    async def list_plans(self, student_id: int) -> list[PlanData]:
        rows = (
            await self.session.scalars(
                select(CareerPlan)
                .where(CareerPlan.student_id == student_id)
                .order_by(CareerPlan.created_at.desc())
            )
        ).all()
        return [_plan(x) for x in rows]

    async def activate(self, plan: PlanData, tasks: list[TaskData]) -> PlanData:
        model = await self.session.get(CareerPlan, plan.plan_id)
        if model.plan_status == "ACTIVE":
            return _plan(model)
        now = datetime.now(UTC)
        await self.session.execute(
            update(CareerPlan)
            .where(
                CareerPlan.student_id == plan.student_id,
                CareerPlan.goal_id == plan.goal_id,
                CareerPlan.plan_id != plan.plan_id,
                CareerPlan.plan_status == "ACTIVE",
            )
            .values(plan_status="ARCHIVED", is_current=False)
        )
        model.plan_status = "ACTIVE"
        model.is_current = True
        model.confirmed_by = plan.student_id
        model.confirmed_at = now
        model.activated_at = now
        for task in tasks:
            self.session.add(
                GrowthTask(**{k: v for k, v in asdict(task).items() if k != "task_id"})
            )
        await self.session.flush()
        return _plan(model)

    async def create_task(self, item: TaskData) -> TaskData:
        model = GrowthTask(**{k: v for k, v in asdict(item).items() if k != "task_id"})
        self.session.add(model)
        await self.session.flush()
        return _task(model)

    async def list_tasks(self, student_id: int) -> list[TaskData]:
        rows = (
            await self.session.scalars(
                select(GrowthTask)
                .where(GrowthTask.student_id == student_id)
                .order_by(GrowthTask.week_no, GrowthTask.sort_no, GrowthTask.due_date)
            )
        ).all()
        return [_task(x) for x in rows]

    async def get_task(self, student_id: int, task_id: int) -> TaskData | None:
        model = await self.session.get(GrowthTask, task_id)
        return _task(model) if model and model.student_id == student_id else None

    async def save_task(self, item: TaskData) -> TaskData:
        model = await self.session.get(GrowthTask, item.task_id)
        model.status = item.status
        model.delay_reason = item.delay_reason
        if item.due_date is not None:
            model.due_date = item.due_date
        if item.status == "DONE" and model.completed_at is None:
            model.completed_at = datetime.now(UTC)
        await self.session.flush()
        return _task(model)

    async def add_checkin(self, task: TaskData, payload: dict, key: str | None) -> dict:
        if key:
            found = await self.session.scalar(
                select(TaskCheckin).where(TaskCheckin.idempotency_key == key)
            )
            if found:
                return _checkin(found)
        sequence = (
            await self.session.scalar(
                select(func.count(TaskCheckin.checkin_id)).where(
                    TaskCheckin.task_id == task.task_id, TaskCheckin.checkin_date == date.today()
                )
            )
            or 0
        ) + 1
        model = TaskCheckin(
            task_id=task.task_id,
            student_id=task.student_id,
            content=payload["content"],
            actual_hours=payload["actual_hours"],
            checkin_type=payload.get("checkin_type", "NORMAL"),
            makeup_reason=payload.get("makeup_reason"),
            proof=payload.get("proof"),
            idempotency_key=key,
            checkin_date=date.today(),
            checkin_seq=sequence,
        )
        self.session.add(model)
        task_model = await self.session.get(GrowthTask, task.task_id)
        task_model.checkin_count += 1
        await self.session.flush()
        return _checkin(model)

    async def list_checkins(self, student_id: int, task_id: int) -> list[dict]:
        rows = (
            await self.session.scalars(
                select(TaskCheckin)
                .where(TaskCheckin.student_id == student_id, TaskCheckin.task_id == task_id)
                .order_by(TaskCheckin.created_at.desc())
            )
        ).all()
        return [_checkin(x) for x in rows]

    async def weekly_metrics(self, student_id: int, start: date, end: date) -> dict:
        checked_rows = (
            await self.session.scalars(
                select(TaskCheckin.task_id)
                .where(
                    TaskCheckin.student_id == student_id,
                    TaskCheckin.checkin_date.between(start, end),
                )
                .distinct()
            )
        ).all()
        checked_task_ids = {int(tid) for tid in checked_rows if tid is not None}
        all_tasks = await self.list_tasks(student_id)
        tasks = [x for x in all_tasks if _task_in_week(x, start, end, checked_task_ids)]
        completed = sum(x.status == "DONE" for x in tasks)
        delayed = sum(x.status == "DELAYED" for x in tasks)
        actual = await self.session.scalar(
            select(func.coalesce(func.sum(TaskCheckin.actual_hours), 0)).where(
                TaskCheckin.student_id == student_id, TaskCheckin.checkin_date.between(start, end)
            )
        )
        estimated = round(sum(float(x.estimated_hours or 0) for x in tasks), 1)
        rate = round(completed * 100 / len(tasks), 2) if tasks else 0.0
        return {
            "tasks": tasks,
            "task_count": len(tasks),
            "completed_count": completed,
            "delayed_count": delayed,
            "completion_rate": rate,
            "estimated_hours": estimated,
            "actual_hours": round(float(actual or 0), 1),
        }

    async def save_report(
        self,
        student_id: int,
        start: date,
        end: date,
        *,
        advice: str | None = None,
        advice_mode: str = "RULES",
        metrics_ext: dict | None = None,
        force: bool = False,
    ) -> dict:
        existing = await self.session.scalar(
            select(GrowthWeeklyReport)
            .where(
                GrowthWeeklyReport.student_id == student_id, GrowthWeeklyReport.week_start == start
            )
            .order_by(GrowthWeeklyReport.version_no.desc())
        )
        if existing and not force:
            return _report(existing)
        next_version = (existing.version_no + 1) if existing else 1
        m = await self.weekly_metrics(student_id, start, end)
        advice_text = advice or (
            "保持当前节奏" if m["completed_count"] else "先完成一项最高优先级任务"
        )
        model = GrowthWeeklyReport(
            student_id=student_id,
            week_start=start,
            week_end=end,
            task_count=m["task_count"],
            completed_count=m["completed_count"],
            completion_rate=Decimal(str(m["completion_rate"])),
            estimated_hours=Decimal(str(m["estimated_hours"])),
            actual_hours=Decimal(str(m["actual_hours"])),
            advice=advice_text,
            advice_mode=advice_mode,
            metrics_ext=metrics_ext or {"delayed_count": m["delayed_count"]},
            version_no=next_version,
            generated_at=datetime.now(UTC),
            source_snapshot={"task_ids": [x.task_id for x in m["tasks"]]},
        )
        self.session.add(model)
        if m["task_count"] and (not m["completed_count"] or m["delayed_count"] >= 2):
            dedup = f"weekly:{student_id}:{start.isoformat()}:v{next_version}"
            exists_alert = await self.session.scalar(
                select(SysEvent).where(SysEvent.dedup_key == dedup)
            )
            if exists_alert is None:
                self.session.add(
                    SysEvent(
                        event_type="ALERT",
                        user_id=student_id,
                        module_code="M7",
                        action_code="WEEKLY_LOW_PROGRESS",
                        biz_type="growth_weekly_report",
                        title="本周任务进度滞后提醒" if m["delayed_count"] else "本周任务尚未完成",
                        content=advice_text[:500],
                        severity="MEDIUM",
                        dedup_key=dedup,
                    )
                )
        await self.session.flush()
        return _report(model)

    async def submit_report_feedback(
        self, student_id: int, report_id: int, action: str, action_text: str | None
    ) -> dict | None:
        model = await self.session.get(GrowthWeeklyReport, report_id)
        if model is None or model.student_id != student_id:
            return None
        model.action = action
        model.action_text = action_text
        model.confirmed_at = datetime.now(UTC)
        await self.session.flush()
        return _report(model)

    async def list_reports(self, student_id: int) -> list[dict]:
        rows = (
            await self.session.scalars(
                select(GrowthWeeklyReport)
                .where(GrowthWeeklyReport.student_id == student_id)
                .order_by(GrowthWeeklyReport.week_start.desc(), GrowthWeeklyReport.version_no.desc())
            )
        ).all()
        return [_report(x) for x in rows]

    async def list_alerts(self, student_id: int) -> list[dict]:
        rows = (
            await self.session.scalars(
                select(SysEvent)
                .where(SysEvent.user_id == student_id, SysEvent.event_type == "ALERT")
                .order_by(SysEvent.created_at.desc())
            )
        ).all()
        return [
            {
                "event_id": x.event_id,
                "event_type": x.event_type,
                "title": x.title,
                "content": x.content,
                "severity": x.severity,
                "status": x.status,
                "created_at": x.created_at,
            }
            for x in rows
        ]

    async def update_alert_status(
        self, student_id: int, event_id: int, new_status: str
    ) -> dict | None:
        model = await self.session.get(SysEvent, event_id)
        if model is None or model.user_id != student_id or model.event_type != "ALERT":
            return None
        model.status = new_status
        model.read_at = datetime.now(UTC)
        await self.session.commit()
        return {
            "event_id": model.event_id,
            "event_type": model.event_type,
            "title": model.title,
            "content": model.content,
            "severity": model.severity,
            "status": model.status,
            "created_at": model.created_at,
        }


def _goal(x):
    return GoalData(
        goal_id=x.goal_id,
        student_id=x.student_id,
        goal_type=x.goal_type,
        target_id=x.target_id,
        target_title=x.target_title,
        is_primary=x.is_primary,
        priority_weight=float(x.priority_weight),
        target_date=x.target_date,
        weekly_hours=float(x.weekly_hours),
        constraints=x.constraints,
        goal_status=x.goal_status,
        description=x.description,
        preference_weights=x.preference_weights,
        hard_constraints=x.hard_constraints,
        soft_preferences=x.soft_preferences,
    )


def _run(x):
    return RunData(
        run_id=x.run_id,
        run_uuid=x.run_uuid,
        student_id=x.student_id,
        goal_id=x.goal_id,
        run_type=x.run_type,
        run_status=x.run_status,
        current_step=x.current_step or "FINISHED",
        generation_mode=x.generation_mode,
        fallback_reason=x.fallback_reason,
        model_name=x.model_name,
        prompt_version=x.prompt_version,
        messages=list(x.messages or []),
        token_usage=x.token_usage,
        latency_ms=x.latency_ms,
        input_snapshot=dict(x.input_snapshot or {}),
        retrieval_sources=list(x.retrieval_sources or []),
        validation_result=dict(x.validation_result or {}),
        match_score=float(x.match_score) if x.match_score is not None else None,
        match_result=x.match_result,
        started_at=x.started_at,
        finished_at=x.finished_at,
    )


def _plan(x):
    return PlanData(
        plan_id=x.plan_id,
        student_id=x.student_id,
        goal_id=x.goal_id,
        version_no=x.version_no,
        parent_version_id=x.parent_version_id,
        agent_run_id=x.agent_run_id,
        plan_content=dict(x.plan_content or {}),
        feasibility_score=float(x.feasibility_score) if x.feasibility_score is not None else 80.0,
        change_reason=x.change_reason,
        change_reason_code=x.change_reason_code,
        plan_status=x.plan_status,
        is_current=x.is_current,
        milestone_count=x.milestone_count,
        milestones=list(x.milestones or []),
        confirmed_at=x.confirmed_at,
        activated_at=x.activated_at,
    )


def _task(x):
    return TaskData(
        task_id=x.task_id,
        student_id=x.student_id,
        plan_id=x.plan_id,
        week_no=x.week_no or 1,
        task_title=x.task_title,
        task_detail=x.task_detail or "",
        priority=x.priority,
        estimated_hours=float(x.estimated_hours) if x.estimated_hours is not None else 1.0,
        due_date=x.due_date,
        acceptance_criteria=x.acceptance_criteria or "",
        status=x.status,
        delay_reason=x.delay_reason,
        source_type=x.source_type,
        completed_at=x.completed_at,
        checkin_count=x.checkin_count,
        sort_no=x.sort_no,
        milestone_no=x.milestone_no,
        depends_on=x.depends_on,
        created_at=x.created_at or datetime.now(UTC),
    )


def _checkin(x):
    return {
        "checkin_id": x.checkin_id,
        "task_id": x.task_id,
        "student_id": x.student_id,
        "content": x.content,
        "actual_hours": float(x.actual_hours),
        "checkin_type": x.checkin_type,
        "makeup_reason": x.makeup_reason,
        "proof": x.proof,
        "idempotency_key": x.idempotency_key,
        "checkin_date": x.checkin_date,
        "created_at": x.created_at,
    }


def _report(x):
    return {
        "report_id": x.report_id,
        "student_id": x.student_id,
        "week_start": x.week_start,
        "week_end": x.week_end,
        "task_count": x.task_count,
        "completed_count": x.completed_count,
        "completion_rate": float(x.completion_rate),
        "estimated_hours": float(x.estimated_hours),
        "actual_hours": float(x.actual_hours or 0),
        "advice": x.advice,
        "advice_mode": x.advice_mode or "RULES",
        "action": x.action,
        "action_text": x.action_text,
        "metrics_ext": x.metrics_ext or {},
        "version_no": x.version_no,
        "generated_at": x.generated_at,
        "confirmed_at": x.confirmed_at,
    }
