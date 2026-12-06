"""
Write tests here proving:
  1. Happy path: running the check against fixtures/plan.json flags the resources that are
     missing `landlord_account_id` and passes the rest. Work out the right result for every
     entry in the fixture from the rules in scripts/cost_tag_check.py.
  2. Idempotency: running the check twice against the same plan file produces the same
     result both times, with no duplicated output.

Use a test double / your own in-memory plan dict where you don't need a real file on disk —
you don't need to shell out to the real script for every case.
"""
from scripts.cost_tag_check import check_plan
import json
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.cost_tag_check as ctc

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "plan.json"

# Expected verdict for every entry in fixtures/plan.json, worked out from the docstring rules.
EXPECTED = {
    "aws_s3_bucket.landlord_media[0]": "tagged",
    "aws_s3_bucket.listing_media": "missing",  # only tenant_id: the wrong key
    "aws_lambda_function.mls_feed_sync": "missing",  # tags {}; no exemption for shared (ASK Q3)
    "aws_lambda_function.screening_report_export": "tagged",  # update; tenant_id ignored
    "aws_s3_bucket_lifecycle_configuration.listing_media_archive": "not_taggable",  # no tags key
    "aws_lambda_function.report_worker": "tagged",  # replace ["delete", "create"] counts
    "aws_s3_bucket.audit_logs": "tagged",  # tags {} but tags_all has it (default_tags)
    "aws_lambda_function.legacy_exporter": "skipped_action",  # pure delete
    "aws_s3_bucket.scratch": "missing",  # tags: null -> taggable, and missing
    "aws_lambda_function.notifier": "skipped_action",  # no-op
}
EXPECTED_MISSING = sorted(a for a, v in EXPECTED.items() if v == "missing")


def load_fixture():
    return json.loads(FIXTURE.read_text())


def test_expected_table_covers_every_fixture_entry():
    assert sorted(rc["address"] for rc in load_fixture()["resource_changes"]) == sorted(EXPECTED)


@pytest.mark.parametrize("address", sorted(EXPECTED))
def test_fixture_entry_verdict(address):
    entry = next(rc for rc in load_fixture()["resource_changes"] if rc["address"] == address)
    assert ctc.classify_resource(entry) == EXPECTED[address]


def test_find_untagged_on_fixture():
    assert ctc.find_untagged(load_fixture()) == EXPECTED_MISSING


def test_check_plan_on_fixture_fails_and_names_only_the_missing(capsys):
    assert ctc.check_plan(str(FIXTURE)) == 1
    out = capsys.readouterr().out
    for address in EXPECTED:
        assert (address in out) == (address in EXPECTED_MISSING), address


# --- Idempotency -------------------------------------------------------------------------------


def rc(address, actions, after):
    """In-memory `resource_changes` entry (test double for terraform show -json output)."""
    return {"address": address, "type": address.split(".")[0], "change": {"actions": actions, "after": after}}


def test_rerun_on_same_plan_file_is_identical(capsys):
    first_code = ctc.check_plan(str(FIXTURE))
    first_out = capsys.readouterr().out
    second_code = ctc.check_plan(str(FIXTURE))
    second_out = capsys.readouterr().out

    assert (first_code, first_out) == (second_code, second_out)  # no flip, no drift
    for address in EXPECTED_MISSING:
        assert first_out.count(address) == 1  # no duplicated output
    assert first_out.splitlines()[0] == f"idempotency_key: {ctc.idempotency_key(load_fixture())}"


def test_duplicate_address_is_reported_once_and_fails_closed():
    good = rc("aws_s3_bucket.dup", ["create"], {"tags": {"landlord_account_id": "la-001"}})
    bad = rc("aws_s3_bucket.dup", ["create"], {"tags": {}})
    assert ctc.find_untagged({"resource_changes": [bad, bad]}) == ["aws_s3_bucket.dup"]
    # Conflicting duplicates: flagged if any copy fails, in either order.
    assert ctc.find_untagged({"resource_changes": [good, bad]}) == ["aws_s3_bucket.dup"]
    assert ctc.find_untagged({"resource_changes": [bad, good]}) == ["aws_s3_bucket.dup"]


def test_idempotency_key_ignores_formatting_and_unread_metadata(tmp_path, capsys):
    plan = load_fixture()
    reformatted = tmp_path / "plan.json"
    reformatted.write_text(json.dumps({"timestamp": "2026-12-06T00:00:00Z", **plan}, indent=4))

    assert ctc.check_plan(str(reformatted)) == 1
    assert capsys.readouterr().out.splitlines()[0] == (
        f"idempotency_key: {ctc.idempotency_key(plan)}"
    )


def test_idempotency_key_changes_when_resource_changes_change():
    plan = load_fixture()
    edited = json.loads(json.dumps(plan))
    edited["resource_changes"][1]["change"]["after"]["tags"]["landlord_account_id"] = "la-001"
    assert ctc.idempotency_key(edited) != ctc.idempotency_key(plan)
    assert ctc.idempotency_key(plan) == ctc.idempotency_key(load_fixture())  # deterministic


# --- Generic per-resource parsing (in-memory doubles; nothing tied to the fixture's resources) ---

LA = {"landlord_account_id": "la-001"}


@pytest.mark.parametrize(
    "entry, expected",
    [
        # Any address shape and any resource type: modules, for_each keys, unseen types.
        (rc('module.landlord["la-009"].aws_dynamodb_table.events', ["create"], {"tags": {}}), "missing"),
        (rc('module.landlord["la-009"].aws_dynamodb_table.events', ["create"], {"tags": LA}), "tagged"),
        (rc("aws_sqs_queue.jobs[3]", ["update"], {"tags": {"tenant_id": "ten-9"}}), "missing"),
        # Actions.
        (rc("aws_sqs_queue.q", ["create", "delete"], {"tags": {}}), "missing"),  # create_before_destroy
        (rc("aws_sqs_queue.q", ["delete", "create"], {"tags": LA}), "tagged"),  # replace
        (rc("aws_sqs_queue.q", ["read"], {"tags": {}}), "skipped_action"),  # data source
        (rc("aws_sqs_queue.q", ["no-op"], {"tags": {}}), "skipped_action"),
        (rc("aws_sqs_queue.q", ["delete"], None), "skipped_action"),  # after is null on delete
        # Taggable = `tags` key present in change.after, whatever its value.
        (rc("aws_sqs_queue.q", ["create"], {"name": "q"}), "not_taggable"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": None}), "missing"),
        (rc("aws_sqs_queue.q", ["create"], {"tags_all": LA}), "not_taggable"),  # docstring: keyed on `tags`
        # Effective tags: tags_all when the key is present (even null), else tags.
        (rc("aws_sqs_queue.q", ["create"], {"tags": {}, "tags_all": LA}), "tagged"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": LA, "tags_all": None}), "missing"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": LA, "tags_all": {"managed_by": "tf"}}), "missing"),
        # Blank / wrong values and wrong key.
        (rc("aws_sqs_queue.q", ["create"], {"tags": {"landlord_account_id": ""}}), "missing"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": {"landlord_account_id": "  "}}), "missing"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": {"landlord_account_id": None}}), "missing"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": {"landlord_account_id": 1}}), "missing"),
        (rc("aws_sqs_queue.q", ["create"], {"tags": {"Landlord_Account_Id": "la-001"}}), "missing"),
    ],
)
def test_classify_resource_is_generic(entry, expected):
    assert ctc.classify_resource(entry) == expected


def test_plan_without_resource_changes_passes(tmp_path, capsys):
    empty = tmp_path / "plan.json"
    empty.write_text(json.dumps({"format_version": "1.2"}))
    assert ctc.find_untagged({}) == []
    assert ctc.check_plan(str(empty)) == 0
    assert "OK:" in capsys.readouterr().out


def test_edited_copy_of_fixture_changes_the_result():
    """Edit a COPY of the fixture (the original is protected) and re-run: the result follows."""
    plan = load_fixture()
    by_address = {e["address"]: e for e in plan["resource_changes"]}

    # Fix one flagged resource, break one passing resource, add a resource the fixture never had.
    by_address["aws_s3_bucket.listing_media"]["change"]["after"]["tags"]["landlord_account_id"] = "la-001"
    by_address["aws_s3_bucket.audit_logs"]["change"]["after"]["tags_all"] = None
    plan["resource_changes"].append(
        rc('module.billing["la-002"].aws_kinesis_stream.events', ["create"], {"tags": {"tenant_id": "ten-002"}})
    )

    assert ctc.find_untagged(plan) == sorted(
        [
            "aws_lambda_function.mls_feed_sync",
            "aws_s3_bucket.audit_logs",
            "aws_s3_bucket.scratch",
            'module.billing["la-002"].aws_kinesis_stream.events',
        ]
    )
    assert ctc.find_untagged(load_fixture()) == EXPECTED_MISSING  # original untouched


# --- Malformed input: exit 2, never a traceback, never mistaken for a pass or a tag finding ---


@pytest.mark.parametrize(
    "plan, message",
    [
        ([], "plan is not a JSON object"),
        ({"resource_changes": {"a": 1}}, "`resource_changes` is not a list"),
        ({"resource_changes": ["oops"]}, "resource_changes[0]: entry has no `change` object"),
        ({"resource_changes": [{"address": "a.b"}]}, "resource_changes[0] (a.b): entry has no `change`"),
        ({"resource_changes": [{"address": "a.b", "change": {"actions": "create"}}]}, "not a list of strings"),
        ({"resource_changes": [rc("a.b", ["create"], None)]}, "`change.after` is not an object"),
        ({"resource_changes": [rc("a.b", ["create"], {"tags": ["landlord_account_id"]})]}, "`change.after.tags` is not"),
        ({"resource_changes": [rc("a.b", ["create"], {"tags": {}, "tags_all": "x"})]}, "`change.after.tags_all` is not"),
        ({"resource_changes": [{"change": {"actions": ["create"], "after": {"tags": {}}}}]}, "missing `address`"),
    ],
)
def test_malformed_plan_raises_plan_error(plan, message):
    with pytest.raises(ctc.PlanError) as excinfo:
        ctc.find_untagged(plan)
    assert message in str(excinfo.value)


def test_skipped_entries_are_not_validated_beyond_their_actions():
    # A pure delete has after: null and needs no address; it must not be treated as malformed.
    assert ctc.find_untagged({"resource_changes": [{"change": {"actions": ["delete"], "after": None}}]}) == []


@pytest.mark.parametrize(
    "content",
    [None, "{not json", '{"resource_changes": {"a": 1}}', b"\xff\xfe"],
    ids=["file-missing", "invalid-json", "resource_changes-not-list", "not-utf8"],
)
def test_check_plan_returns_2_for_bad_input(tmp_path, capsys, content):
    path = tmp_path / "plan.json"
    if isinstance(content, bytes):
        path.write_bytes(content)
    elif content is not None:
        path.write_text(content)

    assert ctc.check_plan(str(path)) == ctc.EXIT_BAD_INPUT == 2
    captured = capsys.readouterr()
    assert captured.out == ""  # no key, no OK/FAIL line that could be misread
    assert captured.err.startswith(f"ERROR: cannot check {path}:")


def test_cli_without_argument_prints_usage_and_exits_2():
    script = Path(__file__).resolve().parent.parent / "scripts" / "cost_tag_check.py"
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    assert result.returncode == 2
    assert "usage:" in result.stderr


# --- Values unknown until apply (change.after_unknown) ------------------------------------------
# Terraform omits an unknown value from `after` and marks it true in `after_unknown`. Unknown
# means missing (fail closed, ASK.md Q4); a resource whose whole `tags` map is unknown is still
# taggable (see DESIGN_NOTES.md), otherwise it would pass silently.


def rcu(after, after_unknown, actions=("create",)):
    entry = rc("aws_s3_bucket.computed", list(actions), after)
    entry["change"]["after_unknown"] = after_unknown
    return entry


@pytest.mark.parametrize(
    "entry, expected",
    [
        # The landlord_account_id value itself is unknown.
        (rcu({"tags": {}}, {"tags": {"landlord_account_id": True}}), "missing"),
        (rcu({"tags": {}, "tags_all": {}}, {"tags_all": {"landlord_account_id": True}}), "missing"),
        # Whole tags_all unknown: fall back to the known tags.
        (rcu({"tags": LA}, {"tags_all": True}), "tagged"),
        (rcu({"tags": {}}, {"tags_all": True}), "missing"),
        # Whole tags map unknown: taggable, nothing known, so missing (was "not_taggable").
        (rcu({}, {"tags": True}), "missing"),
        (rcu({}, {"tags": True, "tags_all": True}), "missing"),
        (rcu({}, {"tags": {"landlord_account_id": True}}), "missing"),
        # tags unknown but tags_all known: tags_all decides.
        (rcu({"tags_all": LA}, {"tags": True}), "tagged"),
        # Nothing about tags anywhere: still not taggable. false/absent/null mean "not unknown".
        (rcu({"rule": []}, {}), "not_taggable"),
        (rcu({"rule": []}, {"tags": False}), "not_taggable"),
        (rcu({"rule": []}, None), "not_taggable"),
        # Unknowns don't change which actions are checked.
        (rcu({}, {"tags": True}, actions=("no-op",)), "skipped_action"),
    ],
)
def test_unknown_until_apply(entry, expected):
    assert ctc.classify_resource(entry) == expected


@pytest.mark.parametrize("bad", [True, [], "x", 0])
def test_malformed_after_unknown_raises_plan_error(bad):
    with pytest.raises(ctc.PlanError, match="`change.after_unknown` is not an object"):
        ctc.find_untagged({"resource_changes": [rcu({"tags": LA}, bad)]})
