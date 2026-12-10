import sqlalchemy as sa

from app.models.v1.base import JSON_TYPE, PK_TYPE, V1Base


class GrowthTask(V1Base):
    __tablename__ = "growth_task"
    __table_args__ = (
        sa.CheckConstraint(
            "estimated_hours IS NULL OR estimated_hours > 0", name="ck_growth_task_hours"
        ),
        sa.CheckConstraint("priority IN ('P0','P1','P2')", name="ck_growth_task_priority"),
        sa.CheckConstraint("checkin_count >= 0", name="ck_growth_task_count"),
        sa.Index("idx_growth_task_student", "student_id", "status"),
        sa.Index("idx_growth_task_plan", "plan_id", "week_no"),
        sa.Index("idx_growth_task_due", "due_date", "status"),
    )

    task_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    plan_id = sa.Column(
        PK_TYPE, sa.ForeignKey("career_plan.plan_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    week_no = sa.Column(sa.SmallInteger)
    task_title = sa.Column(sa.String(255), nullable=False)
    task_detail = sa.Column(sa.Text)
    priority = sa.Column(sa.String(8), nullable=False, server_default="P1")
    estimated_hours = sa.Column(sa.Numeric(4, 1))
    due_date = sa.Column(sa.Date)
    acceptance_criteria = sa.Column(sa.Text)
    status = sa.Column(sa.String(16), nullable=False, server_default="TODO")
    delay_reason = sa.Column(sa.String(500))
    source_type = sa.Column(sa.String(16), nullable=False, server_default="AGENT")
    completed_at = sa.Column(sa.DateTime(timezone=True))
    checkin_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    sort_no = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    milestone_no = sa.Column(sa.SmallInteger)
    depends_on = sa.Column(JSON_TYPE)
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class TaskCheckin(V1Base):
    __tablename__ = "task_checkin"
    __table_args__ = (
        sa.UniqueConstraint("idempotency_key", name="uk_task_checkin_idempotency_key"),
        sa.UniqueConstraint("task_id", "checkin_date", "checkin_seq", name="uk_task_checkin_daily"),
        sa.CheckConstraint("actual_hours >= 0.1", name="ck_task_checkin_hours"),
        sa.CheckConstraint("checkin_seq >= 1", name="ck_task_checkin_seq"),
        sa.Index("idx_task_checkin_student", "student_id", "checkin_date"),
        sa.Index("idx_task_checkin_task", "task_id"),
    )

    checkin_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    task_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("growth_task.task_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    content = sa.Column(sa.Text, nullable=False)
    actual_hours = sa.Column(sa.Numeric(4, 1), nullable=False)
    checkin_type = sa.Column(sa.String(16), nullable=False, server_default="NORMAL")
    makeup_reason = sa.Column(sa.String(255))
    checkin_date = sa.Column(sa.Date, nullable=False)
    proof = sa.Column(JSON_TYPE)
    idempotency_key = sa.Column(sa.String(64))
    checkin_seq = sa.Column(sa.SmallInteger, nullable=False, server_default="1")
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class GrowthWeeklyReport(V1Base):
    __tablename__ = "growth_weekly_report"
    __table_args__ = (
        sa.UniqueConstraint("student_id", "week_start", "version_no", name="uk_weekly_report_week"),
        sa.CheckConstraint("completion_rate BETWEEN 0 AND 100", name="ck_weekly_report_rate"),
        sa.CheckConstraint(
            "task_count >= 0 AND completed_count >= 0 AND completed_count <= task_count",
            name="ck_weekly_report_count",
        ),
        sa.CheckConstraint(
            "actual_hours IS NULL OR actual_hours >= 0", name="ck_weekly_report_hours"
        ),
        sa.CheckConstraint("week_end >= week_start", name="ck_weekly_week"),
        sa.Index("idx_growth_weekly_student", "student_id", "week_start"),
        sa.Index("idx_growth_weekly_report_agent_run_id", "agent_run_id"),
    )

    report_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    week_start = sa.Column(sa.Date, nullable=False)
    week_end = sa.Column(sa.Date, nullable=False)
    task_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    completed_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    completion_rate = sa.Column(sa.Numeric(5, 2), nullable=False, server_default="0.00")
    estimated_hours = sa.Column(sa.Numeric(6, 1), nullable=False, server_default="0.0")
    actual_hours = sa.Column(sa.Numeric(6, 1))
    metrics_ext = sa.Column(JSON_TYPE)
    advice = sa.Column(sa.Text)
    advice_mode = sa.Column(sa.String(16), server_default="RULES")
    action = sa.Column(sa.String(16))
    action_text = sa.Column(sa.Text)
    generated_at = sa.Column(sa.DateTime(timezone=True))
    confirmed_at = sa.Column(sa.DateTime(timezone=True))
    version_no = sa.Column(sa.SmallInteger, nullable=False, server_default="1")
    agent_run_id = sa.Column(
        PK_TYPE, sa.ForeignKey("agent_run.run_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    source_snapshot = sa.Column(JSON_TYPE)
    reminder_sent_at = sa.Column(sa.DateTime(timezone=True))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class OutcomeTrack(V1Base):
    __tablename__ = "outcome_track"
    __table_args__ = (
        sa.CheckConstraint(
            "deadline IS NULL OR started_at IS NULL OR deadline >= started_at",
            name="ck_outcome_track_deadline",
        ),
        sa.Index("idx_outcome_track_student", "student_id", "track_type", "current_stage"),
        sa.Index("idx_outcome_track_next", "next_action_at"),
        sa.Index("idx_outcome_track_target", "target_id"),
        sa.Index("idx_outcome_track_verified_by", "verified_by"),
        sa.Index("idx_outcome_track_events_gin", "events", postgresql_using="gin"),
    )

    track_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    track_type = sa.Column(sa.String(16), nullable=False)
    org_name = sa.Column(sa.String(128), nullable=False)
    role_name = sa.Column(sa.String(128), nullable=False)
    target_id = sa.Column(
        PK_TYPE, sa.ForeignKey("career_target.target_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    channel = sa.Column(sa.String(64))
    batch_no = sa.Column(sa.String(32))
    started_at = sa.Column(sa.Date)
    deadline = sa.Column(sa.Date)
    current_stage = sa.Column(sa.String(32), nullable=False)
    stage_updated_at = sa.Column(sa.DateTime(timezone=True))
    next_action_at = sa.Column(sa.DateTime(timezone=True))
    result_status = sa.Column(sa.String(32))
    proof_status = sa.Column(sa.String(16))
    verify_status = sa.Column(sa.String(16))
    verified_by = sa.Column(
        PK_TYPE, sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    salary_range = sa.Column(sa.String(64))
    events = sa.Column(JSON_TYPE)
    materials = sa.Column(JSON_TYPE)
    review = sa.Column(JSON_TYPE)
    notes = sa.Column(sa.Text)
    visibility = sa.Column(sa.String(16), nullable=False, server_default="PRIVATE")
    gap_refs = sa.Column(JSON_TYPE)
    deleted_at = sa.Column(sa.DateTime(timezone=True))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class SysEvent(V1Base):
    __tablename__ = "sys_event"
    __table_args__ = (
        sa.UniqueConstraint("dedup_key", name="uk_sys_event_dedup_key"),
        sa.Index("idx_sys_event_user", "user_id", "read_at", "created_at"),
        sa.Index("idx_sys_event_type", "event_type", "severity", "created_at"),
        sa.Index("idx_sys_event_biz", "biz_type", "biz_id"),
        sa.Index("idx_sys_event_actor", "actor_id", "created_at"),
        sa.Index("idx_sys_event_related_task_id", "related_task_id"),
        sa.Index("idx_sys_event_payload_gin", "payload", postgresql_using="gin"),
    )

    event_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    event_type = sa.Column(sa.String(16), nullable=False)
    user_id = sa.Column(
        PK_TYPE, sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    actor_id = sa.Column(
        PK_TYPE, sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    actor_role = sa.Column(sa.String(24))
    module_code = sa.Column(sa.String(32))
    action_code = sa.Column(sa.String(64))
    biz_type = sa.Column(sa.String(32))
    biz_id = sa.Column(sa.BigInteger)
    title = sa.Column(sa.String(255))
    content = sa.Column(sa.String(1000))
    payload = sa.Column(JSON_TYPE)
    severity = sa.Column(sa.String(16))
    result = sa.Column(sa.String(16), nullable=False, server_default="SUCCESS")
    trace_id = sa.Column(sa.String(64))
    ip_address = sa.Column(sa.String(64))
    user_agent = sa.Column(sa.String(255))
    read_at = sa.Column(sa.DateTime(timezone=True))
    snooze_until = sa.Column(sa.DateTime(timezone=True))
    dedup_key = sa.Column(sa.String(128))
    from_status = sa.Column(sa.String(32))
    to_status = sa.Column(sa.String(32))
    reason = sa.Column(sa.String(500))
    before_data = sa.Column(JSON_TYPE)
    after_data = sa.Column(JSON_TYPE)
    remind_at = sa.Column(sa.DateTime(timezone=True))
    status = sa.Column(sa.String(16), nullable=False, server_default="OPEN")
    related_task_id = sa.Column(
        PK_TYPE, sa.ForeignKey("growth_task.task_id", onupdate="CASCADE", ondelete="RESTRICT")
    )
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
