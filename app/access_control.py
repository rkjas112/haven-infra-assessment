"""
B2, part 1 — implement can_access_screening_report().

Read README.md's domain model first. A ScreeningReport belongs to a Tenant, a Tenant belongs to
a Property, and a Property belongs to a LandlordAccount. A PropertyManager is scoped to exactly
one LandlordAccount.

Work out from that hierarchy which boundary actually gates access to a ScreeningReport.
"""
from app.models import PropertyManager, ScreeningReport, Property, Tenant


def can_access_screening_report(
    actor: PropertyManager,
    report: ScreeningReport,
    *,
    properties: list[Property],
    tenants: list[Tenant],
) -> bool:
    """
    actor: the PropertyManager requesting access
    report: the ScreeningReport they're trying to view
    properties: all known Property records
    tenants: all known Tenant records

    Return True if actor may view report, False otherwise. Fail closed — if anything needed to
    make this determination is missing (tenant not found, property not found), return False.

    The gating boundary is the LandlordAccount: report -> tenant -> property -> landlord
    account, compared with the one account the PropertyManager is scoped to. Access is never
    decided by tenant_id or by a single property.
    """
    # Only PropertyManagers are in scope (ASK.md Q1). Checking the type also stops another
    # object that happens to carry a landlord_account_id (e.g. a Property) passing as an actor.
    if not isinstance(actor, PropertyManager) or not isinstance(report, ScreeningReport):
        return False

    tenant = _exactly_one(t for t in tenants if t.id == report.tenant_id)
    if tenant is None:
        return False

    prop = _exactly_one(p for p in properties if p.id == tenant.property_id)
    if prop is None:
        return False

    # Blank (empty or whitespace-only, as in ASK.md Q4) must never match: "" == "" would grant.
    if _is_blank(prop.landlord_account_id) or _is_blank(actor.landlord_account_id):
        return False

    return prop.landlord_account_id == actor.landlord_account_id


def _is_blank(value) -> bool:
    return not isinstance(value, str) or not value.strip()


def _exactly_one(matches):
    """The single match, or None if there are zero or several (ambiguous data fails closed)."""
    found = list(matches)
    return found[0] if len(found) == 1 else None
