# AI conversation log

`claude-code-session.txt` is the unedited export (`/export`) of my Claude Code session for this
assessment (Claude Code, Opus 5.5), from the first prompt through the docs task: every prompt I
wrote and every response, in order. The push, the CI run and the final small doc edits came after
it; they are in the recording and the commit history. This file is an index into it. Nothing here
replaces the transcript.

**Reading the export**
- `❯` lines are my prompts; `⏺` lines are the AI's responses.
- File edits appear as diffs. Shell commands and their output are **collapsed** by the exporter
  ("Ran 1 shell command (ctrl+o to expand)"), and some intermediate AI messages appear condensed
  with a `· summary` marker. The raw evidence (test runs, cluster output) is in the committed
  files (`TERMINAL_LOG.md`, `B0.md`, `DESIGN_NOTES.md`, the tests) and the commit messages.
- Line numbers below refer to `claude-code-session.txt`. Searching for the quoted text works too.
- Task labels here use the **assignment's** numbering (B1 = access and cost-tag checks, B2 = MCP
  wrapper). The repo's files number the same tasks B2 and B3; see `DESIGN_NOTES.md` → *Read first*.

**How I worked with the AI** (my opening prompt, line 6): one task at a time; for each task it
explains the problem and plan and **stops for my approval** before changing any file; one change at
a time, each proven by a command whose output I see; small commits that I approve, never squashed;
ask me whenever the assignment and the repo disagree; check library versions before coding.
The design decisions are mine (see `DESIGN_NOTES.md` → *Other decisions, in brief*); the AI
proposed options and implemented what I chose.

---

## The place I caught the AI being wrong: tags unknown until apply

**What the AI claimed (twice).** My ASK.md Q4 assumption is "a tag that is unknown until apply
counts as missing". The AI told me twice that the code already satisfied it:

- **Line 1297**, in the B1 part 1 consistency audit: *"ASK Q4's rule that a tag unknown until
  apply counts as missing fits the docstring's tags_all-then-tags rule. Terraform leaves unknown
  values out of change.after, so they read as missing anyway."*
- **Line 2239**, in the B1 part 2 audit: *"The code already behaves that way, because Terraform
  leaves unknown values out of change.after…"* It offered only a confirming test.

**How I pushed back.** At **line 2262** I asked the AI to *"add the after_unknown test so it covers all bases for
unknown which are being discovered"*, rather than the two cases offered.

**What that exposed.** At **line 2271** the AI reports that probing every way Terraform marks tags
as unknown found that its claim was **wrong**. When a resource's *whole* `tags` map is unknown at
plan time (e.g. `tags = merge(local.base, module.x.tags)`), Terraform leaves `tags` out of
`change.after`. The checker then classed the resource `not_taggable`, so it **passed silently**: a
resource reaching the bill with no billing unit. That's the exact failure the check exists to stop.

**How I corrected it.** At **line 2323** I chose the fail-closed fix (Option A) over keeping the
docstring's literal rule, and required
*"point out clearly and any assumption which will apply here and why this chnage was made"*. Result:
- `5facdeb`: tags in `change.after_unknown` count as taggable, and unknown means missing. Covered
  by 12 unknown-value cases plus malformed-input tests, **8 of which fail against the previous
  checker**.
- `f7bb7be`: the decision, its five assumptions and the rejected alternative, in
  `DESIGN_NOTES.md` → *Tags unknown until apply count as taggable and missing*.

---

## Other gaps I raised, and what they found

| Where | My prompt | What it found | Fixed in |
|---|---|---|---|
| Line 1216 | *"ensure there is no inherent contradictions with instructions provided and the design i have proposed and the assumptions we have made"* | **Two defects in committed code.** The access check treated `"   "` as a real account id, so two whitespace-id records could see each other's screening reports (line 1275). And the fail-closed tests invented records, contrary to the test docstring's "don't re-invent the seed data" (line 1260). | `460d5be`, `c1be6f4` |
| Line 1692 | *"ensure that these are the optimal chamges we agreed and not found wanting"* | Pressure-testing the plan before coding added: a verdict test for every fixture entry, a missing `resource_changes` key treated as a valid empty plan, and validation for every field read (line 1695). | `df75c00`, `895dc3f` |
| Line 2614 | *"ensure that nothing as in no file is chnaged which was not supposd to or we have not chnaged the fundamental behaviour of thr product"* | Audit: only deliverable files changed, signatures match the stubs, and results match a literal implementation of the docstring whenever `after_unknown` is absent. It surfaced the one starter docstring line that was extended (line 2674). | (audit, no fix needed) |
| Line 2900 | *"once match with design and original documnet instrutions and read.md"* | The B2 cross-check led to running the suite on **Python 3.11.18** (CI's version) in Docker, not just on 3.14 locally (line 3291). | `0f2ec37` |
| Line 3607 | *"another gap i feel is numbering … B0 and B2 then B3 but in instruction doc it is B0 B1 and B2"* | Confirmed across the original repo: it has **no B1 anywhere**, so "B2" means the MCP wrapper in the assignment but the idempotency key in the repo. Documented as a read-first mapping in `DESIGN_NOTES.md`. | `d1fca68` |
| Line 3607 | *"answer all the questions promptly … run the entire project based on instructions"* | Added *Answers at a glance* to `DESIGN_NOTES.md`, then ran the whole project from a fresh clone: setup and tests, B0 on a brand-new kind cluster, the CLI, and MCP over real stdio (line 3790). | `d1fca68` |

---

## Errors caught by the rules I set

My opening prompt (line 6) set two rules that caught AI errors before they reached a commit:
**rule 2**, prove every change with a command whose output I see, and **rule 6**, check a library's
installed version before writing code against it.

| Line | What went wrong | Rule that caught it |
|---|---|---|
| 1174, 1192 | A mutation-test run printed nothing, which looked like a pass, but it had crashed during collection. | Rule 2: "no output" isn't proof, so it was rerun and the raw output read. |
| 1462 | A mutation helper wrote a literal `\n` into Python source, so the "mutant" was a syntax error, not a test. | Rule 2: a `py_compile` step was added so a broken mutant can't pass silently. |
| 2128, 2194 | DESIGN_NOTES overclaimed that "anyone can recompute [the key] with jq". | Rule 2: verified; it holds only for this fixture, so the claim was narrowed. |
| 2749, 2791 | The default `from mcp.server.fastmcp import FastMCP` (v1 API) **raises `ModuleNotFoundError` in mcp 2.x**. | Rule 6: the installed 2.3.0 wheel was read before any code, and `mcp>=2.3,<3` pinned. |
| 3230 | An error message was quoted from memory in DESIGN_NOTES. | Rule 2: checked against the running server and corrected to the real wording. |
| 3272 | The first Python 3.11 Docker run passed nothing in at all (an empty bind mount on `/Users/Shared`). | Rule 2: the missing `requirements.txt` was noticed, and files were streamed in with `tar`. |
| 3758 | A planned B0.md note rested on a wrong premise (that the pod ran a stale image). | Rule 2: the cluster showed the same image digest, so the change was dropped. |

---

## Task → commits

| Task (assignment numbering) | Commits |
|---|---|
| B0 | `d2713c2` (Before log), `770d9cc`, `da97a2d`, `65472ac`, `f20306f` (After log), `9b83e7c` |
| ASK.md | `2f51ce3` (before any B1 code) |
| B1 part 1: access check | `f122c5d`, `83ecb3f`, `460d5be`, `c1be6f4` |
| B1 part 2: cost-tag check | `df75c00`, `1c1fab6`, `08e7ab9`, `895dc3f`, `52ddbae`, `5facdeb`, `f7bb7be` |
| B2: MCP wrapper | `08f1858`, `d884218`, `0f2ec37` |
| Docs | `d1fca68`, plus this log |
