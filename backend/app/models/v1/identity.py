import sqlalchemy as sa

from app.models.v1.base import JSON_TYPE, PK_TYPE, V1Base


class SysDict(V1Base):
    __tablename__ = "sys_dict"
    __table_args__ = (
        sa.UniqueConstraint("dict_type", "item_code", "version_no", name="uk_sys_dict_version"),
        sa.CheckConstraint("sort_no >= 0", name="ck_sys_dict_sort"),
        sa.Index("idx_sys_dict_type", "dict_type", "status"),
        sa.Index("idx_sys_dict_parent", "parent_code"),
        sa.Index(
            "uk_sys_dict_current",
            "dict_type",
            "item_code",
            unique=True,
            postgresql_where=sa.text("is_current AND status = 'ACTIVE'"),
        ),
    )

    dict_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    dict_type = sa.Column(sa.String(32), nullable=False)
    item_code = sa.Column(sa.String(64), nullable=False)
    item_name = sa.Column(sa.String(128), nullable=False)
    parent_code = sa.Column(sa.String(64))
    sort_no = sa.Column(sa.Integer, nullable=False, server_default="0")
    extra = sa.Column(JSON_TYPE)
    status = sa.Column(sa.String(16), nullable=False, server_default="ACTIVE")
    source_ref = sa.Column(sa.String(512))
    version_no = sa.Column(sa.String(24), nullable=False, server_default="1.0")
    is_current = sa.Column(sa.Boolean, nullable=False, server_default=sa.true())
    effective_at = sa.Column(sa.DateTime(timezone=True))
    change_note = sa.Column(sa.String(500))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class SysUser(V1Base):
    __tablename__ = "sys_user"
    __table_args__ = (
        sa.UniqueConstraint("login_name", name="uk_sys_user_login_name"),
        sa.UniqueConstraint("employee_no", name="uk_sys_user_employee_no"),
        sa.CheckConstraint("failed_count >= 0", name="ck_sys_user_failed"),
        sa.CheckConstraint("max_students >= 0", name="ck_sys_user_max_students"),
        sa.Index("idx_sys_user_role", "role_code", "account_status"),
        sa.Index("idx_sys_user_dept", "department"),
    )

    user_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    login_name = sa.Column(sa.String(64), nullable=False)
    password_hash = sa.Column(sa.String(255), nullable=False)
    role_code = sa.Column(sa.String(24), nullable=False)
    real_name = sa.Column(sa.String(64), nullable=False)
    account_status = sa.Column(sa.String(16), nullable=False, server_default="ACTIVE")
    employee_no = sa.Column(sa.String(32))
    department = sa.Column(sa.String(128))
    mentor_type = sa.Column(sa.String(24))
    expertise_tags = sa.Column(JSON_TYPE)
    max_students = sa.Column(sa.Integer, nullable=False, server_default="50")
    email_masked = sa.Column(sa.String(128))
    phone_masked = sa.Column(sa.String(32))
    last_login_at = sa.Column(sa.DateTime(timezone=True))
    failed_count = sa.Column(sa.SmallInteger, nullable=False, server_default="0")
    locked_until = sa.Column(sa.DateTime(timezone=True))
    notification_pref = sa.Column(JSON_TYPE)
    last_login_ip = sa.Column(sa.String(64))
    deleted_at = sa.Column(sa.DateTime(timezone=True))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class StudentProfile(V1Base):
    __tablename__ = "student_profile"
    __table_args__ = (
        sa.UniqueConstraint("student_no", name="uk_student_profile_student_no"),
        sa.CheckConstraint(
            "gpa_value IS NULL OR (gpa_value >= 0 AND gpa_scale > 0 AND gpa_value <= gpa_scale)",
            name="ck_student_profile_gpa",
        ),
        sa.CheckConstraint(
            "available_hours >= 0 AND available_hours <= 168",
            name="ck_student_profile_hours",
        ),
        sa.CheckConstraint(
            "profile_completeness BETWEEN 0 AND 100",
            name="ck_student_profile_completeness",
        ),
        sa.CheckConstraint(
            "rank_percent IS NULL OR rank_percent BETWEEN 0 AND 100",
            name="ck_student_profile_rank",
        ),
        sa.CheckConstraint("gpa_scale > 0", name="ck_student_profile_gpa_scale"),
        sa.Index("idx_student_profile_cohort", "cohort_year", "college_code"),
        sa.Index("idx_student_profile_major", "major_code"),
        sa.Index(
            "idx_student_profile_career_preference_gin", "career_preference", postgresql_using="gin"
        ),
        sa.Index("idx_student_profile_skills_gin", "skills", postgresql_using="gin"),
    )

    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT"),
        primary_key=True,
    )
    student_no = sa.Column(sa.String(32), nullable=False)
    cohort_year = sa.Column(sa.SmallInteger, nullable=False)
    college_code = sa.Column(sa.String(64))
    major_code = sa.Column(sa.String(64))
    grade_level = sa.Column(sa.String(16))
    degree_level = sa.Column(sa.String(16), nullable=False, server_default="BACHELOR")
    gpa_value = sa.Column(sa.Numeric(4, 2))
    gpa_scale = sa.Column(sa.Numeric(3, 1), nullable=False, server_default="5.0")
    rank_percent = sa.Column(sa.Numeric(5, 2))
    available_hours = sa.Column(sa.Numeric(4, 1), nullable=False, server_default="10.0")
    constraints = sa.Column(JSON_TYPE)
    profile_completeness = sa.Column(sa.Numeric(5, 2), nullable=False, server_default="0.00")
    consent_status = sa.Column(sa.String(16), nullable=False, server_default="PENDING")
    profile_version = sa.Column(sa.Integer, nullable=False, server_default="1")
    experiences = sa.Column(JSON_TYPE)
    skills = sa.Column(JSON_TYPE)
    last_confirmed_at = sa.Column(sa.DateTime(timezone=True))
    contact_visibility = sa.Column(sa.String(16), nullable=False, server_default="MASKED")
    deleted_at = sa.Column(sa.DateTime(timezone=True))
    career_preference = sa.Column(JSON_TYPE)
    self_reflection = sa.Column(sa.Text)
    preference_version = sa.Column(sa.String(24), nullable=False, server_default="1.0")
    preference_validated_at = sa.Column(sa.DateTime(timezone=True))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


class MentorRelation(V1Base):
    __tablename__ = "mentor_relation"
    __table_args__ = (
        sa.UniqueConstraint("mentor_id", "student_id", "mentor_role", name="uk_mentor_relation"),
        sa.CheckConstraint(
            "valid_to IS NULL OR valid_to >= valid_from", name="ck_mentor_relation_valid"
        ),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= granted_at", name="ck_mentor_relation_revoke"
        ),
        sa.Index("idx_mentor_relation_mentor", "mentor_id", "status"),
        sa.Index("idx_mentor_relation_student", "student_id", "status"),
        sa.Index("idx_mentor_relation_assigned_by", "assigned_by"),
    )

    relation_id = sa.Column(PK_TYPE, sa.Identity(), primary_key=True)
    mentor_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    student_id = sa.Column(
        PK_TYPE,
        sa.ForeignKey("student_profile.student_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    mentor_role = sa.Column(sa.String(16), nullable=False)
    access_scopes = sa.Column(JSON_TYPE, nullable=False)
    valid_from = sa.Column(sa.Date, nullable=False)
    valid_to = sa.Column(sa.Date)
    assigned_by = sa.Column(
        PK_TYPE,
        sa.ForeignKey("sys_user.user_id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
    )
    status = sa.Column(sa.String(16), nullable=False, server_default="ACTIVE")
    data_categories = sa.Column(JSON_TYPE, nullable=False)
    purpose = sa.Column(sa.String(255), nullable=False)
    consent_version = sa.Column(sa.String(24), nullable=False, server_default="1.0")
    granted_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    revoked_at = sa.Column(sa.DateTime(timezone=True))
    revoke_reason = sa.Column(sa.String(255))
    consent_status = sa.Column(sa.String(16), nullable=False, server_default="ACTIVE")
    evidence_ref = sa.Column(sa.String(512))
    created_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
    updated_at = sa.Column(sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
