# Design Notes

## B2 — idempotency key (assignment task B1, part 2)

State exactly what key your `cost_tag_check.py` uses to decide a plan has already been
checked/reported on. Use the word "idempotency" in your explanation.

**The idempotency key is the SHA-256 of the canonical JSON of the plan's `resource_changes`
array**, printed as the first line of every run:

```
idempotency_key: sha256:<hex of sha256(json.dumps(plan["resource_changes"], sort_keys=True,
                                                   separators=(",", ":"), ensure_ascii=False)
                                        .encode("utf-8"))>
```

For `fixtures/plan.json` that's
`sha256:d7a6c3eb1374b5a15a8b815a8bc585b5df4bf0644cb0729cf2429ead8d01fd2d`. For this fixture,
`jq -cS '.resource_changes' fixtures/plan.json | tr -d '\n' | shasum -a 256` gives the same
hex. jq and Python can format some numbers and Unicode differently, though, so the script's
output is the reference. A plan with no
`resource_changes` key hashes an empty list. Within one key, each finding is keyed by its
resource **`address`**: findings are a set of addresses, printed once each in sorted order.

**Why it's idempotent.** The check keeps no state (ASK.md Q5: stdout plus an exit code). Its result
is a pure function of `resource_changes`, so the same key always gives the same findings,
the same output bytes and the same exit code. Rerunning can't duplicate a line or flip
pass/fail, because there's nothing stored to append to or disagree with. If results later go
somewhere stateful, such as a PR comment or a ticket, the reporter dedupes on this key:
already posted for this key means skip, and a new key means post. The check itself doesn't change.

**Why this key and not another:**

| Alternative | Why not |
|---|---|
| Hash of the raw file bytes | Reformatting the file (indentation, key order) changes the key while the result stays the same. |
| Hash of the whole plan | Includes fields the check never reads, e.g. `timestamp` in newer Terraform versions, `format_version`, `planned_values`. The key would change without the result changing. |
| Hash of only the fields the check reads (address, actions, tags, tags_all) | Harder to state exactly, and it silently depends on the check's rules. Change the rules and the key's meaning drifts. `resource_changes` is a fixed part of Terraform's JSON format that doesn't depend on this check's logic. |
| Sort the entries before hashing | Terraform writes `resource_changes` in a fixed order for a given plan, so the extra normalisation buys nothing for an "unchanged plan" and makes the definition harder to state. |
| No key at all ("it's stateless") | True for the check itself, but a downstream reporter needs something to dedupe on. Printing the key costs one line. |

**Duplicates inside a plan.** Terraform addresses are unique, but if an address appears twice
it's reported once, and it's flagged if any copy fails (fail closed), regardless of order.

**Tests that pin this down** (`tests/test_cost_tag_check.py`):
- Two runs on the same file give identical stdout and exit code, with each address appearing once.
- A duplicated address is reported once, and it fails in either order.
- The key survives reformatting and an added `timestamp`, and it changes when any resource change does.

## B3 — MCP wrapper

Which MCP transport did you use, and why? What can your tool access, and how did you limit
that? What input does it read that you don't control, and how do you handle it?

<!-- Your answer here -->

## Any other decision with a non-obvious alternative

<!-- Your answer here -->
