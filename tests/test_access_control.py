"""
Write tests here proving:
  1. A PropertyManager scoped to la-001 (pm-001) is DENIED access to la-002's tenant's
     screening report (rep-002).
  2. The same PropertyManager (pm-001) IS allowed access to their own account's screening
     report (rep-001).

Use the `property_managers`, `properties`, `tenants`, and `screening_reports` fixtures from
conftest.py — don't re-invent the seed data here.
"""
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
