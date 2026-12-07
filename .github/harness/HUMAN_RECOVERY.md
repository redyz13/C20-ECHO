# Human recovery

The implementation and independent replay limits are automatic-agent budgets, not
limits on human development. Exhausting either budget never authorizes weakening
scope, CI, signed evidence, frozen oracles, audit or merge protections.

## Operators and coordination

Use a repository collaborator with write or admin permission (including authorized
Team Members and Project Managers). Coordinate ownership with the assigned TM and
PMs. The controller checks permissions, not the team's workload assignment.
Post a new, unedited comment on the linked Issue, not the pull request. Use the
latest exact approved plan digest and current open Draft PR head. Wait for any
base refresh, Cloud Agent session or isolated replay to finish before intervening.
The existing PM approval process remains unchanged. Never share credentials or
ledger keys in a comment.

## Unapproved planning amendment

A configured PM with repository write access may correct an unapproved, ready
plan before any assignment or linked PR exists. This also permits a policy-only
snapshot refresh when the Issue and source baseline are unchanged. Post a new,
unedited Issue comment with the exact latest ready plan digest and a complete
replacement application scope, implementation description and summary:

````text
/echo amend-plan <unapproved-plan-sha256>
```json
{"summary":"Corrected plan","scope":["frontend/src/example.ts"],"implementation":["Implement the exact approved operation"],"reason":"Correct a missing or overlapping application path"}
```
````

The controller keeps the original Issue, references, dependencies, acceptance,
independent scope, test cases, incremental observations, verification and risks;
validates the new exact paths and all preserved obligations; and records a signed
replacement plan. The former digest is superseded even if its snapshot is still
current. A separate `/echo approve <new-digest>` is mandatory. This mechanism
never grants implementation ownership or bypasses scope admission. Coordinate
any exception to an Issue's architectural ownership restrictions explicitly;
changing an implementation plan is not permission to change product requirements.
Do not use it to recover an active or previously approved implementation.

## Inherited independent regression scope

A configured PM may request a narrowly scoped addition of existing independent
executable tests to a linked Draft plan using:

````text
/echo refresh-plan <latest-approved-plan-sha256> <pr-head-sha>
```json
{"inherited_test_paths":["backend/src/test/java/org/c20/echo/independent/ExistingTest.java"]}
```
````

Only unchanged regular files present in both the PR head and base are eligible.
No application scope, existing observations, or acceptance obligations change.
A separate exact plan approval is mandatory. The added paths remain Tester-only;
normal authenticated CI attribution, triage, isolated replay, and independent
audit are required for repairs. No direct independent-test edits are authorized.

## Implementation

Post `/echo resume-implementation <approved-plan-sha256> <pr-head-sha>`.
Wait for the signed "Human implementation ownership recorded" message. Then
fetch the existing Draft PR branch and commit the correction to that branch,
limited to the approved implementation paths. Do not edit independent tests or
protected policy files on that branch. Push the exact candidate and let normal
CI, independent verification and review run. Automatic implementation repair is
paused for that PR's human-owned lineage. Subsequent human commits do not consume
agent slots. A history rewrite or revoked operator permission requires a fresh
valid takeover. Do not manually mark the PR ready or bypass the harness.

## Independent tests

Use the existing test-only isolated replay. Never directly commit a repair to
independent tests on the application PR. For a failed authenticated prior repair,
post a fresh comment of this form:

````text
/echo recover-tests <approved-plan-sha256> <pr-head-sha> <prior-run-id>:<attempt>
```json
{"files":{"frontend/tests/independent/example.test.ts":"complete corrected source\n"}}
```
````

The prior replay must be the latest applicable signed proposal; the prior patch
may also be supplied verbatim as `previous_proposal` in the same JSON object if
its artifact is unavailable. The controller checks the signed digest and replay
outcome, unchanged test blobs and compatible frozen oracles across refreshes.

For a fresh human proposal on current CI evidence, including missing coverage or
initial Tester exhaustion where obligations are missing, use:

````text
/echo recover-tests <approved-plan-sha256> <pr-head-sha> current
```json
{"files":{"frontend/tests/independent/example.test.ts":"complete corrected source\n"}}
```
````

Provide complete file contents, not a diff. Existing attribution, exact path
scope, diff limits, and coverage-only additive constraints still apply. The
current CI must establish the relevant test failures or missing obligations.
For semantic failures the diagnosis must authorize test repair. The existing
`/echo confirm-triage <candidate-key>` command accepts a valid human triage
payload under the existing evidence and attribution rules when the agent has not
produced a conclusive diagnosis.

If independent Java test compilation prevented both Maven test reports from
being produced, a fresh `current` recovery may explicitly include other already
published Java independent tests added by this PR and listed in its approved
scope. This is a human diagnosis, not automatic CI attribution. Both reports
must be `NOT_EXECUTED`, with no recorded Java executions and no other unresolved
quality attribution. The replay must preserve all prior executions, run every
changed test file and both unavailable Java suites, and pass complete CI and
independent audit. Previously observed or inherited tests cannot be included
under this exception. No additional application paths are authorized.

A signed human replay is separate from the two automatic slots. Each request
can be consumed only once; if the replay fails, correct the source and post a
fresh comment. A new request does not reset automatic attempts. The preview runs
without publisher credentials; only a green, authenticated replay and accepted
independent audit can publish the repair. Fresh candidate CI and normal review
remain required after publication.

## Audit escalation

The existing `/echo audit-replay ... human <reviewer>` mechanism also applies to
fully green semantic and combined repair replays, when its signed audit-failure
conditions are satisfied. It requires a distinct authorized reviewer, excludes
the submitting operator, PR author and recorded human implementation owners,
and does not authorize an audit of a red replay. Follow the signed controller
instructions for the exact run, attempt and review. Coverage additions still
require their normal independent audit. A negative substantive verdict is not a
pass; revise the proposal and replay it.

## Human specialist review

An authorized write/admin collaborator may post `/echo request-human-review
<approved-plan-sha256>` (on one line) to route the specialist judgement to a
human rather than retrying the AI. This can be posted after the plan is proposed
and before its exact approval, including after a policy-only refresh. It does
not itself approve the plan or candidate. The usual scope, authenticated green
CI, prescribed and incremental verification, frozen oracles, independent test
publication and applicable audit gates still apply.

Wait for the signed `Human specialist review requested` comment, which binds
the exact plan, HEAD, base, candidate tree, oracle and CI evidence. The linked
workflow context artifact contains the review material and allowed citation
paths. Inspect the code, relevant prior AI findings, specifications (including
known issues), and all relevant supplementary evidence. An independent
write/admin collaborator who did not author candidate changes posts:

````text
/echo human-review <review-key>
```json
{"verdict":"PASS","references":["<retrieved baseline path>"],"evidence":"Specific reasoning about the findings and remaining obligations.","independent":true}
```
````

The controller checks GitHub-linked PR contributors and recorded human
implementation/test recovery contributors. The reviewer must also disclose any
unlinked or otherwise unattributed authorship and must not self-review. Use
`CHANGES_REQUESTED` or `INCONCLUSIVE` if a material issue remains unresolved.
A PASS must be motivated: it need not agree with an AI finding, but cannot
claim unperformed system/platform verification or waive approved requirements.
Product-level residual obligations remain open and are retained in the ledger.

A decision is bound to the exact review key; changed plan, HEAD, base, tree,
oracle or CI evidence requires a new decision. An equivalent transport-only CI
rerun does not invalidate it. Post a fresh comment to change a decision; edited
or deleted verdicts and revoked permissions cannot authorize success. The
ordinary protected status publication and GitHub merge approvals remain in
force. No extra agent or workflow is involved.

## Limits

No fixed numeric ceiling is imposed on new authorized human test recovery
requests. Existing comment/artifact limits, evidence retention, permissions,
concurrency, dependency admission and approved scope still apply. There is no
universal override of Planner, frozen oracle or verification failures.
Use existing plan approval and formal amendment mechanisms if scope or
verification obligations must change. Do not reset or delete ledger history.
