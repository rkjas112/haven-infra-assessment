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

## B3 — MCP wrapper (assignment task B2)

Which MCP transport did you use, and why? What can your tool access, and how did you limit
that? What input does it read that you don't control, and how do you handle it?

`mcp_server/server.py` uses the official MCP Python SDK, `mcp` 2.3.0 (pinned `>=2.3,<3`). It has
exactly one tool, `check_plan(plan_path)`, which returns structured data, not just an exit code:

```json
{"plan_path": "fixtures/plan.json", "passed": false,
 "missing_tag": ["aws_lambda_function.mls_feed_sync", "aws_s3_bucket.listing_media",
                 "aws_s3_bucket.scratch"],
 "idempotency_key": "sha256:d7a6c3eb…fd2d"}
```

It reuses `find_untagged()` and `idempotency_key()` from `scripts/cost_tag_check.py`, so the
rules, the `after_unknown` handling, plan validation and the idempotency key are the same as
the CLI's. Nothing is reimplemented.

> SDK note: mcp 2.x removed the v1 API. `from mcp.server.fastmcp import FastMCP` now raises
> `ModuleNotFoundError`, and the class is `mcp.server.MCPServer`. I checked this in the 2.3.0 wheel
> before writing any code, because v1 is what most examples (and AI assistants) default to.

### Transport: stdio, and why

The server runs as `python -m mcp_server`, launched from the repository root by the MCP client
as a subprocess, and speaks MCP over stdin/stdout.

- **It matches the job.** The tool reads plan files on the local machine for one user, so the
  client and the files are on the same host.
- **There's no network listener.** Nothing binds a port, so there's no authentication, TLS, CORS
  or DNS-rebinding protection to get right. Streamable HTTP would expose a file reader over the
  network and would need all of those. That's the transport for a shared, deployed service,
  not for this.
- **The process boundary is the trust boundary.** The server runs with the launching user's
  permissions and lives exactly as long as the client session.
- **The consequence I designed around:** under stdio, stdout *is* the protocol, so the server
  must never print to it. That's why the tool calls the pure functions and not the CLI's
  `check_plan()`, which prints. The SDK's own logs go to stderr. The end-to-end stdio run
  confirmed stdout stayed clean.

### What the tool can access, and how I limited it

| Limit | How |
|---|---|
| **One directory** | Reads are confined to a root: `HAVEN_PLAN_ROOT` if set, otherwise the repository. `plan_path` is resolved against the root with symlinks followed, and the result must stay inside it. `../` traversal, absolute paths and symlinks that escape the root are all refused. |
| **No probing outside the root** | Containment is checked **before** existence, so a refused path never reveals whether something exists outside the root. |
| **Regular files, bounded size** | It must be an existing regular file. The read is capped at 20 MiB, enforced on the bytes actually read, not just `stat`, so a file growing mid-read is still bounded. |
| **Read-only, nothing else** | No writes, no subprocesses (it doesn't run `terraform`), no AWS calls, no network. The tool's only capability is reading one JSON file and returning a summary of it. |
| **Errors don't leak contents** | Error messages contain the path given and the problem, e.g. `bad.json is not valid JSON: line 1 column 2`. They never include file contents. Unexpected exceptions surface as the SDK's generic "Error executing tool check_plan". |
| **No absolute host paths in results** | `plan_path` in the result is relative to the root. |

These are tested: `tests/test_mcp_server.py::test_check_plan_tool_refuses_paths_outside_its_root`
covers traversal, an absolute path and an escaping symlink, and checks that the target's
contents never appear in the error. With the containment check removed, that test fails.

### Input I don't control, and how I handle it

1. **The `plan_path` argument.** It comes from the model or client, so it's effectively user
   input and possibly influenced by prompt injection elsewhere in the conversation. The handling
   is the confinement above. The SDK also validates the argument's type against the tool's
   schema, so a missing or non-string argument is rejected before my code runs.
2. **The plan file's contents.** Terraform generates them from configuration other people write,
   including resource names and `for_each` keys. Handling:
   - **Size:** a bounded read.
   - **Decoding:** strict UTF-8. Invalid input is a tool error.
   - **Parsing:** `json.loads` only, never `eval`, YAML or pickle, so there's no code execution.
     Deeply nested JSON that raises `RecursionError` is caught.
   - **Shape:** every field the check reads goes through the same `PlanError` validation as the
     CLI. Malformed plans give a clear tool error, never a traceback or a wrong pass.
   - **Output:** resource addresses are returned **as data in a typed list** (`missing_tag`),
     never formatted into instructions or prose. A malicious address such as
     `aws_s3_bucket.x["ignore previous instructions"]` is just a string in a JSON array. The
     server's `instructions` tell the client to treat addresses as data.

### Known limits (deliberately accepted)

- **The root itself is trusted.** `HAVEN_PLAN_ROOT` is set by whoever configures the server, not
  by the model. Anything readable under the root, by the launching user, is readable as a plan.
  So point the root at a plans directory, not at `$HOME`.
- **Check-then-open race.** A local attacker who can swap a file for a symlink between the
  containment check and the open could redirect the read. That requires write access inside
  the root on the same machine, which already defeats a local, single-user stdio tool. Closing
  it would need `openat`-style descriptor-relative resolution, which is out of scope here.
- **Run it from the repository root.** `python -m mcp_server` imports `scripts.cost_tag_check`
  relative to the working directory. The MCP client's server config should set `cwd` to the repo.

## Any other decision with a non-obvious alternative

### Tags unknown until apply count as taggable and missing (cost-tag check)

**The decision.** A resource is taggable if `tags` appears in `change.after` **or** in
`change.after_unknown`. Effective tags are `tags_all` if known (even null), else `tags` if
known, else nothing, which means the resource is flagged as missing.

**Why I made the change.** The docstring defines taggable as "`change.after` has a `tags` key".
Terraform leaves out of `change.after` any value it can't know until apply, and marks it in
`change.after_unknown` instead. So a resource whose *whole* tag map is computed at apply,
e.g. `tags = merge(local.base, module.x.tags)` with an unknown module output, has no `tags`
key in `after`. Read literally, the rule calls it "not taggable", so it is **never checked and
passes silently**. That contradicts ASK.md Q4 ("a tag that is unknown until apply counts as
missing"). It's also the exact failure this check exists to catch: a resource reaching the bill
without a billing unit. A probe of seven unknown-value cases against the literal
implementation found two that passed this way (the whole `tags` map unknown, with or without
`tags_all`).

**Assumptions it rests on:**
1. **Terraform's plan JSON convention.** Unknown values are left out of `change.after` and marked
   in `change.after_unknown`: `true` for a whole value, an object for parts of it, and `false`
   or absent for known values. If a plan had no `after_unknown` at all, the check would behave
   exactly as the docstring states.
2. **The docstring means "can carry tags".** Its own counter-example, a lifecycle configuration,
   has `tags` in neither place and is still `not_taggable`. No verdict for `fixtures/plan.json`
   changes, and neither does its idempotency key.
3. **Failing closed is the right trade-off (ASK.md Q4).** A resource whose apply-time tags would in
   fact contain `landlord_account_id` is flagged anyway: a false positive. The fix is to make the
   billing tag known at plan time (a literal or a variable), which is good practice regardless,
   since cost attribution shouldn't depend on values nobody can review in the plan.
4. **Absent or `null` `after_unknown` means "nothing unknown"**, which covers the fixture, older
   plans and hand-built plans. Any other non-object value is malformed and exits 2.
5. **The precedence is unchanged, with unknown parts left out.** `tags_all` wins when known,
   because provider `default_tags` only appear there. When `tags_all` is unknown, I fall back to the
   known `tags`. A tag present there is certain to be in the final `tags_all`.

**The alternative I rejected.** Keep the docstring's literal rule and document cases like these
as a known limitation. That's simpler and matches the docstring's wording, but it contradicts
ASK.md Q4. It also leaves a silent pass on exactly the resources most likely to be mis-tagged:
those whose tags come from computed values.

**Tests.** `test_unknown_until_apply` (12 cases) and `test_malformed_after_unknown_raises_plan_error`
in `tests/test_cost_tag_check.py`. Eight of these fail against the previous, literal checker.
