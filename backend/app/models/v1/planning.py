import sqlalchemy as sa

from app.models.v1.base import JSON_TYPE, PK_TYPE, V1Base


class CareerGoal(V1Base):
    __tablename__ = "career_goal"
    __table_args__ = (
        sa.CheckConstraint("priority_weight BETWEEN 0.01 AND 9.99", name="ck_career_goal_weight"),
        sa.CheckConstraint(
            "weekly_hours >= 1 AND weekly_hours <= 168", name="ck_career_goal_hours"
        ),
        sa.Index("idx_career_goal_student", "student_id", "goal_status"),
        sa.Index("idx_career_goal_target", "target_id"),
        sa.Index(
            "uk_career_goal_primary",
            "student_id",
            unique=True,
            postgresql_where=sa.text("is_primary AND deleted_at IS NULL"),
        ),
    )

    goal_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    goal_type = sa.Column(sa.String(24), nullable=False)
    target_id = sa.Column(
        PK_TYPE, sa.ForeignKey("career_target.target_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    target_title = sa.Column(sa.String(255), nullable=False)
    is_primary = sa.Column(sa.Boolean, nullable=False, server_default=sa.false())
    priority_weight = sa.Column(sa.Numeric(5, 2), nullable=False, server_default="1.00")
    target_date = sa.Column(sa.Date)
    weekly_hours = sa.Column(sa.Numeric(4, 1), nullable=False, server_default="10.0")
    constraints = sa.Column(JSON_TYPE)
    goal_status = sa.Column(sa.String(16), nullable=False, server_default="ACTIVE")
    description = sa.Column(sa.String(500))
    preference_weights = sa.Column(JSON_TYPE)
    hard_constraints = sa.Column(JSON_TYPE)
    soft_preferences = sa.Column(JSON_TYPE)
    deleted_at = sa.Column(sa.DateTime(timezone=True))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class AgentRun(V1Base):
    __tablename__ = "agent_run"
    __table_args__ = (
        sa.UniqueConstraint("run_uuid", name="uk_agent_run_run_uuid"),
        sa.CheckConstraint("latency_ms IS NULL OR latency_ms >= 0", name="ck_agent_run_latency"),
        sa.CheckConstraint(
            "match_score IS NULL OR match_score BETWEEN 0 AND 100", name="ck_agent_run_score"
        ),
        sa.Index("idx_agent_run_student", "student_id", "run_type", "created_at"),
        sa.Index("idx_agent_run_status", "run_status"),
        sa.Index("idx_agent_run_goal_id", "goal_id"),
    )

    run_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    run_uuid = sa.Column(sa.String(64), nullable=False)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    goal_id = sa.Column(
        PK_TYPE, sa.ForeignKey("career_goal.goal_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    run_type = sa.Column(sa.String(16), nullable=False)
    run_status = sa.Column(sa.String(24), nullable=False, server_default="QUEUED")
    current_step = sa.Column(sa.String(32))
    generation_mode = sa.Column(sa.String(16), nullable=False, server_default="AGENT")
    fallback_reason = sa.Column(sa.String(500))
    model_name = sa.Column(sa.String(128))
    prompt_version = sa.Column(sa.String(32))
    messages = sa.Column(JSON_TYPE)
    token_usage = sa.Column(JSON_TYPE)
    latency_ms = sa.Column(sa.Integer)
    error_code = sa.Column(sa.String(64))
    error_summary = sa.Column(sa.String(500))
    started_at = sa.Column(sa.DateTime(timezone=True))
    finished_at = sa.Column(sa.DateTime(timezone=True))
    input_snapshot = sa.Column(JSON_TYPE)
    data_versions = sa.Column(JSON_TYPE)
    retrieval_sources = sa.Column(JSON_TYPE)
    validation_result = sa.Column(JSON_TYPE)
    confirm_status = sa.Column(sa.String(16), nullable=False, server_default="PENDING")
    confirmed_at = sa.Column(sa.DateTime(timezone=True))
    match_score = sa.Column(sa.Numeric(5, 2))
    match_result = sa.Column(JSON_TYPE)
    rule_version = sa.Column(sa.String(32))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class CareerPlan(V1Base):
    __tablename__ = "career_plan"
    __table_args__ = (
        sa.UniqueConstraint("goal_id", "version_no", name="uk_career_plan_ver"),
        sa.CheckConstraint(
            "feasibility_score IS NULL OR feasibility_score BETWEEN 0 AND 100",
            name="ck_career_plan_feasibility",
        ),
        sa.Index("idx_career_plan_student", "student_id", "plan_status"),
        sa.Index("idx_career_plan_goal", "goal_id", "is_current"),
        sa.Index("idx_career_plan_run", "agent_run_id"),
        sa.Index("idx_career_plan_parent_version_id", "parent_version_id"),
        sa.Index("idx_career_plan_confirmed_by", "confirmed_by"),
        sa.Index(
            "uk_career_plan_current",
            "student_id",
            "goal_id",
            unique=True,
            postgresql_where=sa.text("is_current"),
        ),
    )

    plan_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    goal_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("career_goal.goal_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no = sa.Column(sa.String(24), nullable=False)
    parent_version_id = sa.Column(
        PK_TYPE, sa.ForeignKey("career_plan.plan_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    agent_run_id = sa.Column(
        PK_TYPE, sa.ForeignKey("agent_run.run_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    plan_content = sa.Column(JSON_TYPE)
    feasibility_score = sa.Column(sa.Numeric(5, 2))
    change_reason = sa.Column(sa.Text)
    plan_status = sa.Column(sa.String(16), nullable=False, server_default="DRAFT")
    is_current = sa.Column(sa.Boolean, nullable=False, server_default=sa.false())
    confirmed_by = sa.Column(
        PK_TYPE, sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    confirmed_at = sa.Column(sa.DateTime(timezone=True))
    activated_at = sa.Column(sa.DateTime(timezone=True))
    milestone_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    change_reason_code = sa.Column(sa.String(32))
    milestones = sa.Column(JSON_TYPE)
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
