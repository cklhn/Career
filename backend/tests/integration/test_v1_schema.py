from sqlalchemy import ForeignKeyConstraint, Index, UniqueConstraint

from app.core.schema_v1 import load_schema_statements
from app.models.v1 import V1Base

EXPECTED_TABLES = {
    "sys_dict",
    "sys_user",
    "student_profile",
    "mentor_relation",
    "assessment_record",
    "resume_document",
    "competency_profile",
    "career_target",
    "career_goal",
    "agent_run",
    "career_plan",
    "growth_task",
    "task_checkin",
    "growth_weekly_report",
    "outcome_track",
    "sys_event",
}

EXPECTED_COLUMN_COUNTS = {
    "sys_dict": 15,
    "sys_user": 21,
    "student_profile": 26,
    "mentor_relation": 19,
    "assessment_record": 19,
    "resume_document": 20,
    "competency_profile": 13,
    "career_target": 24,
    "career_goal": 18,
    "agent_run": 28,
    "career_plan": 19,
    "growth_task": 20,
    "task_checkin": 12,
    "growth_weekly_report": 22,
    "outcome_track": 27,
    "sys_event": 29,
}


def test_v1_metadata_contains_exactly_the_sixteen_authoritative_tables() -> None:
    assert set(V1Base.metadata.tables) == EXPECTED_TABLES


def test_v1_metadata_preserves_partial_unique_indexes() -> None:
    expected = {
        "career_goal": "uk_career_goal_primary",
        "career_plan": "uk_career_plan_current",
        "competency_profile": "uk_competency_profile_student_id_current",
    }

    for table_name, index_name in expected.items():
        table = V1Base.metadata.tables[table_name]
        indexes = {item.name: item for item in table.indexes if isinstance(item, Index)}
        assert index_name in indexes
        assert indexes[index_name].dialect_options["postgresql"]["where"] is not None


def test_v1_metadata_declares_required_relationships() -> None:
    expected = {
        ("student_profile", "student_id", "sys_user.user_id"),
        ("mentor_relation", "mentor_id", "sys_user.user_id"),
        ("mentor_relation", "student_id", "student_profile.student_id"),
        ("career_goal", "target_id", "career_target.target_id"),
        ("career_plan", "agent_run_id", "agent_run.run_id"),
        ("growth_task", "plan_id", "career_plan.plan_id"),
        ("task_checkin", "task_id", "growth_task.task_id"),
        ("outcome_track", "target_id", "career_target.target_id"),
    }
    actual: set[tuple[str, str, str]] = set()

    for table in V1Base.metadata.tables.values():
        for constraint in table.constraints:
            if not isinstance(constraint, ForeignKeyConstraint):
                continue
            for element in constraint.elements:
                actual.add((table.name, element.parent.name, element.target_fullname))

    assert expected <= actual


def test_v1_primary_keys_are_named_by_the_database_design() -> None:
    expected = {
        "sys_dict": "dict_id",
        "sys_user": "user_id",
        "student_profile": "student_id",
        "mentor_relation": "relation_id",
        "assessment_record": "record_id",
        "resume_document": "document_id",
        "competency_profile": "profile_id",
        "career_target": "target_id",
        "career_goal": "goal_id",
        "agent_run": "run_id",
        "career_plan": "plan_id",
        "growth_task": "task_id",
        "task_checkin": "checkin_id",
        "growth_weekly_report": "report_id",
        "outcome_track": "track_id",
        "sys_event": "event_id",
    }

    for table_name, primary_key in expected.items():
        table = V1Base.metadata.tables[table_name]
        assert [column.name for column in table.primary_key.columns] == [primary_key]
        assert not any(
            isinstance(constraint, UniqueConstraint) and constraint.name == "legacy"
            for constraint in table.constraints
        )


def test_v1_tables_include_every_database_design_field() -> None:
    assert {
        table_name: len(V1Base.metadata.tables[table_name].columns)
        for table_name in EXPECTED_COLUMN_COUNTS
    } == EXPECTED_COLUMN_COUNTS

    assert set(V1Base.metadata.tables["student_profile"].columns.keys()) >= {
        "student_no",
        "career_preference",
        "self_reflection",
        "preference_version",
        "preference_validated_at",
    }
    assert set(V1Base.metadata.tables["agent_run"].columns.keys()) >= {
        "run_uuid",
        "input_snapshot",
        "data_versions",
        "retrieval_sources",
        "validation_result",
        "match_result",
    }
    assert set(V1Base.metadata.tables["sys_event"].columns.keys()) >= {
        "dedup_key",
        "before_data",
        "after_data",
        "related_task_id",
    }


def test_v1_migration_loader_returns_transaction_free_postgresql_statements() -> None:
    statements = load_schema_statements()

    create_tables = [item for item in statements if item.startswith("CREATE TABLE")]
    assert len(create_tables) == 16
    assert create_tables[0].startswith("CREATE TABLE sys_dict")
    assert create_tables[-1].startswith("CREATE TABLE sys_event")
    assert not any(item in {"BEGIN", "COMMIT"} for item in statements)
    assert statements[-1].startswith("COMMENT ON COLUMN sys_event.created_at")


def test_v1_migration_loader_keeps_dollar_quoted_function_as_one_statement() -> None:
    statements = load_schema_statements()

    function_statements = [
        item for item in statements if item.startswith("CREATE OR REPLACE FUNCTION")
    ]
    assert len(function_statements) == 1
    assert "NEW.updated_at = now();" in function_statements[0]
    assert function_statements[0].endswith("$$ LANGUAGE plpgsql")
