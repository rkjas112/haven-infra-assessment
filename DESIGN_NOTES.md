# Design Notes

## Read first: task numbering differs between the assignment and this repo

The assignment document numbers the tasks **B0, ASK.md, B1, B2**. This repository numbers them
**B0, B2, B3**, and has **no B1 anywhere**: not in `README.md`, `ASK.md`, the stubs,
`seed_data.py`, this file, or the CI job names (`b0`, `b2`). So the same label means
different tasks depending on which document you read:

| Task | Assignment | This repo (README, stubs, ASK.md, this file) | CI job |
|---|---|---|---|
| Get photo-api running on kind | B0 | B0 | `b0` |
| Questions for the product owner | ASK.md, "before any **B1** code" | ASK.md, "before any **B2** code" | — |
| Access check + cost-tag check | **B1** (parts 1 and 2) | **B2** (parts 1 and 2) | `b2` (pytest) |
| MCP wrapper | **B2** | **B3** | `b2` (pytest) |

The trap: the assignment's *"answer the B2 questions in DESIGN_NOTES.md"* means the MCP
questions, which this file (following the repo) heads **B3**. The section this file heads
**B2** is the idempotency key, which the assignment calls B1 part 2. Both are answered below.
I kept the repo's headings, so graders find them where the template put them, and added the
assignment's name to each. Commit messages use the assignment's numbering ("B1 part 1",
"B2: MCP server …"). History isn't rewritten.

**Labels outside the repo's own headings and starter text use the assignment's numbering**:
in the decisions table and the review-gaps list below, and in `.ai-conversations/`, "B1 p1" is
the access check, "B1 p2" the cost-tag check and "B2" the MCP wrapper.

## Answers at a glance

| Question | Short answer | Details |
|---|---|---|
| **Idempotency key** (repo B2, assignment B1 part 2) | `sha256` of the canonical JSON (sorted keys, compact, UTF-8) of the plan's `resource_changes`, printed as the first output line. Findings within it are keyed by resource `address`, unique and sorted. The check is stateless, so a rerun on the same plan gives identical output and exit code. | [below](#b2--idempotency-key-assignment-task-b1-part-2) |
| **MCP transport** (repo B3, assignment B2) | **stdio**: a local, single-user file reader with no network listener, so there's no auth, TLS or DNS-rebinding surface. | [Transport](#transport-stdio-and-why) |
| **What the tool can access, and how it's limited** | Read-only access to regular files of at most 20 MiB under one root (`HAVEN_PLAN_ROOT`, default this repo). Symlink-resolved containment is checked before existence. No writes, no subprocesses, no AWS, no network. | [Access](#what-the-tool-can-access-and-how-i-limited-it) |
| **Input it doesn't control, and how it's handled** | The `plan_path` argument (schema-typed, confined to the root) and the plan contents (bounded read, strict UTF-8, `json` only, recursion caught, the same `PlanError` validation as the CLI). Addresses are returned as typed data, never as prose. | [Input](#input-i-dont-control-and-how-i-handle-it) |
| **Decisions with a non-obvious alternative** | `after_unknown` handling, plus the table of decisions at the end | [Decisions](#any-other-decision-with-a-non-obvious-alternative) |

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

### Other decisions, in brief

| Area (assignment numbering) | Decision | Alternative I rejected, and why |
|---|---|---|
| B0 probes | Readiness on `/ready`, liveness on `/healthz` | Both on `/healthz`: the pod would receive traffic before its config loaded, and `/` would return 503 to real requests. |
| B0 RBAC | A namespaced Role allowing only `get` on `configmaps` with `resourceNames: [haven-config]` | A ClusterRole, or `get/list/watch` on every ConfigMap: more access than the app's single API call needs. |
| B0 Service | Name the container port `http` and target it by name | Just change 8081 to 8080: fixes it today, but the two numbers can drift apart again. |
| B0 readiness delay | No `initialDelaySeconds` on readiness; one `connection refused` event at second 0 is expected (see B0.md) | Add a delay: slows every rollout just to hide one harmless event. |
| B1 p1 boundary | Access is gated on the **landlord account** (report → tenant → property → account), so a PM sees every property under their account | Gating per property, or on `tenant_id` (what the code used "because it was on hand", per the README). |
| B1 p1 fail closed | Deny when a tenant or property is missing **or ambiguous** (duplicate ids), when the actor isn't a `PropertyManager` or the report isn't a `ScreeningReport`, or when either account id is blank after `strip()` | First match wins, or duck typing: a `Property` carries `landlord_account_id` and would pass as an actor, and `"" == ""` would grant access. |
| B1 p1 tests | Fail-closed cases are built from the conftest seed fixtures (`dataclasses.replace`, filtered lists) | Invented records: the test docstring says "don't re-invent the seed data". |
| B1 p2 structure | Pure `classify_resource(entry)` / `find_untagged(plan)`, with `check_plan(path)` as a thin wrapper that loads, prints and returns | All logic inside `check_plan(path)`: it couldn't be tested with in-memory plans, couldn't be reused by MCP, and it prints, which would corrupt stdio. |
| B1 p2 exit codes | 0 pass, 1 tag missing, 2 unreadable or malformed plan (one `ERROR` line on stderr, nothing on stdout) | Exit 1 for everything, as before: CI couldn't tell bad input from a real finding, and tracebacks leaked instead. |
| B1 p2 output | Unique, sorted addresses | Plan order: less stable, and duplicates would repeat. |
| B1 p2 generic proof | A test that edits a deep copy of the fixture, plus a CLI demo on a scratch copy; the edited copy isn't committed | Committing a second plan file that could be confused with the protected `fixtures/plan.json`. |
| B2 dependency | `mcp>=2.3,<3` | Unpinned: 2.0 already removed the v1 API (`FastMCP`), so the next major could break CI. |
| B2 server shape | A `create_server(root)` factory, so tests inject a root and `__main__` reads the env | A module-level server bound to the env at import, so tests would need to mutate environment variables. |
| B2 tests | **Two** tests: the requested tool test, plus one proving traversal, absolute paths and escaping symlinks are refused | Exactly one: the path confinement is a security claim, and only a test makes it more than a claim. |
| `check_plan` docstring | Extended "non-zero otherwise" with "(1 = tag missing, 2 = unreadable/malformed plan)" | Leave it silent: the original promise still holds, and the codes are now discoverable where the function is defined. |

### Gaps I raised during review, and what they found

I made every design decision in this repo. The AI implemented and proposed options, and nothing
changed without my approval. I also reviewed each step and pushed back. These are the gaps I
raised and what each one turned up. The labels below summarise my prompts; my exact wording, with line
references into the transcript, is quoted in `.ai-conversations/README.md`.

1. **Cover every unknown case**: the headline correction. Twice the AI told me the
   "unknown until apply = missing" assumption (ASK.md Q4) already held, because "Terraform leaves
   unknown values out of `change.after`, so they read as missing anyway". When I asked for the
   test to cover every unknown case, probing showed that was **wrong**. When the *whole* `tags`
   map is unknown, the resource was classed `not_taggable` and **passed silently**: a resource
   reaching the bill with no billing unit. It was fixed in `5facdeb` and documented above.
2. **No contradictions with the instructions, my design and our assumptions** (B1 part 1). This
   found two defects in committed code. First, the access check treated `"   "` as a real
   account id, so two records with whitespace ids could see each other's screening reports,
   contradicting ASK.md Q4's definition of blank. Second, the fail-closed tests invented
   records, contrary to the test docstring.
3. **Numbering: B0/B2/B3 in the repo vs B0/B1/B2 in the assignment.** See the first section.
   The repo has no B1 at all, so "B2" means two different tasks depending on the document.
4. **Optimal changes, not found wanting** (B1 part 2). Pressure-testing the plan before coding
   added: per-entry verdicts for the whole fixture, not just the flagged addresses; a missing
   `resource_changes` key treated as a valid empty plan; and validation for every field the
   check reads.
5. **Nothing changed that shouldn't have, and no change to fundamental behaviour.** This audit
   confirmed that only deliverable files changed, that signatures match the stubs, and that the
   docstring rules give identical results to a literal implementation whenever
   `after_unknown` is absent (53 tests). It also surfaced the one starter docstring line I had
   extended (exit codes, above).
6. **Match the design with the original instructions and README** (B2). This cross-check led
   to running the suite on **Python 3.11.18**, CI's version, in Docker, not just on 3.14 locally.
