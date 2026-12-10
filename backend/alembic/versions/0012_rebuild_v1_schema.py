"""按新版数据库设计重建 16 张核心表。"""

import sqlalchemy as sa

from alembic import op
from app.core.schema_v1 import load_schema_statements

revision = "0012_rebuild_v1_schema"
down_revision = "0011_plan_activation_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        raise RuntimeError("0012_rebuild_v1_schema 仅支持 PostgreSQL")

    # 开发环境允许重建。先清理旧 MVP 表，权威脚本再按依赖顺序建立新版结构。
    legacy_tables = sa.inspect(bind).get_table_names()
    for table_name in legacy_tables:
        if table_name != "alembic_version":
            op.execute(sa.text(f'DROP TABLE IF EXISTS "{table_name}" CASCADE'))

    for statement in load_schema_statements():
        op.execute(sa.text(statement))


def downgrade() -> None:
    for table_name in (
        "sys_event",
        "outcome_track",
        "growth_weekly_report",
        "task_checkin",
        "growth_task",
        "career_plan",
        "agent_run",
        "career_goal",
        "career_target",
        "competency_profile",
        "resume_document",
        "assessment_record",
        "mentor_relation",
        "student_profile",
        "sys_user",
        "sys_dict",
    ):
        op.execute(sa.text(f'DROP TABLE IF EXISTS "{table_name}" CASCADE'))
