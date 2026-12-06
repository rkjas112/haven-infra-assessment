"""
B2, part 2 — implement the cost-tagging check.

Read fixtures/plan.json for the shape of a `terraform show -json` plan: a `resource_changes`
list, where each entry has a `type`, an `address`, and `change.after`.

Implement check_plan() so it:
  - Looks at every resource whose `change.actions` includes "create" or "update". A replace
    shows up as ["delete", "create"], so it counts. Skip everything else: "no-op", "read" and
    a pure "delete".
  - Only checks resources that can carry tags. An entry is taggable when `change.after` has a
    `tags` key (its value may be null or {}). An entry with no `tags` key, such as a lifecycle
    configuration, is not taggable and must not be flagged.
  - Reads a resource's effective tags from `tags_all` when that key is present, and from `tags`
    otherwise (provider default_tags only show up in `tags_all`).
  - Fails (returns a non-zero exit code) if the effective tags are missing `landlord_account_id`
    or it is blank. That tag identifies the real billing unit, per README.md's domain model —
    not whatever tag the resource happens to already carry.
  - Is idempotent: running this twice against the same plan file produces the same result,
    with no duplicate output and no flipped pass/fail.
  - Prints which specific resource address(es) are missing the tag.

Run manually: python scripts/cost_tag_check.py fixtures/plan.json
"""
import hashlib
import json
import sys

REQUIRED_TAG = "landlord_account_id"  # the billing unit (README). Never tenant_id.
CHECKED_ACTIONS = {"create", "update"}  # a replace (["delete","create"] either order) includes create

# classify_resource() verdicts
MISSING = "missing"
TAGGED = "tagged"
NOT_TAGGABLE = "not_taggable"
SKIPPED_ACTION = "skipped_action"


def classify_resource(entry: dict) -> str:
    """Verdict for one `resource_changes` entry. Generic: never looks at type or address."""
    change = entry["change"]
    if not CHECKED_ACTIONS.intersection(change["actions"]):
        return SKIPPED_ACTION  # no-op, read, pure delete

    after = change["after"]
    if "tags" not in after:
        return NOT_TAGGABLE  # e.g. a lifecycle configuration

    # Provider default_tags only show up in tags_all, so it wins whenever the key is present,
    # even when null (null -> no tags -> fail closed, ASK.md Q4).
    tags = after["tags_all"] if "tags_all" in after else after["tags"]
    value = (tags or {}).get(REQUIRED_TAG)
    if not isinstance(value, str) or not value.strip():
        return MISSING  # absent, null, non-string, empty or whitespace-only
    return TAGGED


def find_untagged(plan: dict) -> list[str]:
    """Addresses of taggable, created/updated resources missing the tag; unique and sorted."""
    return sorted(
        {
            entry["address"]
            for entry in plan.get("resource_changes", [])  # key absent = no changes
            if classify_resource(entry) == MISSING
        }
    )


def idempotency_key(plan: dict) -> str:
    """
    sha256 of the canonical JSON (sorted keys, compact separators, UTF-8) of the plan's
    `resource_changes`, the only part of the plan this check reads. Reformatting the file or
    changing metadata the check ignores (e.g. `timestamp`) keeps the key; any change to
    resource_changes produces a new one. Same key => same result, so a reporter can dedupe on it.
    """
    canonical = json.dumps(
        plan.get("resource_changes", []), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_plan(plan_path: str) -> int:
    """
    Returns an exit code: 0 if every taggable resource being created/changed has a non-blank
    `landlord_account_id`, non-zero otherwise.
    """
    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)

    missing = find_untagged(plan)
    print(f"idempotency_key: {idempotency_key(plan)}")
    for address in missing:
        print(f"MISSING {REQUIRED_TAG}: {address}")
    if missing:
        print(f"FAIL: {len(missing)} resource(s) missing {REQUIRED_TAG}")
        return 1
    print(f"OK: every taggable resource being created or updated has {REQUIRED_TAG}")
    return 0


if __name__ == "__main__":
    sys.exit(check_plan(sys.argv[1]))
