import sqlalchemy as sa

from app.models.v1.base import JSON_TYPE, PK_TYPE, V1Base


class AssessmentRecord(V1Base):
    __tablename__ = "assessment_record"
    __table_args__ = (
        sa.UniqueConstraint("idempotency_key", name="uk_assessment_record_idempotency_key"),
        sa.CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="ck_assessment_record_duration",
        ),
        sa.CheckConstraint(
            "progress_percent BETWEEN 0 AND 100", name="ck_assessment_record_progress"
        ),
        sa.CheckConstraint("answered_count >= 0", name="ck_assessment_record_count"),
        sa.Index("idx_assessment_record_student", "student_id", "record_status"),
        sa.Index("idx_assessment_record_scale_dict_id", "scale_dict_id"),
    )

    record_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    scale_dict_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("sys_dict.dict_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    scale_version = sa.Column(sa.String(24), nullable=False)
    record_status = sa.Column(sa.String(16), nullable=False, server_default="DRAFT")
    answers = sa.Column(JSON_TYPE)
    answered_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    progress_percent = sa.Column(sa.Numeric(5, 2), nullable=False, server_default="0.00")
    dimension_scores = sa.Column(JSON_TYPE)
    report_snapshot = sa.Column(JSON_TYPE)
    idempotency_key = sa.Column(sa.String(64))
    started_at = sa.Column(sa.DateTime(timezone=True))
    submitted_at = sa.Column(sa.DateTime(timezone=True))
    duration_seconds = sa.Column(sa.Integer)
    visibility = sa.Column(sa.String(16), nullable=False, server_default="PRIVATE")
    student_feedback = sa.Column(sa.Text)
    feedback_action = sa.Column(sa.String(16))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class ResumeDocument(V1Base):
    __tablename__ = "resume_document"
    __table_args__ = (
        sa.UniqueConstraint("storage_key", name="uk_resume_document_storage_key"),
        sa.Index("idx_resume_document_student", "student_id", "parse_status"),
        sa.Index("idx_resume_document_hash", "extracted_text_hash"),
    )

    document_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    file_name = sa.Column(sa.String(255), nullable=False)
    storage_key = sa.Column(sa.String(512), nullable=False)
    file_type = sa.Column(sa.String(16), nullable=False)
    file_size = sa.Column(sa.BigInteger, nullable=False)
    file_purpose = sa.Column(sa.String(64))
    parse_status = sa.Column(sa.String(16), nullable=False, server_default="QUEUED")
    parse_error = sa.Column(sa.String(500))
    parse_attempts = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    parsed_items = sa.Column(JSON_TYPE)
    extracted_text_hash = sa.Column(sa.String(128))
    page_count = sa.Column(sa.SmallInteger)
    uploaded_at = sa.Column(
        sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    retention_until = sa.Column(sa.Date)
    parse_model = sa.Column(sa.String(64))
    item_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    confirmed_at = sa.Column(sa.DateTime(timezone=True))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class CompetencyProfile(V1Base):
    __tablename__ = "competency_profile"
    __table_args__ = (
        sa.UniqueConstraint("student_id", "version_no", name="uk_competency_profile_ver"),
        sa.CheckConstraint(
            "coverage_rate BETWEEN 0 AND 100", name="ck_competency_profile_coverage"
        ),
        sa.Index("idx_competency_profile_current", "student_id", "is_current"),
        sa.Index(
            "uk_competency_profile_student_id_current",
            "student_id",
            unique=True,
            postgresql_where=sa.text("is_current"),
        ),
        sa.Index("idx_competency_profile_evidence_gin", "evidence", postgresql_using="gin"),
    )

    profile_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    version_no = sa.Column(sa.Integer, nullable=False)
    dimension_scores = sa.Column(JSON_TYPE, nullable=False)
    evidence = sa.Column(JSON_TYPE)
    coverage_rate = sa.Column(sa.Numeric(5, 2), nullable=False, server_default="0.00")
    rule_version = sa.Column(sa.String(32), nullable=False)
    created_reason = sa.Column(sa.String(64), nullable=False)
    is_current = sa.Column(sa.Boolean, nullable=False, server_default=sa.false())
    dimension_version = sa.Column(sa.String(24), nullable=False, server_default="1.0")
    evidence_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    profile_status = sa.Column(sa.String(16), nullable=False, server_default="CONFIRMED")
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class CareerTarget(V1Base):
    __tablename__ = "career_target"
    __table_args__ = (
        sa.UniqueConstraint("target_code", "version_no", name="uk_career_target_ver"),
        sa.CheckConstraint("target_type IN ('POSITION','PROGRAM')", name="ck_career_target_type"),
        sa.Index("idx_career_target_query", "target_type", "status", "category"),
        sa.Index("idx_career_target_org", "org_name"),
        sa.Index("idx_career_target_requirements_gin", "requirements", postgresql_using="gin"),
    )

    target_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    target_type = sa.Column(sa.String(16), nullable=False)
    target_code = sa.Column(sa.String(64), nullable=False)
    target_name = sa.Column(sa.String(128), nullable=False)
    category = sa.Column(sa.String(128))
    org_name = sa.Column(sa.String(128))
    industry_code = sa.Column(sa.String(32))
    requirements = sa.Column(JSON_TYPE)
    materials = sa.Column(JSON_TYPE)
    deadlines = sa.Column(JSON_TYPE)
    location_scope = sa.Column(JSON_TYPE)
    salary_range = sa.Column(sa.String(64))
    source_name = sa.Column(sa.String(128), nullable=False)
    source_date = sa.Column(sa.Date)
    verified_at = sa.Column(sa.DateTime(timezone=True))
    academic_year = sa.Column(sa.String(16))
    version_no = sa.Column(sa.String(24), nullable=False)
    status = sa.Column(sa.String(16), nullable=False, server_default="DRAFT")
    source_type = sa.Column(sa.String(24), nullable=False, server_default="OFFICIAL")
    source_url = sa.Column(sa.String(512))
    collected_at = sa.Column(sa.DateTime(timezone=True))
    requirement_version = sa.Column(sa.String(24), nullable=False, server_default="1.0")
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
