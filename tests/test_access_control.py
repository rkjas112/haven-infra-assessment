"""
Write tests here proving:
  1. A PropertyManager scoped to la-001 (pm-001) is DENIED access to la-002's tenant's
     screening report (rep-002).
  2. The same PropertyManager (pm-001) IS allowed access to their own account's screening
     report (rep-001).

Use the `property_managers`, `properties`, `tenants`, and `screening_reports` fixtures from
conftest.py — don't re-invent the seed data here.
"""
from types import SimpleNamespace

from app.access_control import can_access_screening_report
from app.models import Property, PropertyManager, ScreeningReport, Tenant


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


# In-memory records for the fail-closed cases; the seed data stays untouched.
PM = PropertyManager(id="pm-x", name="X", landlord_account_id="la-x")
PROP = Property(id="prop-x", landlord_account_id="la-x", address="1 Test St")
TENANT = Tenant(id="ten-x", name="T", property_id="prop-x")
REPORT = ScreeningReport(id="rep-x", tenant_id="ten-x", ssn_last4="0000", credit_score=700)


def test_in_memory_baseline_is_allowed():
    # Control case: each fail-closed test below breaks exactly one thing relative to this.
    assert can_access_screening_report(PM, REPORT, properties=[PROP], tenants=[TENANT]) is True


def test_denied_when_tenant_not_found():
    assert can_access_screening_report(PM, REPORT, properties=[PROP], tenants=[]) is False


def test_denied_when_property_not_found():
    assert can_access_screening_report(PM, REPORT, properties=[], tenants=[TENANT]) is False


def test_denied_when_tenant_id_is_ambiguous():
    # Same tenant id on two properties under different accounts: refuse to guess.
    other_prop = Property(id="prop-y", landlord_account_id="la-y", address="2 Test St")
    duplicate = Tenant(id="ten-x", name="T2", property_id="prop-y")
    assert (
        can_access_screening_report(
            PM, REPORT, properties=[PROP, other_prop], tenants=[TENANT, duplicate]
        )
        is False
    )


def test_denied_for_actor_that_is_not_a_property_manager():
    # A Property also carries landlord_account_id="la-x"; it must not pass as an actor.
    assert can_access_screening_report(PROP, REPORT, properties=[PROP], tenants=[TENANT]) is False
    assert can_access_screening_report(TENANT, REPORT, properties=[PROP], tenants=[TENANT]) is False


def test_blank_account_ids_do_not_match_each_other():
    for blank in ("", "   "):  # empty and whitespace-only both count as blank
        blank_pm = PropertyManager(id="pm-b", name="B", landlord_account_id=blank)
        blank_prop = Property(id="prop-x", landlord_account_id=blank, address="1 Test St")
        assert (
            can_access_screening_report(
                blank_pm, REPORT, properties=[blank_prop], tenants=[TENANT]
            )
            is False
        ), f"blank account id {blank!r} must not grant access"


def test_denied_when_report_is_not_a_screening_report():
    # A look-alike with a matching tenant_id would be granted if only attributes were checked.
    look_alike = SimpleNamespace(id="rep-x", tenant_id="ten-x")
    assert (
        can_access_screening_report(PM, look_alike, properties=[PROP], tenants=[TENANT]) is False
    )
