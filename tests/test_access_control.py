"""
Write tests here proving:
  1. A PropertyManager scoped to la-001 (pm-001) is DENIED access to la-002's tenant's
     screening report (rep-002).
  2. The same PropertyManager (pm-001) IS allowed access to their own account's screening
     report (rep-001).

Use the `property_managers`, `properties`, `tenants`, and `screening_reports` fixtures from
conftest.py — don't re-invent the seed data here.
"""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.access_control import can_access_screening_report


def by_id(records, record_id):
    """Look up a seed record by id, so tests name the records they use instead of indexing."""
    matches = [r for r in records if r.id == record_id]
    assert len(matches) == 1, f"seed data should contain exactly one {record_id!r}"
    return matches[0]


def test_pm_denied_report_under_another_landlord_account(
    property_managers, properties, tenants, screening_reports
):
    pm_001 = by_id(property_managers, "pm-001")  # scoped to la-001
    rep_002 = by_id(screening_reports, "rep-002")  # ten-002 -> prop-002 -> la-002

    assert pm_001.landlord_account_id == "la-001"
    assert (
        can_access_screening_report(pm_001, rep_002, properties=properties, tenants=tenants)
        is False
    )


def test_pm_allowed_report_under_own_landlord_account(
    property_managers, properties, tenants, screening_reports
):
    pm_001 = by_id(property_managers, "pm-001")  # scoped to la-001
    rep_001 = by_id(screening_reports, "rep-001")  # ten-001 -> prop-001 -> la-001

    assert (
        can_access_screening_report(pm_001, rep_001, properties=properties, tenants=tenants)
        is True
    )


# --- Beyond the required pair: both directions, the account-level boundary, and fail-closed. ---


def test_denial_holds_in_the_other_direction(
    property_managers, properties, tenants, screening_reports
):
    pm_002 = by_id(property_managers, "pm-002")  # scoped to la-002
    rep_001 = by_id(screening_reports, "rep-001")  # under la-001

    assert (
        can_access_screening_report(pm_002, rep_001, properties=properties, tenants=tenants)
        is False
    )


def test_pm_allowed_on_every_property_of_their_account(
    property_managers, properties, tenants, screening_reports
):
    # rep-003 -> ten-003 -> prop-003, a second la-001 property. The boundary is the landlord
    # account, not one property.
    pm_001 = by_id(property_managers, "pm-001")
    rep_003 = by_id(screening_reports, "rep-003")

    assert (
        can_access_screening_report(pm_001, rep_003, properties=properties, tenants=tenants)
        is True
    )


# Fail-closed cases. Each starts from an allowed seed case (pm-001 viewing rep-001) and breaks
# exactly one thing, using copies of the conftest fixtures (dataclasses.replace / filtered lists),
# so the seed data is neither re-invented nor modified.


@pytest.fixture
def allowed_case(property_managers, properties, tenants, screening_reports):
    return SimpleNamespace(
        pm=by_id(property_managers, "pm-001"),
        report=by_id(screening_reports, "rep-001"),
        tenant=by_id(tenants, "ten-001"),
        prop=by_id(properties, "prop-001"),
    )


def test_allowed_case_is_the_baseline(allowed_case, properties, tenants):
    c = allowed_case
    assert can_access_screening_report(c.pm, c.report, properties=properties, tenants=tenants)


def test_denied_when_tenant_not_found(allowed_case, properties, tenants):
    c = allowed_case
    without_tenant = [t for t in tenants if t.id != c.tenant.id]
    assert (
        can_access_screening_report(c.pm, c.report, properties=properties, tenants=without_tenant)
        is False
    )


def test_denied_when_property_not_found(allowed_case, properties, tenants):
    c = allowed_case
    without_property = [p for p in properties if p.id != c.prop.id]
    assert (
        can_access_screening_report(c.pm, c.report, properties=without_property, tenants=tenants)
        is False
    )


def test_denied_when_tenant_id_is_ambiguous(allowed_case, properties, tenants):
    # A second ten-001 record pointing at la-002's property: refuse to guess which is right.
    c = allowed_case
    duplicate = replace(c.tenant, property_id="prop-002")
    assert (
        can_access_screening_report(
            c.pm, c.report, properties=properties, tenants=[*tenants, duplicate]
        )
        is False
    )


def test_denied_for_actor_that_is_not_a_property_manager(allowed_case, properties, tenants):
    # prop-001 carries landlord_account_id="la-001", the same as pm-001; it must not pass as an actor.
    c = allowed_case
    for not_a_pm in (c.prop, c.tenant):
        assert (
            can_access_screening_report(not_a_pm, c.report, properties=properties, tenants=tenants)
            is False
        ), f"{type(not_a_pm).__name__} must not pass as an actor"


def test_blank_account_ids_do_not_match_each_other(allowed_case, properties, tenants):
    c = allowed_case
    for blank in ("", "   "):  # empty and whitespace-only both count as blank
        blank_pm = replace(c.pm, landlord_account_id=blank)
        blank_properties = [
            replace(p, landlord_account_id=blank) if p.id == c.prop.id else p for p in properties
        ]
        assert (
            can_access_screening_report(
                blank_pm, c.report, properties=blank_properties, tenants=tenants
            )
            is False
        ), f"blank account id {blank!r} must not grant access"


def test_denied_when_report_is_not_a_screening_report(allowed_case, properties, tenants):
    # A look-alike with rep-001's tenant_id would be granted if only attributes were checked.
    c = allowed_case
    look_alike = SimpleNamespace(id=c.report.id, tenant_id=c.report.tenant_id)
    assert (
        can_access_screening_report(c.pm, look_alike, properties=properties, tenants=tenants)
        is False
    )
