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

# check_plan() exit codes
EXIT_OK = 0
EXIT_MISSING_TAG = 1
EXIT_BAD_INPUT = 2  # unreadable or malformed plan: also fails CI, but distinguishable from 1


class PlanError(ValueError):
    """The plan isn't shaped like `terraform show -json` output where this check needs it."""


def classify_resource(entry: dict) -> str:
    """Verdict for one `resource_changes` entry. Generic: never looks at type or address."""
    if not isinstance(entry, dict) or not isinstance(entry.get("change"), dict):
        raise PlanError("entry has no `change` object")
    change = entry["change"]
    actions = change.get("actions")
    if not isinstance(actions, list) or not all(isinstance(a, str) for a in actions):
        raise PlanError("`change.actions` is not a list of strings")
    if not CHECKED_ACTIONS.intersection(actions):
        return SKIPPED_ACTION  # no-op, read, pure delete

    after = change.get("after")
    if not isinstance(after, dict):
        raise PlanError(f"`change.after` is not an object for actions {actions}")
    # Terraform leaves a value that is unknown until apply OUT of `after` and marks it in
    # `after_unknown` (true for the whole value, an object for parts of it). Absent or null in
    # older or hand-built plans, which means nothing is unknown.
    unknown = change.get("after_unknown")
    if unknown is None:
        unknown = {}
    elif not isinstance(unknown, dict):
        raise PlanError("`change.after_unknown` is not an object")

    # Taggable = the resource can carry tags: a `tags` key in `after` (docstring rule), or in
    # `after_unknown` when the whole tags map is only known at apply. Reading the docstring
    # literally would call that resource "not taggable" and pass it silently; see
    # DESIGN_NOTES.md. A lifecycle configuration has `tags` in neither place.
    if "tags" not in after and not unknown.get("tags"):
        return NOT_TAGGABLE

    # Effective tags: tags_all when known (provider default_tags only show up there), even when
    # null; else tags when known; else nothing is known yet. Unknown means missing: fail closed,
    # ASK.md Q4.
    if "tags_all" in after:
        source = "tags_all"
    elif "tags" in after:
        source = "tags"
    else:
        return MISSING  # whole tags map (and tags_all) only known at apply
    tags = after[source]
    if tags is not None and not isinstance(tags, dict):
        raise PlanError(f"`change.after.{source}` is not an object or null")
    value = (tags or {}).get(REQUIRED_TAG)
    if not isinstance(value, str) or not value.strip():
        return MISSING  # absent, null, non-string, empty or whitespace-only
    return TAGGED


def _resource_changes(plan) -> list:
    if not isinstance(plan, dict):
        raise PlanError("plan is not a JSON object")
    changes = plan.get("resource_changes", [])  # key absent = no changes
    if not isinstance(changes, list):
        raise PlanError("`resource_changes` is not a list")
    return changes


def find_untagged(plan: dict) -> list[str]:
    """
    Addresses of taggable, created/updated resources missing the tag; unique and sorted.
    Raises PlanError if any entry the check has to read is malformed (fail closed).
    """
    missing = set()
    for index, entry in enumerate(_resource_changes(plan)):
        address = entry.get("address") if isinstance(entry, dict) else None
        where = f"resource_changes[{index}]" + (f" ({address})" if address else "")
        try:
            verdict = classify_resource(entry)
        except PlanError as e:
            raise PlanError(f"{where}: {e}") from None
        if verdict == MISSING:
            if not isinstance(address, str) or not address.strip():
                raise PlanError(f"{where}: missing `address`")
            missing.add(address)
    return sorted(missing)


def idempotency_key(plan: dict) -> str:
    """
    sha256 of the canonical JSON (sorted keys, compact separators, UTF-8) of the plan's
    `resource_changes`, the only part of the plan this check reads. Reformatting the file or
    changing metadata the check ignores (e.g. `timestamp`) keeps the key; any change to
    resource_changes produces a new one. Same key => same result, so a reporter can dedupe on it.
    """
    canonical = json.dumps(
        _resource_changes(plan), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_plan(plan_path: str) -> int:
    """
    Returns an exit code: 0 if every taggable resource being created/changed has a non-blank
    `landlord_account_id`, non-zero otherwise (1 = tag missing, 2 = unreadable/malformed plan).
    """
    try:
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
        missing = find_untagged(plan)
        key = idempotency_key(plan)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, PlanError) as e:
        print(f"ERROR: cannot check {plan_path}: {e}", file=sys.stderr)
        return EXIT_BAD_INPUT

    print(f"idempotency_key: {key}")
    for address in missing:
        print(f"MISSING {REQUIRED_TAG}: {address}")
    if missing:
        print(f"FAIL: {len(missing)} resource(s) missing {REQUIRED_TAG}")
        return EXIT_MISSING_TAG
    print(f"OK: every taggable resource being created or updated has {REQUIRED_TAG}")
    return EXIT_OK


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python scripts/cost_tag_check.py <plan.json>", file=sys.stderr)
        sys.exit(EXIT_BAD_INPUT)
    sys.exit(check_plan(sys.argv[1]))
