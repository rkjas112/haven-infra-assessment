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
