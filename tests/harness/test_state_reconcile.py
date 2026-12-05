"""Reconcile acknowledged and interrupted transitions of a governed Issue."""

from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

import test_flow as flow

control = flow.control


class StateReconciliationTests(TestCase):
    def setUp(self):
        self.fixture = flow.ControllerFlowTests("runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.api = self.fixture.api

    def records(self, controller):
        return controller.records(7, controller.comments(7))

    def test_workflow_reports_verified_blocks_and_waits_separately_from_invalid_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "event.json"
            path.write_text("{}", encoding="utf-8")
            env = {"GITHUB_REPOSITORY": flow.REPO, "GH_TOKEN": "fixture",
                   "GITHUB_EVENT_PATH": str(path), "GITHUB_REF": "refs/heads/main",
                   "GITHUB_EVENT_NAME": "schedule", "ECHO_STATUS_TOKEN": "fixture",
                   "ECHO_STATUS_ISSUER": "test[bot]", "ECHO_STATUS_APP_ID": str(flow.STATUS_APP)}
            for error, expected, message in (
                (control.ReconciliationWait("Awaiting current CI"), 0, "waiting"),
                (control.OperationBlocked("Independent review requested changes"), 0, "blocked"),
                (control.Invalid("Replay identity mismatch"), 1, "stopped"),
            ):
                with (
                    self.subTest(message=message),
                    patch.dict(control.os.environ, env),
                    patch("control.GitHub", return_value=self.api),
                    patch("control.git", return_value=flow.BASE),
                    patch.object(control.Controller, "reconcile", side_effect=error),
                    patch("sys.argv", ["control.py", "reconcile", "--issue", "7"]),
                    redirect_stdout(StringIO()) as out,
                    redirect_stderr(StringIO()) as err,
                ):
                    self.assertEqual(control.main(), expected)
                    self.assertIn(message, out.getvalue() + err.getvalue())

    def test_editing_plan_under_same_snapshot_requires_fresh_approval(self):
        controller = self.fixture.controller()
        old = self.fixture.propose()
        self.api.comment(7, flow.PM, f"/echo approve {old['hash']}")
        controller.reconcile(7, defer_assignment=True)
        self.assertIn({"name": "stage:ready-to-implement"}, self.api.issue["labels"])
        self.assertEqual(self.api.assignments, [])
        self.api.issue["labels"] = [{"name": "stage:planning"}]
        self.fixture.responses["planner"]["summary"] = "Review the new requested implementation"
        issue_events = [{"id": 200, "event": "labeled", "label": {"name": "stage:planning"},
                         "actor": {"login": flow.TM, "type": "User"}}]
        pages = self.api.pages

        def reapply(endpoint, *args, **kwargs):
            return issue_events if endpoint == "issues/7/events" else pages(endpoint, *args, **kwargs)

        with patch.object(self.api, "pages", side_effect=reapply):
            controller.reconcile(7, defer_assignment=True)
        revised = [entry["value"] for _, entry in self.records(controller) if entry["kind"] == "plan"][-1]
        self.assertNotEqual(old["hash"], revised["hash"])
        self.assertEqual(old["plan"]["snapshot"], revised["plan"]["snapshot"])
        self.api.comment(7, flow.PM, f"/echo approve {old['hash']}")
        controller.reconcile(7, defer_assignment=True)
        controller.dispatch(7)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:awaiting-approval"}])
        self.assertEqual(self.api.assignments, [])
        self.api.comment(7, flow.PM, f"/echo approve {revised['hash']}")
        controller.reconcile(7, defer_assignment=True)
        controller.dispatch(7)
        controller.dispatch(7)
        self.assertEqual(len(self.api.assignments), 1)

    def test_dependency_wait_is_nonterminal_and_assignment_resumes_after_integrated_close(self):
        self.api.issue["body"] = self.api.issue["body"].replace("none", "integration #9")
        old = self.fixture.propose()
        controller = self.fixture.controller()
        self.api.comment(7, flow.PM, f"/echo approve {old['hash']}")
        self.api.other_issues[9] = {"number": 9, "state": "open", "labels": []}
        controller.reconcile(7)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:ready-to-implement"}])
        self.assertEqual(self.api.assignments, [])
        self.api.other_issues[9].update({"state": "closed", "state_reason": "completed"})
        self.api.issue_events[9] = [{"event": "closed", "id": 9, "commit_id": "5" * 40}]
        controller.dispatch(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:implementing"}])

    def test_dependency_dispatch_resumes_on_actual_pr_closure_with_null_rest_commit(self):
        self.api.issue["body"] = self.api.issue["body"].replace("none", "integration #9")
        approved = self.fixture.propose()
        controller = self.fixture.controller()
        self.api.comment(7, flow.PM, f"/echo approve {approved['hash']}")
        self.api.other_issues[9] = {"number": 9, "state": "closed", "state_reason": "completed", "labels": []}
        self.api.issue_events[9] = [{"event": "closed", "id": 9, "commit_id": None, "created_at": flow.STAMP}]
        controller.reconcile(7)
        self.assertEqual(self.api.assignments, [])
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:ready-to-implement"}])
        self.api.issue_closures[9] = {"state": "CLOSED", "stateReason": "COMPLETED", "event": {
            "createdAt": flow.STAMP, "closer": {"__typename": "PullRequest", "number": 10,
                "merged": True, "baseRefName": "main", "mergeCommit": {"oid": "5" * 40},
                "repository": {"nameWithOwner": flow.REPO}}}}
        controller.dispatch(7)
        controller.dispatch(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:implementing"}])

    def test_interrupted_base_request_is_not_treated_as_accepted(self):
        self.fixture.seeded_tests()
        self.api.main_sha = "6" * 40
        self.api.comparison = "diverged"
        controller = self.fixture.controller()
        request = self.api.request

        def fail_first(method, path, *args, **kwargs):
            if method == "PUT":
                raise flow.control.APIError(503, path)
            return request(method, path, *args, **kwargs)

        with patch.object(self.api, "request", side_effect=fail_first):
            with self.assertRaises(flow.control.APIError):
                controller.reconcile(7)
        self.assertEqual(self.api.updates, [])
        controller.reconcile(7)
        controller.reconcile(7)
        self.assertEqual(len(self.api.updates), 1)
        self.assertEqual([entry["kind"] for _, entry in self.records(controller) if entry["kind"].startswith("update-base")],
                         ["update-base-attempt", "update-base-attempt", "update-base"])

    def test_open_draft_holds_approved_scope_while_its_plan_refresh_is_pending(self):
        approval = self.fixture.propose()
        controller = self.fixture.controller()
        self.api.other_issues[9] = {"number": 9, "state": "open", "labels": [{"name": "stage:awaiting-approval"}]}
        self.api.comments[9] = []
        controller.record(9, "approval", approval, "Original scope approved for the active Draft.")
        self.api.add_pull()
        self.api.pull["body"] = "Closes #9"
        with self.assertRaisesRegex(flow.control.AdmissionWait, "overlap implementing Issue #9"):
            controller.check_dependencies(self.api.issue, approval)
        independent = deepcopy(approval)
        independent["plan"]["scope"] = ["frontend/src/disjoint.ts"]
        independent["plan"]["independent_scope"] = ["frontend/tests/independent/disjoint.test.ts"]
        controller.check_dependencies(self.api.issue, independent)
        self.api.pull["state"] = "closed"
        controller.check_dependencies(self.api.issue, approval)

    def test_base_update_conflict_waits_for_a_manual_update_without_repeating_put(self):
        self.fixture.seeded_tests()
        self.api.main_sha = "6" * 40
        self.api.comparison = "diverged"
        controller = self.fixture.controller()
        request = self.api.request

        def conflict(method, path, *args, **kwargs):
            if method == "PUT":
                raise flow.control.APIError(409, path)
            return request(method, path, *args, **kwargs)

        with patch.object(self.api, "request", side_effect=conflict) as requests:
            controller.reconcile(7)
            controller.reconcile(7)
        self.assertEqual(sum(call.args[0] == "PUT" for call in requests.call_args_list), 1)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:blocked"}])
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "failure")
        head = self.api.pull["head"]["sha"]
        updated = "7" * 40
        self.api.trees[updated] = deepcopy(self.api.trees[head])
        self.api.parents[updated] = head
        self.api.pull["head"]["sha"] = updated
        self.api.set_base(self.api.main_sha)
        self.api.comparison = "ahead"
        self.api.add_ci({"acceptance": flow.case("pass")})
        self.fixture.review("PASS")
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "success")

    def test_ready_for_review_waits_for_rest_to_converge_without_repeating_review(self):
        self.fixture.seeded_tests()
        self.api.add_ci({"acceptance": flow.case("pass")})
        self.fixture.review("PASS")
        controller = self.fixture.controller()
        head = self.api.pull["head"]["sha"]
        draft = deepcopy(self.api.pull)
        with patch.object(self.api, "ready", return_value=None):
            controller.reconcile(7)
        self.assertEqual(self.api.pull, draft)
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")
        self.assertNotIn({"name": "stage:blocked"}, self.api.issue["labels"])
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "success")
        self.assertEqual(self.fixture.invocations.count("reviewer"), 1)
