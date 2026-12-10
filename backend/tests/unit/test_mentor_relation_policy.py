from datetime import date

from app.domain.access import MentorRelationPolicy


def test_policy_requires_active_relation_consent_date_scope_and_category() -> None:
    today = date(2026, 12, 8)
    base = {
        "status": "ACTIVE",
        "consent_status": "ACTIVE",
        "valid_from": date(2026, 12, 1),
        "valid_to": date(2026, 12, 31),
        "access_scopes": ["PROFILE_READ", "PLAN_READ"],
        "data_categories": ["PROFILE", "PLAN"],
    }

    assert MentorRelationPolicy.can_access(
        **base,
        scope="PROFILE_READ",
        category="PROFILE",
        on=today,
    )
    assert not MentorRelationPolicy.can_access(
        **{**base, "consent_status": "REVOKED"},
        scope="PROFILE_READ",
        category="PROFILE",
        on=today,
    )
    assert not MentorRelationPolicy.can_access(
        **base, scope="ASSESSMENT_READ", category="PROFILE", on=today
    )
    assert not MentorRelationPolicy.can_access(
        **base, scope="PROFILE_READ", category="ASSESSMENT", on=today
    )
    assert not MentorRelationPolicy.can_access(
        **base, scope="PROFILE_READ", category="PROFILE", on=date(2027, 1, 1)
    )
