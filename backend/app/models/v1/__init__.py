"""与新版数据库设计一一对应的 16 张核心表。"""

from app.models.v1.base import V1Base
from app.models.v1.exploration import (
    AssessmentRecord,
    CareerTarget,
    CompetencyProfile,
    ResumeDocument,
)
from app.models.v1.growth import (
    GrowthTask,
    GrowthWeeklyReport,
    OutcomeTrack,
    SysEvent,
    TaskCheckin,
)
from app.models.v1.identity import MentorRelation, StudentProfile, SysDict, SysUser
from app.models.v1.planning import AgentRun, CareerGoal, CareerPlan

__all__ = [
    "AgentRun",
    "AssessmentRecord",
    "CareerGoal",
    "CareerPlan",
    "CareerTarget",
    "CompetencyProfile",
    "GrowthTask",
    "GrowthWeeklyReport",
    "MentorRelation",
    "OutcomeTrack",
    "ResumeDocument",
    "StudentProfile",
    "SysDict",
    "SysEvent",
    "SysUser",
    "TaskCheckin",
    "V1Base",
]
