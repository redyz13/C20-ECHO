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

## Limits

No fixed numeric ceiling is imposed on new authorized human test recovery
requests. Existing comment/artifact limits, evidence retention, permissions,
concurrency, dependency admission and approved scope still apply. There is no
universal override of Planner, frozen oracle or Specialist Reviewer failures.
Use existing plan approval and formal amendment mechanisms if scope or
verification obligations must change. Do not reset or delete ledger history.
