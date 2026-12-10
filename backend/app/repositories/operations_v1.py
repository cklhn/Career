from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.v1.growth import GrowthTask, GrowthWeeklyReport, OutcomeTrack, SysEvent
from app.models.v1.identity import StudentProfile, SysDict, SysUser
from app.models.v1.planning import AgentRun, CareerGoal, CareerPlan
from app.seed.targets import DEMO_EXTRA_DICTS


@dataclass(slots=True)
class OutcomeData:
    track_id: int = 0
    student_id: int = 0
    track_type: str = "JOB"
    org_name: str = ""
    role_name: str = ""
    target_id: int | None = None
    channel: str | None = None
    batch_no: str | None = None
    started_at: date | None = None
    deadline: date | None = None
    current_stage: str = "PREPARING"
    result_status: str | None = None
    salary_range: str | None = None
    materials: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    review: dict = field(default_factory=dict)
    notes: str | None = None
    visibility: str = "PRIVATE"


class InMemoryOperationsV1Repository:
    def __init__(self) -> None:
        self.outcomes: dict[int, OutcomeData] = {}
        self.dicts: dict[int, dict[str, Any]] = {}
        next_id = 5000
        for dict_type, code, name, parent, sort_no, extra in DEMO_EXTRA_DICTS:
            next_id += 1
            self.dicts[next_id] = {
                "dict_id": next_id,
                "dict_type": dict_type,
                "item_code": code,
                "item_name": name,
                "parent_code": parent,
                "sort_no": sort_no,
                "extra": extra,
                "status": "ACTIVE",
                "version_no": "1.0",
                "is_current": True,
                "change_note": "内置初始化配置",
            }
        self._next_dict_id = next_id + 1

    async def save_outcome(self, item: OutcomeData) -> OutcomeData:
        item.track_id = item.track_id or len(self.outcomes) + 1
        self.outcomes[item.track_id] = item
        return item

    async def get_outcome(self, student_id: int, track_id: int) -> OutcomeData | None:
        item = self.outcomes.get(track_id)
        return item if item and item.student_id == student_id else None

    async def list_outcomes(self, student_id: int) -> list[OutcomeData]:
        return [x for x in self.outcomes.values() if x.student_id == student_id]

    async def dashboard(self) -> dict:
        by_type: dict[str, int] = {}
        by_stage: dict[str, int] = {}
        for item in self.outcomes.values():
            by_type[item.track_type] = by_type.get(item.track_type, 0) + 1
            by_stage[item.current_stage] = by_stage.get(item.current_stage, 0) + 1
        return {
            "users": 4,
            "students": 1,
            "active_goals": 0,
            "active_plans": 0,
            "open_tasks": 0,
            "outcomes": len(self.outcomes),
            "ai_runs_total": 0,
            "ai_mode_counts": {"AGENT": 0, "RULES": 0},
            "by_track_type": by_type,
            "by_stage": by_stage,
            "by_college": {"CS": 1},
            "by_major": {"SE": 1},
            "metrics_definition": "统计仅基于授权业务库聚合，不含原始测评答卷与个人敏感信息。",
            "updated_at": datetime.now(UTC).isoformat(),
        }

    async def dashboard_trend(self) -> list[dict]:
        return [
            {"week": "最近第1周", "reports": 0, "avg_completion_rate": 0.0, "outcomes": len(self.outcomes)}
        ]

    async def export_students(self) -> list[dict]:
        return [
            {
                "student_id": 1001,
                "student_no": "****0001",
                "real_name": "演**",
                "college_code": "CS",
                "major_code": "SE",
                "grade_level": "大二",
                "profile_completeness": 60.0,
            }
        ]

    async def list_dicts(self, dict_type: str | None = None) -> list[dict]:
        return [
            x
            for x in self.dicts.values()
            if x["is_current"] and (dict_type is None or x["dict_type"] == dict_type)
        ]

    async def publish_dict(self, payload: dict) -> dict:
        dict_type = payload["dict_type"]
        item_code = payload["item_code"]
        ver = 1
        for existing in self.dicts.values():
            if existing["dict_type"] == dict_type and existing["item_code"] == item_code:
                existing["is_current"] = False
                ver += 1
        new_id = self._next_dict_id
        self._next_dict_id += 1
        item = {
            "dict_id": new_id,
            "dict_type": dict_type,
            "item_code": item_code,
            "item_name": payload["item_name"],
            "parent_code": payload.get("parent_code"),
            "sort_no": payload.get("sort_no", 0),
            "extra": payload.get("extra"),
            "status": payload.get("status", "ACTIVE"),
            "version_no": payload.get("version_no") or f"{ver}.0",
            "is_current": True,
            "change_note": payload.get("change_note"),
        }
        self.dicts[new_id] = item
        return item

    async def update_warning_rule(self, dict_id: int, payload: dict) -> dict | None:
        item = self.dicts.get(dict_id)
        if item is None or item["dict_type"] != "WARNING_RULE":
            return None
        if payload.get("status"):
            item["status"] = payload["status"]
        if payload.get("extra") is not None:
            item["extra"] = payload["extra"]
        if payload.get("item_name"):
            item["item_name"] = payload["item_name"]
        if payload.get("change_note") is not None:
            item["change_note"] = payload["change_note"]
        return item

    async def update_event(self, event_id: int, updates: dict) -> dict | None:
        return None


class SqlAlchemyOperationsV1Repository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save_outcome(self, item: OutcomeData) -> OutcomeData:
        model = await self.session.get(OutcomeTrack, item.track_id) if item.track_id else None
        if model is None:
            model = OutcomeTrack()
            self.session.add(model)
        for key, value in asdict(item).items():
            if key != "track_id":
                setattr(model, key, value)
        model.stage_updated_at = datetime.now(UTC)
        await self.session.flush()
        return _outcome(model)

    async def get_outcome(self, student_id: int, track_id: int) -> OutcomeData | None:
        model = await self.session.get(OutcomeTrack, track_id)
        return (
            _outcome(model)
            if model and model.student_id == student_id and model.deleted_at is None
            else None
        )

    async def list_outcomes(self, student_id: int) -> list[OutcomeData]:
        rows = (
            await self.session.scalars(
                select(OutcomeTrack)
                .where(OutcomeTrack.student_id == student_id, OutcomeTrack.deleted_at.is_(None))
                .order_by(OutcomeTrack.updated_at.desc())
            )
        ).all()
        return [_outcome(x) for x in rows]

    async def dashboard(self) -> dict:
        async def count(model, *conditions):
            return int(
                await self.session.scalar(
                    select(func.count()).select_from(model).where(*conditions)
                )
                or 0
            )

        type_rows = (
            await self.session.execute(
                select(OutcomeTrack.track_type, func.count())
                .where(OutcomeTrack.deleted_at.is_(None))
                .group_by(OutcomeTrack.track_type)
            )
        ).all()
        stage_rows = (
            await self.session.execute(
                select(OutcomeTrack.current_stage, func.count())
                .where(OutcomeTrack.deleted_at.is_(None))
                .group_by(OutcomeTrack.current_stage)
            )
        ).all()
        college_rows = (
            await self.session.execute(
                select(StudentProfile.college_code, func.count()).group_by(
                    StudentProfile.college_code
                )
            )
        ).all()
        major_rows = (
            await self.session.execute(
                select(StudentProfile.major_code, func.count()).group_by(StudentProfile.major_code)
            )
        ).all()
        ai_rows = (
            await self.session.execute(
                select(AgentRun.generation_mode, func.count()).group_by(AgentRun.generation_mode)
            )
        ).all()
        ai_mode_counts = {str(k or "RULES"): int(v) for k, v in ai_rows}

        return {
            "users": await count(SysUser, SysUser.deleted_at.is_(None)),
            "students": await count(StudentProfile),
            "active_goals": await count(
                CareerGoal, CareerGoal.goal_status == "ACTIVE", CareerGoal.deleted_at.is_(None)
            ),
            "active_plans": await count(CareerPlan, CareerPlan.plan_status == "ACTIVE"),
            "open_tasks": await count(
                GrowthTask, GrowthTask.status.in_(["TODO", "DOING", "DELAYED"])
            ),
            "outcomes": await count(OutcomeTrack, OutcomeTrack.deleted_at.is_(None)),
            "ai_runs_total": sum(ai_mode_counts.values()),
            "ai_mode_counts": ai_mode_counts,
            "by_track_type": {str(k): int(v) for k, v in type_rows if k},
            "by_stage": {str(k): int(v) for k, v in stage_rows if k},
            "by_college": {str(k or "未填写"): int(v) for k, v in college_rows},
            "by_major": {str(k or "未填写"): int(v) for k, v in major_rows},
            "metrics_definition": "统计仅基于授权业务库聚合，不含原始测评答卷与个人敏感信息；单校演示环境开放全量汇总。",
            "updated_at": datetime.now(UTC).isoformat(),
        }

    async def dashboard_trend(self) -> list[dict]:
        rows = (
            await self.session.execute(
                select(
                    GrowthWeeklyReport.week_start,
                    func.count(GrowthWeeklyReport.report_id),
                    func.avg(GrowthWeeklyReport.completion_rate),
                )
                .group_by(GrowthWeeklyReport.week_start)
                .order_by(GrowthWeeklyReport.week_start.desc())
                .limit(8)
            )
        ).all()
        return [
            {
                "week": str(week),
                "reports": int(cnt),
                "avg_completion_rate": round(float(avg_rate or 0), 1),
            }
            for week, cnt, avg_rate in reversed(rows)
        ]

    async def export_students(self) -> list[dict]:
        rows = (
            await self.session.execute(
                select(StudentProfile, SysUser).join(
                    SysUser, SysUser.user_id == StudentProfile.student_id
                )
            )
        ).all()
        return [
            {
                "student_id": profile.student_id,
                "student_no": f"****{profile.student_no[-4:]}",
                "real_name": user.real_name[:1] + "**",
                "college_code": profile.college_code,
                "major_code": profile.major_code,
                "grade_level": profile.grade_level,
                "profile_completeness": float(profile.profile_completeness or 0),
            }
            for profile, user in rows
        ]

    async def list_dicts(self, dict_type: str | None = None) -> list[dict]:
        stmt = select(SysDict).where(SysDict.is_current.is_(True))
        if dict_type:
            stmt = stmt.where(SysDict.dict_type == dict_type)
        rows = (await self.session.scalars(stmt.order_by(SysDict.dict_type, SysDict.sort_no))).all()
        return [_dict_item(x) for x in rows]

    async def publish_dict(self, payload: dict) -> dict:
        dict_type = payload["dict_type"]
        item_code = payload["item_code"]
        existing_count = int(
            await self.session.scalar(
                select(func.count(SysDict.dict_id)).where(
                    SysDict.dict_type == dict_type, SysDict.item_code == item_code
                )
            )
            or 0
        )
        await self.session.execute(
            update(SysDict)
            .where(SysDict.dict_type == dict_type, SysDict.item_code == item_code)
            .values(is_current=False)
        )
        model = SysDict(
            dict_type=dict_type,
            item_code=item_code,
            item_name=payload["item_name"],
            parent_code=payload.get("parent_code"),
            sort_no=payload.get("sort_no", 0),
            extra=payload.get("extra"),
            status=payload.get("status", "ACTIVE"),
            source_ref=payload.get("source_ref") or "管理员后台配置",
            version_no=payload.get("version_no") or f"{existing_count + 1}.0",
            is_current=True,
            change_note=payload.get("change_note"),
        )
        self.session.add(model)
        await self.session.flush()
        return _dict_item(model)

    async def update_warning_rule(self, dict_id: int, payload: dict) -> dict | None:
        model = await self.session.get(SysDict, dict_id)
        if model is None or model.dict_type != "WARNING_RULE":
            return None
        if payload.get("status"):
            model.status = payload["status"]
        if payload.get("extra") is not None:
            model.extra = payload["extra"]
        if payload.get("item_name"):
            model.item_name = payload["item_name"]
        if payload.get("change_note") is not None:
            model.change_note = payload["change_note"]
        await self.session.flush()
        return _dict_item(model)

    async def update_event(self, event_id: int, updates: dict) -> dict | None:
        model = await self.session.get(SysEvent, event_id)
        if model is None:
            return None
        for key, value in updates.items():
            setattr(model, key, value)
        await self.session.commit()
        return {
            "event_id": model.event_id,
            "action_code": model.action_code,
            "student_id": model.user_id,
            "actor_id": model.actor_id,
            "title": model.title,
            "content": model.content,
            "payload": model.payload,
            "status": model.status,
            "created_at": model.created_at,
        }


def _outcome(model: OutcomeTrack) -> OutcomeData:
    return OutcomeData(**{key: getattr(model, key) for key in OutcomeData.__dataclass_fields__})


def _dict_item(model: SysDict) -> dict:
    return {
        "dict_id": model.dict_id,
        "dict_type": model.dict_type,
        "item_code": model.item_code,
        "item_name": model.item_name,
        "parent_code": model.parent_code,
        "sort_no": model.sort_no,
        "extra": model.extra,
        "status": model.status,
        "version_no": model.version_no,
        "is_current": model.is_current,
        "change_note": model.change_note,
    }
