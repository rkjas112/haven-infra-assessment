# ASK.md

Fill this in before you write any B2 code.

List up to five questions you would ask the product owner about B2 (the access check and the
cost-tagging check). Next to each one, write the assumption you'll build on until you get an
answer.

> Numbering: "B2" here = assignment task B1 (access check + cost-tag check).

| # | Question | Assumption I'll make |
|---|---|---|
| 1 | Besides a Property Manager, should anyone else get through this check, such as the landlord account owner, the tenant the report is about, or Haven support staff? | Only Property Managers are in scope. Any other actor type is denied (fail closed). Other roles would get their own explicit rules later. |
| 2 | When a tenant moves to a property under a different landlord account, who can see their existing screening reports: the old account, the new one, or both? | Access follows the tenant's current property. A report belongs to whichever account currently owns the tenant's property. Missing or inconsistent data (tenant or property not found) means deny. |
| 3 | Shared platform resources serve every landlord rather than one (for example `aws_lambda_function.mls_feed_sync`). Should they fail the check, or is there an agreed value such as `landlord_account_id=platform`? | Every taggable resource being created or updated must have a non-blank tag, so shared resources fail until someone tags them on purpose. The check doesn't treat any special value as an exemption. |
| 4 | Is "present and non-blank" enough, or must the value be a real landlord account ID? And what about tags that only resolve at apply time? | Present and non-blank is enough, with whitespace-only counting as blank. Values aren't checked against a list of accounts. A tag that is unknown until apply counts as missing (fail closed). |
| 5 | Should results be stored or posted anywhere (CI status, PR comment, ticket), or are stdout plus an exit code enough? | Stdout plus an exit code. The check stores no state, and its result depends only on the plan's contents, so it's idempotent by construction. The exact idempotency key is in `DESIGN_NOTES.md`. |
