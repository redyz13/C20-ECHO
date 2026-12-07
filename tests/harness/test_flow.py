"""Local controller simulations. All GitHub, artifact and Copilot I/O is in memory."""

import contextlib
from copy import deepcopy
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch


HARNESS = Path(__file__).resolve().parents[2] / "tools/harness"
sys.path.insert(0, str(HARNESS))
import control


APPLICATION = "frontend/src/example.ts"
TEST = "frontend/tests/independent/example.test.ts"
SPEC = "docs/ground-truth/verification/tcs/test-cases/TC_2.3.md"
ORIGINAL = "test('TC_2.3', () => expect(true).toBe(true));\n"
REPAIRED = "test('TC_2.3', () => expect(1).toBe(1));\n"
REPO = "example/C20-ECHO"
PM = "project-manager"
TM = "team-member"
HEAD = "1" * 40
BASE = "2" * 40
STAMP = "2026-12-01T10:00:00Z"
STATUS_APP = 6040274


def object_id(*value):
    return control.digest(value)[:40]


def case(status, path=TEST, tcs=("TC_2.3",)):
    return {"status": status, "file": path, "tcs": list(tcs), "requirements": []}


class MemoryGitHub:
    repository = REPO
    repo = f"repos/{REPO}"

    def __init__(self):
        self.issue = {
            "number": 7,
            "state": "open",
            "title": "Verify a bounded sample change",
            "body": "### Baseline references\nTC_2.3\n\n### Dependencies\nnone",
            "labels": [{"name": "stage:planning"}],
            "assignees": [],
        }
        self.pull = None
        self.other_pulls = {}
        self.other_issues = {}
        self.issue_events = {}
        self.issue_closures = {}
        self.permissions = {PM: "admin", TM: "write", "reader": "read"}
        self.comments = {7: [], 8: []}
        self.sessions = []
        self.pr_commits = []
        self.trees = {HEAD: {APPLICATION: "export const example = 1;\n"}, BASE: {}}
        self.parents = {}
        self.main_sha = BASE
        self.merge_parents = {}
        self.runs = []
        self.artifacts = {}
        self.control_runs = {50}
        self.control_attempts = {}
        self.replay_jobs = {}
        self.audit_jobs = {}
        self.statuses = {}
        self.assignments = []
        self.pushes = []
        self.ready_calls = 0
        self.commit_calls = 0
        self.updates = []
        self.comparison = "ahead"
        self.fail_advance = False
        self.status_rules = [{"type": "required_status_checks", "parameters": {
            "strict_required_status_checks_policy": True, "required_status_checks": [
                {"context": "echo-ci", "integration_id": 15368},
                {"context": "echo-harness", "integration_id": STATUS_APP},
            ]}}]

    def add_pull(self):
        self.pull = {
            "number": 8, "id": 800, "node_id": "PR_8", "state": "open", "draft": True,
            "created_at": STAMP,
            "body": "Closes #7", "labels": [],
            "base": {"ref": "main", "sha": BASE},
            "head": {"ref": "sample", "sha": HEAD, "repo": {"full_name": REPO}},
        }
        self.set_base(BASE)
        self.sessions = [{"id": "initial", "created_at": STAMP, "completed_at": STAMP,
                          "state": "completed", "task_state": "completed"}]

    def cloud_sessions(self, pull, since):
        self.assert_branch(pull)
        return deepcopy(self.sessions)

    def assert_branch(self, pull):
        assert pull["head"]["ref"] == self.pull["head"]["ref"]

    def set_base(self, sha):
        self.main_sha = sha
        self.pull["base"]["sha"] = sha
        self.pull["merge_commit_sha"] = object_id(sha, self.pull["head"]["sha"])
        self.merge_parents[self.pull["merge_commit_sha"]] = (sha, self.pull["head"]["sha"])

    def regenerate_candidate(self):
        old = self.pull["merge_commit_sha"]
        candidate = object_id(old, "regenerated")
        self.merge_parents[candidate] = self.merge_parents[old]
        self.pull["merge_commit_sha"] = candidate
        return candidate

    def add_ci(self, cases, green=True, meta=None, evidence=None):
        number = 80 + len(self.runs)
        run = {
            "id": number, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/ci.yml",
            "head_repository": {"full_name": REPO}, "head_sha": self.pull["head"]["sha"],
            "pull_requests": [{"number": self.pull["number"], "head": deepcopy(self.pull["head"]),
                               "base": deepcopy(self.pull["base"])}],
            "status": "completed", "conclusion": "success" if green else "failure",
            **(meta or {}),
        }
        self.runs.insert(0, run)
        self.artifacts[number, f"echo-ci-{number}-{run['run_attempt']}"] = {
            "schema": 1, "head": self.pull["head"]["sha"], "base": self.main_sha,
            "sha": self.pull["merge_commit_sha"], "run_id": str(number), "attempt": str(run["run_attempt"]),
            "green": green, "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0), "cases": cases,
            **(evidence or {}),
        }

    def comment(self, number, login, body, user_id=42, kind="User", updated=None):
        payload = {
            "id": 100 + sum(len(items) for items in self.comments.values()),
            "body": body, "user": {"id": user_id, "login": login, "type": kind},
            "created_at": STAMP, "updated_at": updated or STAMP,
        }
        self.comments[number].append(payload)
        return payload

    def get(self, endpoint):
        if endpoint.startswith("collaborators/"):
            login = endpoint.split("/")[1].casefold()
            if login not in self.permissions:
                raise control.APIError(404, endpoint)
            return {"permission": self.permissions[login]}
        if endpoint == "git/ref/heads/main":
            return {"object": {"sha": self.main_sha}}
        if endpoint.startswith("git/ref/heads/"):
            return {"object": {"sha": self.pull["head"]["sha"]}}
        if endpoint.startswith("git/commits/"):
            sha = endpoint.rsplit("/", 1)[1]
            parents = self.merge_parents.get(sha, ())
            if not parents and sha not in self.trees:
                raise control.APIError(404, endpoint)
            files = self.trees.get(sha, self.trees.get(parents[-1], {}) if parents else {})
            return {"sha": sha, "parents": [{"sha": parent} for parent in parents], "tree": {"sha": object_id(files)}}
        if endpoint == "issues/7":
            return deepcopy(self.issue)
        if endpoint == "pulls/8" or endpoint == "issues/8":
            return deepcopy(self.pull)
        if endpoint.startswith("pulls/"):
            return deepcopy(self.other_pulls[int(endpoint.split("/")[1])])
        if endpoint.startswith("issues/"):
            return deepcopy(self.other_issues[int(endpoint.split("/")[1])])
        if endpoint.startswith("actions/runs/") and "/attempts/" in endpoint:
            parts = endpoint.split("/")
            for run in self.runs:
                if (run["id"], run["run_attempt"]) == (int(parts[2]), int(parts[4])):
                    return deepcopy(run)
            run, attempt = int(parts[2]), int(parts[4])
            if run in self.control_runs:
                status = self.control_attempts.get((run, attempt))
                if status is None:
                    uploaded = any(key[0] == run for key in self.artifacts) or (run, attempt) in self.replay_jobs
                    status = "completed" if uploaded else "in_progress"
                return {"id": run, "run_attempt": attempt, "status": status}
        if endpoint.startswith("actions/runs/") and int(endpoint.split("/")[2]) in self.control_runs:
            return {"path": control.WORKFLOW + "@refs/heads/main", "head_branch": "main",
                    "head_repository": {"full_name": REPO}, "head_sha": self.main_sha, "conclusion": "success"}
        if endpoint.startswith("actions/runs/"):
            return {"path": ".github/workflows/other.yml", "head_branch": "main",
                    "head_repository": {"full_name": REPO}}
        if endpoint.startswith("commits/") and "/statuses?" in endpoint:
            return self.statuses.get(endpoint.split("/")[1], [])
        if endpoint.startswith("compare/"):
            start, end = endpoint.split("?", 1)[0].split("/")[1].split("...")
            previous = end
            while previous in self.parents and previous != start:
                previous = self.parents[previous]
            status = "identical" if start == end else ("ahead" if previous == start else self.comparison)
            return {"status": status, "behind_by": int(status in {"behind", "diverged"}),
                    "merge_base_commit": {"sha": start if status in {"ahead", "identical"} or previous == start else BASE}}
        raise AssertionError(f"Unsimulated GET {endpoint}")

    def issue_closure(self, number):
        return deepcopy(self.issue_closures.get(number, {"state": "CLOSED", "stateReason": "COMPLETED", "event": None}))

    def pages(self, endpoint, field=None, limit=None):
        if endpoint.endswith("/comments"):
            return deepcopy(self.comments[int(endpoint.split("/")[1])])
        if endpoint == "issues/7/events":
            return [{"id": 1, "event": "labeled", "label": {"name": "stage:planning"}, "actor": {"login": TM, "type": "User"}}]
        if endpoint.endswith("/events"):
            return deepcopy(self.issue_events.get(int(endpoint.split("/")[1]), []))
        if endpoint == "pulls/8/commits":
            return deepcopy(self.pr_commits)
        if endpoint == "pulls/8/files":
            before, after = self.trees[BASE], self.trees[self.pull["head"]["sha"]]
            return [{"filename": path, "status": "removed" if path not in after else "modified" if path in before else "added"}
                    for path in sorted(before.keys() | after.keys()) if before.get(path) != after.get(path)]
        if endpoint == "pulls?state=open&base=main":
            return deepcopy(([self.pull] if self.pull else []) + list(self.other_pulls.values()))
        if endpoint == "rules/branches/main":
            return deepcopy(self.status_rules)
        if endpoint.startswith("issues?state=open&labels="):
            label = endpoint.split("stage%3A", 1)[1]
            return [deepcopy(issue) for issue in self.other_issues.values()
                    if issue["state"] == "open" and {"name": f"stage:{label}"} in issue["labels"]]
        if endpoint.startswith("actions/workflows/ci.yml/runs?"):
            return deepcopy([run for run in self.runs if run["head_sha"] == endpoint.split("head_sha=", 1)[1]])
        if endpoint.endswith("/jobs"):
            run, attempt = (int(endpoint.split("/")[index]) for index in (2, 4))
            outcome = self.replay_jobs.get((run, attempt), "success")
            audit = self.audit_jobs.get((run, attempt), "success")
            return [{"name": "preview (7)", "conclusion": outcome,
                     "steps": [{"name": control.PREVIEW_STEP, "conclusion": outcome}]},
                    {"name": "publish (7)", "conclusion": audit,
                     "steps": [{"name": control.AUDIT_STEP, "conclusion": audit}]}]
        raise AssertionError(f"Unsimulated listing {endpoint}")

    def post(self, endpoint, data, publish=False):
        if endpoint.endswith("/comments"):
            number = int(endpoint.split("/")[1])
            if publish:
                entry = self.comment(number, "publisher", data["body"], user_id=77)
                entry["created_at"] = entry["updated_at"] = datetime.now(timezone.utc).isoformat()
                return entry
            return self.comment(number, "github-actions[bot]", data["body"], user_id=control.BOT_ID, kind="Bot")
        if endpoint == "issues/7/assignees":
            if not publish:
                raise AssertionError("Assignment bypasses the publisher identity")
            self.assignments.append(data)
            self.issue["assignees"] = [{"login": "copilot-swe-agent[bot]"}]
            return self.issue
        if endpoint.startswith("statuses/"):
            target = endpoint.split("/")[1]
            self.statuses.setdefault(target, []).insert(0, {**data, "creator": {"id": control.BOT_ID}})
            return self.statuses[target][0]
        raise AssertionError(f"Unsimulated POST {endpoint}")

    def request(self, method, endpoint, data=None, publish=False):
        if publish and (method, endpoint) == ("GET", "user"):
            return {"id": 77}
        if publish and (method, endpoint) == ("PUT", f"{self.repo}/pulls/8/update-branch"):
            self.updates.append(data)
            return {"message": "Branch refresh requested"}
        raise AssertionError(f"Unsimulated request {method} {endpoint}")

    def labels(self, number, remove=(), add=()):
        issue = self.issue if number == 7 else self.pull
        labels = {item["name"] for item in issue["labels"]}
        issue["labels"] = [{"name": name} for name in sorted((labels - set(remove)) | set(add))]

    def tree(self, sha):
        return object_id(sha, "tree"), {path: {"mode": "100644", "sha": object_id(text), "body": text}
                                      for path, text in self.trees[sha].items()}

    @staticmethod
    def file(tree, path):
        return tree.get(path, {}).get("body")

    def candidate_commit(self, number, files, parent, base_tree, *, independent=True):
        self.commit_calls += 1
        assert number == 8 and base_tree == object_id(parent, "tree")
        for path in files:
            control.allowed_path(path, independent)
        commit = object_id(parent, files)
        self.trees[commit] = {**self.trees[parent], **files}
        self.parents[commit] = parent
        return commit

    def advance(self, pull, parent, expected_base, commit):
        if self.fail_advance:
            self.fail_advance = False
            raise control.Invalid("Simulated interruption after publication authorization")
        assert pull["number"] == 8 and parent == self.pull["head"]["sha"]
        assert expected_base == self.main_sha and self.parents[commit] == parent
        self.pull["head"]["sha"] = commit
        self.set_base(expected_base)
        self.pushes.append(commit)

    def restore_independent_commit(self, number, changes, parent, base_tree):
        assert number == 8 and base_tree == object_id(parent, "tree")
        blobs = {object_id(content): content for tree in self.trees.values() for content in tree.values()}
        restored = dict(self.trees[parent])
        for path, oid in changes.items():
            if oid is None:
                del restored[path]
            else:
                restored[path] = blobs[oid]
        commit = object_id(parent, restored)
        self.parents[commit] = parent
        self.trees[commit] = restored
        return commit

    def ready(self, pull):
        assert self.pull["head"]["sha"] == pull["head"]["sha"]
        self.pull["draft"] = False
        self.ready_calls += 1


class SimulatedController(control.Controller):
    policy = "synthetic-policy"

    def plan_context(self, issue):
        return control.snapshot(issue, "synthetic-baseline", self.policy)

    def retrieve(self, role, refs):
        return ({"manifest_sha256": control.digest([role, refs]), "baseline": {"git_commit": BASE},
                 "selection": [{"path": SPEC}],
                 "verification": {"selected_cases": {"TC_2.3": {}}, "requirements": {}}},
                b"Synthetic fixture for the controller simulation.")

    def load_artifact(self, run, name, member="evidence.json"):
        return deepcopy(self.api.artifacts[run, name])

    def load_artifact_members(self, run, name, expected):
        data = self.api.artifacts[run, name]
        return tuple(deepcopy(data[member]) for member in expected)


class CloudTransportTests(unittest.TestCase):
    def test_scopes_agent_task_lookup_to_the_pr_branch_and_user_credential(self):
        api = control.GitHub(REPO, "read-token", "user-token")
        pull = MemoryGitHub()
        pull.add_pull()
        artifact = {"provider": "github", "type": "pull", "data": {"id": pull.pull["id"]}}
        task = {"id": "task-id", "artifacts": [artifact]}
        session = {"id": "session-id", "task_id": "task-id", "head_ref": "sample", "base_ref": "main",
                   "created_at": STAMP, "completed_at": STAMP, "state": "completed", "prompt": "not returned"}
        listing = {"tasks": [task, {"id": "other-pr", "artifacts": [{**artifact, "data": {"id": 88}}]}]}
        repair = {**session, "id": "repair-id", "base_ref": "sample"}
        details = {**task, "state": "completed", "sessions": [session, repair,
                   {**session, "head_ref": "other"}, {**session, "base_ref": "other"}]}
        with patch.object(api, "request", side_effect=[listing, details]) as request:
            sessions = api.cloud_sessions(pull.pull, STAMP)
        self.assertEqual(sessions, [{"id": identifier, "created_at": STAMP, "completed_at": STAMP,
                                    "state": "completed", "task_state": "completed"}
                                   for identifier in ("session-id", "repair-id")])
        endpoint = f"agents/repos/{REPO}/tasks"
        options = {"publish": True, "api_version": "2026-03-10"}
        self.assertEqual(request.call_args_list, [
            call("GET", f"{endpoint}?since=2026-12-01T10%3A00%3A00Z&per_page=100&page=1", **options),
            call("GET", f"{endpoint}/task-id", **options),
        ])


class ControllerFlowTests(unittest.TestCase):
    def setUp(self):
        environment = patch("control.os", SimpleNamespace(environ={
            "ECHO_PM_USERS": PM, "ECHO_LEDGER_KEY": "synthetic-unit-test-key-not-a-credential",
            "GITHUB_RUN_ID": "50", "GITHUB_RUN_ATTEMPT": "1",
            "ECHO_STATUS_APP_ID": str(STATUS_APP),
        }))
        environment.start()
        self.addCleanup(environment.stop)
        self.api = MemoryGitHub()
        self.responses = {}
        self.invocations = []
        stubs = patch("control.invoke", side_effect=self.reply)
        stubs.start()
        self.addCleanup(stubs.stop)
        normalizer = patch("control.normalize", side_effect=lambda root, files, scope, independent: files)
        self.normalizer = normalizer.start()
        self.addCleanup(normalizer.stop)

    def controller(self, event=None, kind="schedule"):
        return SimulatedController(self.api, event or {}, kind)

    def reply(self, role, retrieved, material, files=None, manifest=None):
        if role == "tester" and material["mode"] == "oracle":
            self.invocations.append("test-oracles")
            self.assertIsNone(files)
            self.assertNotIn("changes", material)
            return {"oracles": [{"id": "TC_2.3", "source": SPEC, "setup": "Synthetic record",
                                 "action": "Run the operation", "expected": "Observe the prescribed outcome"}]}
        self.invocations.append(role)
        return deepcopy(self.responses[role])

    def propose(self):
        self.responses["planner"] = {
            "schema": 1, "status": "READY_FOR_APPROVAL", "summary": "Sample",
            "references": ["TC_2.3"], "scope": [APPLICATION], "independent_scope": [TEST],
            "implementation": ["Implement the approved path"], "acceptance": ["Observe the prescribed case"],
            "verification": "Use controlled synthetic fixtures", "cases": ["TC_2.3"],
            "risk": ["Check preservation of the oracle"], "incremental_checks": [],
        }
        controller = self.controller()
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        return next(event["value"] for _, event in events if event["kind"] == "plan")

    def approved_pull(self):
        approved = self.propose()
        self.api.comment(7, PM, f"/echo approve {approved['hash']}")
        controller = self.controller()
        controller.reconcile(7)
        self.api.add_pull()
        return approved

    def seeded_tests(self):
        approved = self.approved_pull()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        self.controller().reconcile(7)
        self.assertEqual(len(self.api.pushes), 1)
        return approved

    def test_green_ci_with_a_failing_execution_stops_before_independent_generation(self):
        self.approved_pull()
        self.api.add_ci({"implementation-case": case("failure", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        with self.assertRaisesRegex(control.Invalid, "complete passing quality"):
            self.controller().reconcile(7)
        self.assertNotIn("test-oracles", self.invocations)
        self.assertNotIn("tester", self.invocations)
        self.assertFalse(self.api.pushes)

    def test_equivalent_ci_rerun_does_not_reset_initial_tester_attempts(self):
        self.approved_pull()
        cases = {"implementation-case": case("pass", APPLICATION, ())}
        self.api.add_ci(cases)
        self.responses["tester"] = {}
        for _ in range(2):
            with self.assertRaises(control.AgentFailure):
                self.controller().reconcile(7)
        self.api.add_ci(cases)
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        with self.assertRaisesRegex(control.AgentFailure, r"\[blocked\]"):
            self.controller().reconcile(7)
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertEqual(self.invocations.count("tester"), 4)
        controller = self.controller()
        attempts = [entry["value"] for _, entry in controller.records(7, controller.comments(7))
                    if entry["kind"] == "agent-attempt" and entry["value"]["role"] == "initial-tester"]
        self.assertEqual(len(attempts), control.AGENT_ATTEMPT_LIMIT)
        self.assertFalse(self.api.pushes)

    def review(self, verdict):
        self.responses["reviewer"] = {"verdict": verdict, "references": [SPEC],
                                      "evidence": "The example exercised the prescribed outcome."}

    def diagnosis(self, *pairs):
        self.responses["triage"] = {"failures": [
            {"id": key, "kind": kind, "confidence": "HIGH",
             "files": [TEST] if kind == "TEST_DEFECT" else [],
             "evidence": "The synthetic case reproduces the observed defect.", "reference": SPEC}
            for key, kind in pairs
        ]}

    def test_exact_approval_ignores_forged_and_edited_requests_and_dispatches_once(self):
        older = self.propose()
        newer = {**older["plan"], "summary": "A different valid plan"}
        self.controller().record(7, "plan", {"hash": control.digest(newer), "plan": newer, "request": 2}, "Another plan")
        command = f"/echo approve {older['hash']}"
        self.api.comment(7, "not-a-maintainer", command)
        self.api.comment(7, PM, command, updated="2026-12-01T11:00:00Z")
        self.api.comment(7, PM, f"/echo approve {'f' * 64}")
        self.controller().reconcile(7)
        self.assertEqual(self.api.assignments, [])
        self.api.comment(7, TM, command)
        self.controller().reconcile(7)
        self.controller().reconcile(7)
        self.assertEqual(len(self.api.assignments), 1)
        doc = self.api.assignments[0]["agent_assignment"]
        self.assertIn(older["hash"], doc["custom_instructions"])
        self.assertNotIn(control.digest(newer), doc["custom_instructions"])

    def amend_request(self, previous, actor=PM, delta=None, updated=None):
        payload = {"summary": "Corrected implementation scope", "scope": ["frontend/src/corrected.ts"],
                   "implementation": ["Use the corrected path"], "reason": "Replace the overlapping path"}
        if delta:
            payload.update(delta)
        return self.api.comment(7, actor, f"/echo amend-plan {previous['hash']}\n```json\n"
                                + json.dumps(payload) + "\n```", updated=updated)

    def test_pm_amendment_supersedes_old_plan_without_agent_or_dispatch(self):
        previous = self.propose()
        controller = self.controller()
        controller.policy = "updated-policy"
        self.amend_request(previous)
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        amended = events[-1][1]["value"]
        self.assertEqual(amended["origin"], "planning-amendment")
        self.assertEqual(amended["plan"]["scope"], ["frontend/src/corrected.ts"])
        self.assertEqual(amended["plan"]["amended_from"], previous["hash"])
        self.assertEqual(amended["plan"]["snapshot"]["policy"], "updated-policy")
        for field in ("references", "acceptance", "cases", "dependencies", "independent_scope",
                      "incremental_checks", "additional_verification", "risk", "verification"):
            self.assertEqual(amended["plan"][field], previous["plan"][field])
        self.api.comment(7, PM, f"/echo approve {previous['hash']}")
        controller.reconcile(7)
        self.assertEqual(self.api.assignments, [])
        self.assertEqual(self.invocations, ["planner"])
        self.api.comment(7, PM, f"/echo approve {amended['hash']}")
        controller.reconcile(7, defer_assignment=True)
        self.assertEqual(self.api.assignments, [])
        controller.dispatch(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertIn(amended["hash"], self.api.assignments[0]["agent_assignment"]["custom_instructions"])

    def test_amendment_rejects_non_pm_edited_protected_or_extra_fields(self):
        previous = self.propose()
        controller = self.controller()
        for actor, delta, updated in ((TM, None, None), (PM, None, "edited"),
                                      (PM, {"scope": ["tools/harness/control.py"]}, None),
                                      (PM, {"acceptance": ["weakened"]}, None)):
            self.amend_request(previous, actor, delta, updated)
        controller.reconcile(7)
        self.assertEqual(len(controller.records(7, controller.comments(7))), 1)
        self.assertFalse(self.api.assignments)
        self.assertEqual(self.invocations, ["planner"])

    def test_amendment_rejects_changed_issue_body_and_existing_draft(self):
        previous = self.propose()
        controller = self.controller()
        self.amend_request(previous)
        body = self.api.issue["body"]
        self.api.issue["body"] += "\nchanged"
        controller.reconcile(7)
        self.assertEqual(len(controller.records(7, controller.comments(7))), 1)
        self.api.issue["body"] = body
        self.api.add_pull()
        controller.reconcile(7)
        self.assertEqual(len(controller.records(7, controller.comments(7))), 1)
        self.assertFalse(self.api.assignments)

    def test_amendment_cannot_replace_approved_or_reserved_plan(self):
        previous = self.propose()
        controller = self.controller()
        self.api.comment(7, PM, f"/echo approve {previous['hash']}")
        controller.reconcile(7, defer_assignment=True)
        self.amend_request(previous)
        controller.reconcile(7, defer_assignment=True)
        events = controller.records(7, controller.comments(7))
        self.assertEqual([entry["kind"] for _, entry in events], ["plan", "approval"])
        self.assertFalse(self.api.assignments)

    def test_amendment_preserves_incremental_observation_scope(self):
        previous = self.propose()
        controller = self.controller()
        # Synthetic signed ready plan with an additional uncovered requirement.
        self.api.issue["body"] = "### Baseline references\nRF_GA_7 TC_2.3\n\n### Dependencies\nnone"
        frozen = {**previous["plan"], "snapshot": controller.plan_context(self.api.issue),
                  "references": ["RF_GA_7", "TC_2.3"], "additional_verification": ["RF_GA_7"]}
        raw = {"requirement": "RF_GA_7", "criterion": 1, "scope": [APPLICATION], "test": TEST,
               "observation": "Check the persisted result", "remaining": "Verify integrated behavior"}
        frozen["incremental_checks"] = control.incremental_checks(frozen, [raw])
        latest = {"hash": control.digest(frozen), "plan": frozen, "request": 2, "origin": "planning"}
        controller.record(7, "plan", latest, "Ready plan with incremental observation")
        retrieve = controller.retrieve
        def material(role, refs):
            manifest, content = retrieve(role, refs)
            if role == "tester":
                manifest["verification"]["requirements"] = {"RF_GA_7": {"additional_verification_needed": True}}
            return manifest, content
        with patch.object(controller, "retrieve", side_effect=material):
            self.amend_request(latest)
            controller.reconcile(7)
            self.assertEqual(len(controller.records(7, controller.comments(7))), 2)
            self.amend_request(latest, delta={"scope": [APPLICATION, "frontend/src/corrected.ts"]})
            controller.reconcile(7)
        records = controller.records(7, controller.comments(7))
        self.assertEqual(len(records), 3)
        self.assertEqual(records[-1][1]["value"]["plan"]["incremental_checks"], frozen["incremental_checks"])
        self.assertEqual(self.invocations, ["planner"])
        self.assertFalse(self.api.assignments)

    def test_amendment_same_policy_invalidates_old_digest_and_is_idempotent(self):
        previous = self.propose()
        controller = self.controller()
        self.amend_request(previous)
        controller.reconcile(7)
        controller.reconcile(7)
        self.api.comment(7, PM, f"/echo approve {previous['hash']}")
        controller.reconcile(7)
        self.assertEqual(len(controller.records(7, controller.comments(7))), 2)
        self.assertFalse(self.api.assignments)
        self.assertEqual(self.invocations, ["planner"])

    def test_ledger_requires_signature_bot_identity_and_controller_provenance(self):
        controller = self.controller()
        genuine = controller.record(7, "fixture", {"id": 7}, "Fixture receipt")
        marker = genuine["body"].splitlines()[-1]
        fake_hash = marker[:-5] + ("0" if marker[-5] != "0" else "1") + marker[-4:]
        self.api.comment(7, "github-actions[bot]", fake_hash, user_id=control.BOT_ID, kind="Bot")
        self.api.comment(7, "malicious-publisher", marker)
        controller.run_id = 51
        controller.record(7, "fixture", {"id": 51}, "Unrelated workflow")
        controller.run_id = 50
        controller.record(8, "fixture", {"id": 8}, "Wrong Issue")
        self.api.comments[7].append(self.api.comments[8][-1])
        self.assertEqual([entry[1]["value"] for entry in controller.records(7, controller.comments(7))],
                         [{"id": 7}])

    def test_serialized_admission_dispatches_only_after_exact_approval(self):
        planned = self.propose()
        controller = self.controller()
        controller.dispatch(7)
        self.assertEqual(self.api.assignments, [])
        self.api.comment(7, PM, f"/echo approve {planned['hash']}")
        controller.reconcile(7, defer_assignment=True)
        self.assertEqual(self.api.assignments, [])
        controller.dispatch(7)
        controller.dispatch(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertIn(planned["hash"], self.api.assignments[0]["agent_assignment"]["custom_instructions"])

    def test_invalid_plan_enters_blocked_and_is_not_retried_by_schedule(self):
        self.responses["planner"] = {"schema": 1, "status": "READY_FOR_APPROVAL", "summary": "Missing scope"}
        controller = self.controller()
        controller.reconcile(7)
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        plans = [entry["value"]["plan"] for _, entry in events if entry["kind"] == "plan"]
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["status"], "BLOCKED")
        self.assertEqual(self.invocations, ["planner"] * 4)
        self.assertFalse(self.api.assignments)

    def test_failed_agent_work_cannot_loop_on_the_same_candidate(self):
        controller = self.controller()
        issue = self.api.get("issues/7")
        for _ in range(2):
            events = controller.records(7, controller.comments(7))
            controller.begin_agent_attempt(issue, events, "fixed-candidate", "reviewer")
        events = controller.records(7, controller.comments(7))
        with self.assertRaisesRegex(control.Invalid, "retry limit"):
            controller.begin_agent_attempt(issue, events, "fixed-candidate", "reviewer")
        controller.begin_agent_attempt(issue, events, "new-candidate", "reviewer")

    def test_recovers_interrupted_publication_and_authorizes_verified_head(self):
        self.approved_pull()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        self.api.fail_advance = True
        with self.assertRaisesRegex(control.Invalid, "interruption"):
            self.controller().reconcile(7)
        self.assertEqual(self.api.pushes, [])
        self.controller().reconcile(7)
        self.assertEqual(self.api.commit_calls, 1)
        self.assertEqual(self.invocations.count("tester"), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.api.add_ci({"acceptance": case("pass")})
        self.review("PASS")
        self.controller().reconcile(7)
        self.controller().reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.invocations.count("reviewer"), 1)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "success")
        self.assertNotIn(self.api.pull["merge_commit_sha"], self.api.statuses)

    def test_prior_publication_cannot_move_ref_under_different_plan_or_base(self):
        approved = self.approved_pull()
        pull = deepcopy(self.api.pull)
        receipt = {"parent": HEAD, "base": BASE, "commit": "3" * 40, "plan": "x" * 64}
        controller = self.controller()
        self.assertFalse(controller.reconcile_publication(self.api.issue, pull, approved, [receipt]))
        receipt.update({"plan": approved["hash"], "base": "4" * 40})
        self.assertFalse(controller.reconcile_publication(self.api.issue, pull, approved, [receipt]))
        receipt.update({"base": BASE, "candidate": "5" * 40})
        self.assertFalse(controller.reconcile_publication(self.api.issue, pull, approved, [receipt]))
        self.assertEqual(self.api.pushes, [])

    def test_unrelated_or_changed_base_evidence_does_not_authorize_review(self):
        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        self.api.set_base("5" * 40)
        self.api.comparison = "behind"
        self.controller().reconcile(7)
        self.controller().reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "pending")
        self.assertEqual(self.api.updates, [{"expected_head_sha": self.api.pull["head"]["sha"]}])
        self.assertNotIn("reviewer", self.invocations)
        self.assertEqual(self.api.ready_calls, 0)
        self.api.add_ci({"acceptance": case("pass")})
        self.controller().reconcile(7)
        self.assertNotIn("reviewer", self.invocations)
        self.assertIn("base refresh", self.api.statuses[self.api.pull["head"]["sha"]][0]["description"])

    def test_run_conclusion_and_commit_must_match_authenticated_artifact(self):
        for change in ({"green": False}, {"sha": "5" * 40}, {"attempt": "3"}):
            with self.subTest(change=change):
                self.api.add_pull()
                self.api.add_ci({"acceptance": case("pass")}, evidence=change)
                with self.assertRaisesRegex(control.Invalid, "conflicts"):
                    self.controller().ci(self.api.pull)

    def test_repair_implementation_requests_once_on_the_same_head(self):
        self.seeded_tests()
        self.api.add_ci({"f1": case("failure")}, green=False)
        self.diagnosis(("f1", "IMPLEMENTATION_DEFECT"))
        self.controller().reconcile(7)
        self.controller().reconcile(7)
        messages = [item["body"] for item in self.api.comments[8] if item["body"].startswith("@copilot")]
        self.assertEqual(len(messages), 1)
        self.assertIn("Preserve independent tests", messages[0])
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertIn({"name": "stage:fix"}, self.api.pull["labels"])

    def test_waits_until_cloud_finishes_initial_session_even_with_green_ci(self):
        self.approved_pull()
        self.api.sessions[0].update(state="in_progress", task_state="in_progress", completed_at=None)
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        self.controller().reconcile(7)
        self.assertFalse(self.api.pushes)
        self.assertNotIn("test-oracles", self.invocations)
        self.api.sessions[0].update(state="completed", completed_at=STAMP)
        self.controller().reconcile(7)
        self.assertFalse(self.api.pushes)
        self.api.sessions[0]["task_state"] = "completed"
        self.controller().reconcile(7)
        self.assertEqual(self.invocations[-2:], ["test-oracles", "tester"])
        self.assertEqual(len(self.api.pushes), 1)

    def test_repair_requires_new_completed_session_before_candidate_work(self):
        self.seeded_tests()
        self.api.add_ci({"f1": case("failure")}, green=False)
        self.diagnosis(("f1", "IMPLEMENTATION_DEFECT"))
        self.controller().reconcile(7)
        submitted_at = self.api.comments[8][-1]["created_at"]
        self.api.comments[8].clear()
        head = self.api.pull["head"]["sha"]
        fixed = object_id(head, "repaired")
        self.api.trees[fixed] = {**self.api.trees[head], APPLICATION: "export const example = 2;\n"}
        self.api.parents[fixed] = head
        self.api.pull["head"]["sha"] = fixed
        self.api.set_base(BASE)
        self.api.add_ci({"acceptance": case("pass")})
        self.review("PASS")
        self.controller().reconcile(7)
        self.assertNotIn("reviewer", self.invocations)
        self.api.sessions.append({"id": "repair", "created_at": submitted_at, "completed_at": submitted_at,
                                  "state": "completed", "task_state": "completed"})
        self.controller().reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.invocations.count("test-oracles"), 1)

    def test_scope_extension_requires_current_plan_write_access_and_exact_paths(self):
        approved = self.approved_pull()
        new_path = "frontend/src/extra.ts"
        for author, target in (("visitor", new_path), (TM, "frontend/package.json"), (TM, TEST), (TM, "docs/ground-truth/README.md")):
            self.api.comment(7, author, f"/echo extend {approved['hash']} {target}")
        controller = self.controller()
        controller.dispatch(7)
        events = controller.records(7, controller.comments(7))
        self.assertEqual(sum(entry["kind"] == "approval" for _, entry in events), 1)
        self.api.comment(7, TM, f"/echo extend {approved['hash']} {new_path}")
        controller.dispatch(7)
        controller.dispatch(7)
        events = controller.records(7, controller.comments(7))
        grants = [entry["value"] for _, entry in events if entry["kind"] == "approval"]
        self.assertEqual(len(grants), 2)
        self.assertEqual(grants[-1]["plan"]["scope"], sorted([APPLICATION, new_path]))
        self.assertNotEqual(grants[-1]["hash"], grants[0]["hash"])
        with self.assertRaisesRegex(control.Invalid, "superseded"):
            controller.check_approval_current(grants[0])

    def extend(self, controller, approved, path):
        self.api.comment(7, PM, f"/echo extend {approved['hash']} {path}")
        controller.dispatch(7)
        events = controller.records(7, controller.comments(7))
        return [entry["value"] for _, entry in events if entry["kind"] == "approval"][-1]

    def test_amended_plan_resumes_once_on_same_head_after_prior_repair_ends(self):
        approved = self.seeded_tests()
        self.api.add_ci({"f1": case("failure")}, green=False)
        self.diagnosis(("f1", "IMPLEMENTATION_DEFECT"))
        controller = self.controller()
        controller.reconcile(7)
        repair_at = self.api.comments[8][-1]["created_at"]
        amended = self.extend(controller, approved, "frontend/src/extra.ts")
        controller.reconcile(7)
        self.assertEqual(len(self.api.comments[8]), 1)
        self.api.sessions.append({"id": "repair", "created_at": repair_at, "completed_at": repair_at,
                                  "state": "failed", "task_state": "failed"})
        controller.reconcile(7)
        controller.reconcile(7)
        self.assertEqual(len(self.api.comments[8]), 2)
        self.assertIn("Resume work", self.api.comments[8][-1]["body"])
        self.assertIn(amended["hash"], self.api.comments[8][-1]["body"])
        self.assertIn(f"#issuecomment-{amended['plan_comment']}", self.api.comments[8][-1]["body"])
        self.assertIn(amended["plan"]["implementation_context"]["manifest_sha256"], self.api.comments[8][-1]["body"])
        self.assertIn(self.api.pull["head"]["sha"], self.api.comments[8][-1]["body"])
        resume_at = self.api.comments[8][-1]["created_at"]
        self.api.add_ci({"acceptance": case("pass")})
        self.review("PASS")
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 0)
        self.api.sessions.append({"id": "resume", "created_at": resume_at, "completed_at": resume_at,
                                  "state": "completed", "task_state": "completed"})
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        events = controller.records(7, controller.comments(7))
        receipts = [entry["value"] for _, entry in events if entry["kind"] == "test-oracles"]
        self.assertEqual([item["plan"] for item in receipts], [approved["hash"], amended["hash"]])
        self.assertEqual(receipts[0]["oracle"]["oracles"], receipts[1]["oracle"]["oracles"])

        self.api.pull["draft"] = True
        self.extend(controller, amended, "frontend/src/another.ts")
        with self.assertRaisesRegex(control.Invalid, "budget exhausted"):
            controller.reconcile(7)
        self.assertEqual(len(self.api.comments[8]), 2)

    def test_scope_extension_can_resume_an_empty_draft_before_ci(self):
        approved = self.approved_pull()
        self.api.trees[HEAD] = {}
        controller = self.controller()
        self.extend(controller, approved, "frontend/src/extra.ts")
        controller.reconcile(7)
        self.assertIn("Resume work", self.api.comments[8][-1]["body"])
        self.assertEqual(self.api.pushes, [])

    def test_contract_group_reserves_related_outputs_without_blocking_other_source_files(self):
        approved = self.approved_pull()
        contract = "contracts/openapi.yaml"
        output = "frontend/src/generated/sdk.ts"
        self.api.other_issues[9] = {"number": 9, "state": "open", "labels": [{"name": "stage:ready-to-implement"}]}
        self.api.comments[9] = []
        controller = self.controller()
        other = {"plan": {**approved["plan"], "scope": [output],
                          "independent_scope": ["frontend/tests/independent/other.test.ts"]}}
        controller.record(9, "approval", other, "Existing client work")
        controller.check_dependencies(self.api.issue, approved)
        self.api.comment(7, PM, f"/echo extend {approved['hash']} {contract}")
        controller.record(9, "assignment-intent", {"plan": "other-plan"}, "Serialized admission")
        with self.assertRaisesRegex(control.Invalid, "overlap implementing Issue #9"):
            controller.dispatch(7)

    def test_client_generation_is_authorized_only_by_an_actual_openapi_change(self):
        contract = {"filename": "contracts/openapi.yaml", "status": "modified"}
        generated = {"filename": "frontend/src/generated/sdk.ts", "status": "modified"}
        control.enforce_diff([contract, generated], [contract["filename"]], {})
        with self.assertRaisesRegex(control.Invalid, "contract"):
            control.enforce_diff([generated], [contract["filename"], generated["filename"]], {})
        with self.assertRaisesRegex(control.Invalid, "outside"):
            control.enforce_diff([contract, generated], [APPLICATION], {})

    def test_non_junit_compile_failure_routes_to_implementation_before_tester(self):
        self.approved_pull()
        checks = {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1}
        self.api.add_ci({}, green=False, evidence={"checks": checks, "check_failures": {"java": "COMPILATION"},
                                                  "report_errors": {"backend-unit": "NOT_EXECUTED"}})
        self.controller().reconcile(7)
        self.assertIn("COMPILATION", self.api.comments[8][-1]["body"])
        self.assertNotIn("tester", self.invocations)
        self.assertNotIn("test-oracles", self.invocations)

    def test_java_format_repair_commits_scoped_application_file_without_implementer(self):
        source = "backend/src/main/java/org/c20/echo/ExternalServicesFactory.java"
        formatted = "class ExternalServicesFactory {}\n"
        with patch(f"{__name__}.APPLICATION", source):
            self.api.trees[HEAD] = {source: "class ExternalServicesFactory  {}\n"}
            self.seeded_tests()
            self.api.add_ci({"application": case("pass", source, ())}, green=False, evidence={
                "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1},
                "check_failures": {"java": "FORMAT"}, "technical": {"java": {"files": [source]}},
            })
            self.normalizer.side_effect = lambda *args, **kwargs: {source: formatted}
            self.normalizer.reset_mock()
            controller = self.controller()
            self.api.fail_advance = True
            with self.assertRaisesRegex(control.Invalid, "interruption"):
                controller.reconcile(7)
            self.assertEqual(len(self.api.pushes), 1)
            self.api.regenerate_candidate()
            controller.reconcile(7)
            self.assertEqual(self.normalizer.call_count, 1)
        self.assertFalse(self.api.comments[8])
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]], {source: formatted, TEST: ORIGINAL})
        events = controller.records(7, controller.comments(7))
        self.assertTrue(any(event["kind"] == "implementation-format" for _, event in events))
        self.assertEqual(sum(event["kind"] == "publication" for _, event in events), 1)
        self.assertFalse(any(event["kind"] == "fix" for _, event in events))
        self.assertEqual(self.invocations, ["planner", "test-oracles", "tester"])

    def test_java_format_with_no_file_attribution_blocks_both_actors(self):
        self.approved_pull()
        self.api.add_ci({"application": case("pass", APPLICATION, ())}, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1},
            "check_failures": {"java": "FORMAT"}, "technical": {},
        })
        self.controller().reconcile(7)
        self.assertFalse(self.api.comments[8])
        self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])
        self.assertNotIn("tester", self.invocations)

    def test_initial_java_test_is_formatted_before_signing_publication(self):
        test = "backend/src/test/java/org/c20/echo/independent/ExternalServicesFactoryTest.java"
        formatted = "class ExternalServicesFactoryTest {}\n"
        with patch.multiple(__name__, TEST=test, ORIGINAL="class ExternalServicesFactoryTest  {}\n"):
            self.normalizer.side_effect = lambda *args, **kwargs: {test: formatted}
            self.seeded_tests()
        self.assertEqual(self.api.trees[self.api.pushes[0]][test], formatted)
        controller = self.controller()
        events = controller.records(7, controller.comments(7))
        publication = next(event["value"] for _, event in events if event["kind"] == "publication")
        self.assertEqual(publication["files"], {test: object_id(formatted)})

    def test_infrastructure_failure_does_not_dispatch_implementation(self):
        self.approved_pull()
        checks = {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "install": 1}
        self.api.add_ci({}, green=False, evidence={"checks": checks, "check_failures": {"install": "INFRASTRUCTURE"}})
        self.controller().reconcile(7)
        self.assertFalse(self.api.comments[8])
        self.assertIn("INFRASTRUCTURE", self.api.statuses[self.api.pull["head"]["sha"]][0]["description"])

    def test_tester_output_cannot_replace_the_frozen_oracle_digest(self):
        self.approved_pull()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}, "oracle_sha256": "0" * 64}
        with self.assertRaisesRegex(control.Invalid, "must contain only: files"):
            self.controller().reconcile(7)
        self.assertFalse(self.api.pushes)

    def test_tester_contract_correction_reuses_frozen_digest_and_budget(self):
        self.approved_pull()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        seen = []

        def faulty_then_correct(role, retrieved, material, files=None, manifest=None):
            result = self.reply(role, retrieved, material, files, manifest)
            if role == "tester" and material["mode"] == "initial":
                seen.append(material)
                if len(seen) == 1:
                    result["files"] = {APPLICATION: ORIGINAL}
            return result

        with patch("control.invoke", side_effect=faulty_then_correct):
            with self.assertRaisesRegex(control.Invalid, "exact authorized file scope"):
                self.controller().reconcile(7)
            self.controller().reconcile(7)
        self.assertIsNone(seen[0]["correction"])
        self.assertIn("exact authorized file scope", seen[1]["correction"])
        self.assertEqual(seen[0]["oracle"], seen[1]["oracle"])
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertEqual(len(self.api.pushes), 1)
        controller = self.controller()
        published = [event["value"] for _, event in controller.records(7, controller.comments(7))
                     if event["kind"] == "publication"]
        self.assertEqual(published[-1]["oracle"], seen[0]["oracle"]["sha256"])

    def test_missing_files_recovered_inside_one_initial_tester_attempt(self):
        self.approved_pull()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        seen = []

        def reply(role, retrieved, material, files=None, manifest=None):
            value = self.reply(role, retrieved, material, files, manifest)
            if role == "tester" and material["mode"] == "initial":
                seen.append(material)
                if len(seen) == 1:
                    return {}
            return value

        controller = self.controller()
        with patch("control.invoke", side_effect=reply):
            controller.reconcile(7)
        self.assertEqual(len(seen), 2)
        self.assertIn("missing required fields: files", seen[1]["correction"])
        self.assertEqual({k: v for k, v in seen[0].items() if k != "correction"},
                         {k: v for k, v in seen[1].items() if k != "correction"})
        events = controller.records(7, controller.comments(7))
        attempts = [entry["value"] for _, entry in events if entry["kind"] == "agent-attempt"
                    and entry["value"]["role"] == "initial-tester"]
        self.assertEqual(len(attempts), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertEqual(self.invocations.count("test-oracles"), 1)

    def test_bare_file_map_is_normalized_in_all_file_modes_with_original_validation(self):
        approved = self.approved_pull()
        controller = self.controller()
        second = "backend/src/test/java/org/c20/echo/access/independent/AdultAccessFlowTest.java"
        allowed = {TEST, second}
        sources = {TEST: ORIGINAL, second: "class AdultAccessFlowTest {}\n"}
        for mode in ("initial", "coverage", "repair"):
            with self.subTest(mode=mode):
                self.responses["tester"] = sources
                count = len(self.invocations)
                self.assertEqual(controller.generate_tests(approved, {}, allowed, {"mode": mode}), sources)
                self.assertEqual(len(self.invocations), count + 1)
                self.responses["tester"] = {"files": sources}
                self.assertEqual(controller.generate_tests(approved, {}, allowed, {"mode": mode}), sources)
        self.assertFalse(self.api.pushes)

    def test_bare_file_map_never_bypasses_schema_scope_or_test_content_checks(self):
        approved = self.approved_pull()
        controller = self.controller()
        for reply in ({}, {TEST: ORIGINAL, APPLICATION: ORIGINAL}, {APPLICATION: ORIGINAL},
                      {TEST: ORIGINAL, "files": {TEST: ORIGINAL}}, {TEST: ORIGINAL, "metadata": "extra"},
                      {TEST: [ORIGINAL]}, {TEST: ""}, {TEST: "no newline"}, {TEST: "CR\r\n"},
                      {TEST: "test.skip('disabled', () => {});\n"}, {TEST: "a" * control.TEST_FILE_BYTES + "\n"},
                      {"files": {TEST: ORIGINAL}, "metadata": "extra"}):
            with self.subTest(kind=type(reply).__name__, keys=len(reply)):
                self.responses["tester"] = reply
                with self.assertRaises(control.AgentFailure):
                    controller.generate_tests(approved, {}, {TEST}, {"mode": "initial"})
        self.assertFalse(self.api.pushes)

    def test_refresh_adds_only_unchanged_inherited_independent_tests_with_pm_approval(self):
        original = self.approved_pull()
        controller = self.controller()
        path = "backend/src/test/java/org/c20/echo/independent/InheritedTest.java"
        self.api.trees[BASE][path] = ORIGINAL
        self.api.trees[HEAD][path] = ORIGINAL
        controller.policy = "inherited-scope-policy"
        command = f"/echo refresh-plan {original['hash']} {HEAD}\n```json\n" + json.dumps({"inherited_test_paths": [path]}) + "\n```"
        self.api.comment(7, PM, command)
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        refreshed = [entry["value"] for _, entry in events if entry["kind"] == "plan"][-1]
        plan = refreshed["plan"]
        self.assertEqual(plan["independent_scope"], [*original["plan"]["independent_scope"], path])
        for field in ("scope", "references", "cases", "acceptance", "implementation", "incremental_checks"):
            self.assertEqual(plan[field], original["plan"][field])
        self.assertEqual(plan["verification_amendment"], original["hash"])
        self.assertEqual(plan["resume_head"], HEAD)
        self.assertIn({"name": "stage:awaiting-approval"}, self.api.issue["labels"])
        self.assertFalse(self.api.pushes)
        self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        self.assertEqual([entry["value"]["hash"] for _, entry in events if entry["kind"] == "approval"][-1], refreshed["hash"])
        self.assertFalse(self.api.pushes)
        self.api.add_ci({"inherited-regression": case("error", path)}, green=False)
        self.responses["triage"] = {"failures": [{"id": "inherited-regression", "kind": "TEST_DEFECT",
            "confidence": "HIGH", "files": [path], "reference": SPEC, "evidence": "The fixture needs adaptation."}]}
        self.api.comment(7, PM, f"/echo recover-tests {refreshed['hash']} {HEAD} current\n```json\n"
                         + json.dumps({"files": {path: REPAIRED}}) + "\n```")
        with tempfile.TemporaryDirectory() as output:
            preview = Path(output) / "proposal.json"
            controller.reconcile(7, preview=preview)
            proposal = json.loads(preview.read_text(encoding="utf-8"))
        self.assertEqual(proposal.get("kind", "repair"), "repair")
        self.assertEqual(proposal["files"], {path: REPAIRED})
        self.assertEqual(proposal["targets"], ["inherited-regression"])
        self.assertIn("human_recovery", proposal)
        self.assertNotIn("tester", self.invocations)
        self.assertFalse(self.api.pushes)

    def test_refresh_rejects_non_pm_or_changed_or_new_inherited_test_paths(self):
        original = self.approved_pull()
        controller = self.controller()
        path = "backend/src/test/java/org/c20/echo/independent/InheritedTest.java"
        self.api.trees[BASE][path] = ORIGINAL
        self.api.trees[HEAD][path] = ORIGINAL
        controller.policy = "inherited-scope-policy"
        for actor, paths, changed, expected in (
                (TM, [path], False, "configured PM"),
                (PM, [path], True, "unchanged regular files"),
                (PM, [path.replace("Inherited", "Missing")], False, "unchanged regular files"),
                (PM, [TEST], False, "new exact test paths"),
                (PM, [APPLICATION], False, "different authority")):
            with self.subTest(actor=actor, paths=paths, changed=changed):
                self.api.trees[HEAD][path] = REPAIRED if changed else ORIGINAL
                command = f"/echo refresh-plan {original['hash']} {HEAD}\n```json\n" + json.dumps({"inherited_test_paths": paths}) + "\n```"
                comment = self.api.comment(7, actor, command)
                with self.assertRaisesRegex(control.Invalid, expected):
                    controller.reconcile(7)
                self.api.comments[7].remove(comment)
        self.assertFalse(self.api.pushes)

    def test_initial_tester_exhaustion_resumes_after_exact_policy_refresh_with_frozen_oracles(self):
        original = self.approved_pull()
        controller = self.controller()
        cases = {"implementation-case": case("pass", APPLICATION, ())}
        self.api.add_ci(cases)
        self.responses["tester"] = {}
        with self.assertRaisesRegex(control.AgentFailure, "response-schema"):
            controller.reconcile(7)
        original_head = self.api.pull["head"]["sha"]
        events = controller.records(7, controller.comments(7))
        prior_oracle = next(entry["value"]["oracle"] for _, entry in events if entry["kind"] == "test-oracles")

        def timeout(role, retrieved, material, files=None, manifest=None):
            if role == "tester" and material["mode"] == "initial":
                raise control.AgentFailure(role, "initial", "timeout", "Request timed out", True)
            return self.reply(role, retrieved, material, files, manifest)

        with patch("control.invoke", side_effect=timeout):
            with self.assertRaisesRegex(control.AgentFailure, "timeout"):
                controller.reconcile(7)
        self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])
        self.assertFalse(self.api.pushes)
        controller.policy = "fixed-tester-file-contract"
        command = f"/echo refresh-plan {original['hash']} {original_head}"
        self.api.comment(7, "visitor", command)
        controller.reconcile(7)
        self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])
        self.api.comment(7, PM, command)
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        refreshed = [entry["value"] for _, entry in events if entry["kind"] == "plan"][-1]
        self.assertEqual(refreshed["plan"]["continued_from"], original["hash"])
        self.assertEqual(refreshed["plan"]["resume_head"], original_head)
        self.assertEqual(refreshed["plan"]["scope"], original["plan"]["scope"])
        self.assertEqual(refreshed["plan"]["independent_scope"], original["plan"]["independent_scope"])
        self.assertTrue(controller.policy_only_refresh(refreshed, events, original["hash"]))
        self.api.set_base("6" * 40)
        self.api.add_ci(cases)
        self.responses["tester"] = {TEST: ORIGINAL}
        controller.reconcile(7)
        self.assertFalse(self.api.pushes)
        self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        oracles = [entry["value"]["oracle"] for _, entry in events if entry["kind"] == "test-oracles"]
        self.assertEqual(len(oracles), 2)
        self.assertEqual(oracles[-1]["oracles"], prior_oracle["oracles"])
        self.assertNotEqual(oracles[-1]["sha256"], prior_oracle["sha256"])
        attempts = [entry["value"] for _, entry in events if entry["kind"] == "agent-attempt"
                    and entry["value"]["role"] == "initial-tester"]
        self.assertEqual(len(attempts), 3)
        self.assertEqual(attempts[0]["key"], attempts[1]["key"])
        self.assertNotEqual(attempts[1]["key"], attempts[2]["key"])
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertEqual(self.api.trees[self.api.pull["head"]["sha"]][APPLICATION], self.api.trees[original_head][APPLICATION])

    def test_framed_protocol_refresh_after_transport_failure_preserves_frozen_oracle_and_scope(self):
        from agent import framed_test_files
        from model import TEST_FILE_PROTOCOL
        original = self.approved_pull()
        controller = self.controller()
        cases = {"implementation-case": case("pass", APPLICATION, ())}
        self.api.add_ci(cases)
        seen = []

        def failed_transport(role, retrieved, material, files=None, manifest=None):
            if role == "tester" and material["mode"] == "initial":
                seen.append(material)
                raise control.AgentFailure(role, "initial", "response-transport",
                                           "Expected one JSON object with no trailing content", True)
            return self.reply(role, retrieved, material, files, manifest)

        with patch("control.invoke", side_effect=failed_transport):
            with self.assertRaisesRegex(control.AgentFailure, "response-transport"):
                controller.reconcile(7)
        self.assertEqual(len(seen), 2)  # two invocations, only one logical attempt
        self.assertIn({"name": "stage:test"}, self.api.issue["labels"])
        self.assertFalse(self.api.pushes)
        original_head = self.api.pull["head"]["sha"]
        events = controller.records(7, controller.comments(7))
        prior_oracle = next(entry["value"]["oracle"] for _, entry in events if entry["kind"] == "test-oracles")
        controller.policy = "framed-tester-file-contract"
        self.api.comment(7, PM, f"/echo refresh-plan {original['hash']} {original_head}")
        controller.reconcile(7)
        refreshed = [entry["value"] for _, entry in controller.records(7, controller.comments(7))
                     if entry["kind"] == "plan"][-1]
        self.assertTrue(controller.policy_only_refresh(refreshed, events, original["hash"]))
        self.api.set_base("6" * 40)
        self.api.add_ci(cases)
        controller.reconcile(7)
        self.assertFalse(self.api.pushes)  # new exact approval is mandatory
        self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")

        def framed_reply(role, retrieved, material, files=None, manifest=None):
            if role == "tester" and material["mode"] == "initial":
                self.assertEqual(material["allowed_files"], [TEST])
                self.assertEqual(material["oracle"]["oracles"], prior_oracle["oracles"])
                self.assertNotEqual(material["oracle"]["sha256"], prior_oracle["sha256"])
                return framed_test_files(f"{TEST_FILE_PROTOCOL}\nECHO-FILE {TEST}\n{ORIGINAL}ECHO-END-FILE\nECHO-END", {TEST})
            return self.reply(role, retrieved, material, files, manifest)

        with patch("control.invoke", side_effect=framed_reply):
            controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        attempts = [entry["value"] for _, entry in events if entry["kind"] == "agent-attempt"
                    and entry["value"]["role"] == "initial-tester"]
        self.assertEqual(len(attempts), 2)
        self.assertNotEqual(attempts[0]["key"], attempts[1]["key"])
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertEqual(self.api.trees[self.api.pull["head"]["sha"]][TEST], ORIGINAL)
        self.assertEqual(self.api.trees[self.api.pull["head"]["sha"]][APPLICATION], self.api.trees[original_head][APPLICATION])

    def test_triage_and_repair_schema_corrections_preserve_single_logical_attempts(self):
        self.seeded_tests()
        self.api.add_ci({"f1": case("failure")}, green=False)
        self.diagnosis(("f1", "TEST_DEFECT"))
        self.responses["tester"] = {"files": {TEST: REPAIRED}}
        seen = {"triage": [], "tester": []}

        def reply(role, retrieved, material, files=None, manifest=None):
            value = self.reply(role, retrieved, material, files, manifest)
            if role in seen and material.get("mode") != "oracle":
                seen[role].append(material)
                if len(seen[role]) == 1:
                    return {**value, "route": "HUMAN_REVIEW"} if role == "triage" else {}
            return value

        controller = self.controller()
        with tempfile.TemporaryDirectory() as output, patch("control.invoke", side_effect=reply):
            target = Path(output) / "proposal.json"
            controller.reconcile(7, preview=target)
            proposal = json.loads(target.read_text(encoding="utf-8"))
        for role, tasks in seen.items():
            self.assertEqual(len(tasks), 2, role)
            self.assertEqual({k: v for k, v in tasks[0].items() if k != "correction"},
                             {k: v for k, v in tasks[1].items() if k != "correction"})
        self.assertIn("unexpected fields: route", seen["triage"][1]["correction"])
        self.assertIn("missing required fields: files", seen["tester"][1]["correction"])
        events = controller.records(7, controller.comments(7))
        attempts = [entry["value"]["role"] for _, entry in events if entry["kind"] == "agent-attempt"]
        self.assertEqual(attempts.count("triage"), 1)
        self.assertEqual(attempts.count("repair-tester"), 1)
        self.assertEqual(proposal["oracle"], seen["tester"][0]["oracle"]["sha256"])
        self.assertEqual(proposal["files"], {TEST: REPAIRED})
        self.assertEqual(len(self.api.pushes), 1)  # Only the initial publication, replay not audited yet.

    def test_planner_rejects_controller_metadata_then_accepts_exact_envelope(self):
        from model import PLAN_READY_FIELDS

        frozen = self.propose()["plan"]
        expected = {field: frozen[field] for field in PLAN_READY_FIELDS}
        issue = self.api.get("issues/7")
        attempts = []

        def reply(role, text, task, manifest):
            attempts.append(task)
            return {**expected, "snapshot": {"policy": "untrusted"}, "dependencies": []} if len(attempts) == 1 else expected

        controller = self.controller()
        current = controller.plan_context(issue)
        with patch("control.invoke", side_effect=reply):
            accepted = controller.propose(issue, current)
        self.assertEqual(accepted["snapshot"], current)
        self.assertEqual(accepted["scope"], expected["scope"])
        self.assertEqual(accepted["cases"], expected["cases"])
        self.assertEqual(len(attempts), 2)
        self.assertIn("unexpected fields: dependencies, snapshot", attempts[1]["correction"])
        self.assertEqual({k: v for k, v in attempts[0].items() if k != "correction"},
                         {k: v for k, v in attempts[1].items() if k != "correction"})

    def test_ci_and_branch_update_follow_live_main_with_stale_pr_base_metadata(self):
        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        controller = self.controller()
        newer = "6" * 40
        self.api.main_sha = newer
        self.api.comparison = "diverged"
        self.assertIsNone(controller.ci(self.api.pull))
        controller.reconcile(7)
        self.assertEqual(self.api.updates, [{"expected_head_sha": self.api.pull["head"]["sha"]}])
        self.api.set_base(newer)
        self.api.pull["base"]["sha"] = BASE
        self.api.add_ci({"acceptance": case("pass")})
        result = controller.ci(self.api.pull)
        self.assertEqual(result["base"], newer)
        self.api.main_sha = "7" * 40
        self.assertIsNone(controller.ci(self.api.pull))

    def combined_ci(self, failure_path=TEST, technical_path=TEST, status="failure"):
        previous = {"passing": case("pass", APPLICATION, ()),
                    "f1": {**case(status, failure_path), "details": "assertion mismatch"}}
        self.api.add_ci(previous, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "lint": 1, "types": 2},
            "check_failures": {"lint": "LINT", "types": "TYPE_CHECK"},
            "technical": {"lint": {"files": [technical_path], "rules": ["example-rule"]},
                          "types": {"files": [technical_path], "codes": ["TS2352"]}},
        })
        return previous

    def test_combined_test_only_failures_triage_replay_and_audit_before_publication(self):
        self.seeded_tests()
        previous = self.combined_ci()
        self.diagnosis(("f1", "TEST_DEFECT"))
        self.responses["tester"] = {"files": {TEST: REPAIRED}}
        self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Preserved the oracle."}
        def inspect_task(role, retrieved, material, files=None, manifest=None):
            if role in {"triage", "tester"}:
                self.assertEqual(material["technical_diagnostics"]["types"]["codes"], ["TS2352"])
                self.assertEqual(set(material["failed_executions"]), {"f1"})
            if role == "test-repair-auditor":
                self.assertEqual({x["id"] for x in material["diagnosis"]["technical_findings_before"]}, {"check:lint", "check:types"})
                self.assertEqual([x["id"] for x in material["diagnosis"]["triage_findings_before"]], ["f1"])
            return self.reply(role, retrieved, material, files, manifest)
        with tempfile.TemporaryDirectory() as output, patch("control.invoke", side_effect=inspect_task):
            folder = Path(output)
            self.controller().reconcile(7, preview=folder / "proposal.json")
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            self.assertFalse(proposal["technical"])
            self.assertEqual(proposal["targets"], ["check:lint", "check:types", "f1"])
            self.assertEqual(len(self.api.pushes), 1)
            after = {"schema": 1, "green": True, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                     "run_id": "50", "attempt": "1", "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0),
                     "cases": {**previous, "f1": {**previous["f1"], "status": "pass", "details": ""}}}
            bad = deepcopy(after)
            bad["cases"]["f1"]["tcs"] = []
            (folder / "evidence.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(control.Invalid, "changed prior execution"):
                self.controller().reconcile(7, result=folder)
            self.assertNotIn("test-repair-auditor", self.invocations)
            self.assertEqual(len(self.api.pushes), 1)
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            self.controller().reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)
        self.assertFalse(self.api.comments[8])

    def prepare_combined_replay_for_ci_rerun(self, folder):
        self.seeded_tests()
        previous = self.combined_ci()
        self.diagnosis(("f1", "TEST_DEFECT"))
        self.responses["tester"] = {"files": {TEST: REPAIRED}}
        self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC],
                                                  "evidence": "Preserved the oracle."}
        controller = self.controller()
        controller.reconcile(7, preview=folder / "proposal.json")
        proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
        after = {"schema": 1, "green": True, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                 "run_id": "50", "attempt": "1", "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0),
                 "cases": {**previous, "f1": {**previous["f1"], "status": "pass", "details": ""}}}
        (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
        return controller, proposal, after

    def test_equivalent_candidate_ci_rerun_can_publish_the_original_signed_replay(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller, proposal, after = self.prepare_combined_replay_for_ci_rerun(folder)
            self.combined_ci()
            controller.reconcile(7, result=folder)
        entries = controller.records(7, controller.comments(7))
        audit = next(entry["value"] for _, entry in entries if entry["kind"] == "audit")
        self.assertEqual(audit["key"], proposal["key"])
        self.assertEqual(audit["proposal"], control.digest(proposal))
        self.assertEqual(audit["replay"]["evidence_sha256"], control.digest(after))
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)

    def test_equivalent_candidate_ci_rerun_can_resume_an_interrupted_replay_publication(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller, proposal, after = self.prepare_combined_replay_for_ci_rerun(folder)
            self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
            self.api.audit_jobs[(50, 1)] = "cancelled"
            self.combined_ci()
            controller.reconcile(7, preview=folder / "unused.json")
            self.assertFalse((folder / "unused.json").exists())
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)

    def test_candidate_ci_rerun_with_changed_diagnostics_cannot_reuse_original_replay(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller, _, _ = self.prepare_combined_replay_for_ci_rerun(folder)
            self.combined_ci()
            run = self.api.runs[0]["id"]
            self.api.artifacts[run, f"echo-ci-{run}-1"]["technical"]["types"]["codes"] = ["TS7016"]
            with self.assertRaisesRegex(control.Invalid, "Repair preview was invalidated"):
                controller.reconcile(7, result=folder)
        self.assertNotIn("test-repair-auditor", self.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_later_ci_changes_during_audit_prevent_publication(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller, _, _ = self.prepare_combined_replay_for_ci_rerun(folder)

            def audit_with_concurrent_ci(role, *args, **kwargs):
                if role == "test-repair-auditor":
                    self.combined_ci()
                    run = self.api.runs[0]["id"]
                    self.api.artifacts[run, f"echo-ci-{run}-1"]["technical"]["types"]["codes"] = ["TS7016"]
                return self.reply(role, *args, **kwargs)

            with patch("control.invoke", side_effect=audit_with_concurrent_ci):
                controller.reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 1)
        head = self.api.pull["head"]["sha"]
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")

    def test_preview_equivalence_requires_exact_candidate_and_legacy_keys(self):
        ci = {"sha": "f" * 40, "head": "a" * 40, "base": "b" * 40, "tree": "c" * 40, "id": 80, "attempt": 1}
        pull, approved = {"number": 8}, {"hash": "d" * 64}
        receipt = {"pr": 8, "head": ci["head"], "key": "e" * 64, "plan": approved["hash"]}
        legacy = dict(receipt)
        receipt["baseline_evidence_sha256"] = control.replay_baseline_hash(ci)
        refreshed = {**ci, "id": 81, "attempt": 2}
        self.assertTrue(control.Controller.matches_preview(receipt, pull, approved, refreshed, "other"))
        for field in ("sha", "head", "base", "tree"):
            with self.subTest(field=field):
                self.assertFalse(control.Controller.matches_preview(receipt, pull, approved,
                                                                    {**refreshed, field: "0" * 40}, "other"))
        self.assertFalse(control.Controller.matches_preview(receipt, {"number": 9}, approved, refreshed, "other"))
        self.assertFalse(control.Controller.matches_preview(receipt, pull, {"hash": "0" * 64}, refreshed, "other"))
        self.assertFalse(control.Controller.matches_preview(legacy, pull, approved, refreshed, "other"))
        self.assertTrue(control.Controller.matches_preview(legacy, pull, approved, ci, legacy["key"]))

    def test_combined_repair_continues_from_authenticated_partial_replay(self):
        self.seeded_tests()
        prior_invocations = self.invocations.count("tester")
        previous = self.combined_ci()
        self.diagnosis(("f1", "TEST_DEFECT"))
        first_patch = "test('example', async () => { const typed = true; });\n"
        self.responses["tester"] = {"files": {TEST: first_patch}}
        self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Preserved the oracle."}
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller = self.controller()
            controller.reconcile(7, preview=folder / "proposal.json")
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            after = {"schema": 1, "green": False, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                     "run_id": "50", "attempt": "1", "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "types": 2},
                     "check_failures": {"types": "TYPE_CHECK"}, "technical": {"types": {"files": [TEST], "codes": ["TS2352"]}},
                     "cases": {**previous, "f1": {**previous["f1"], "status": "pass", "details": ""}}}
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            self.api.replay_jobs[(50, 1)] = "failure"
            self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
            controller.reconcile(7, result=folder)
            self.assertIn({"name": "stage:test"}, self.api.issue["labels"])
            self.assertEqual(len(self.api.pushes), 1)
            rejection = next(event["value"] for _, event in controller.records(7, controller.comments(7))
                             if event["kind"] == "replay-rejection")
            self.assertEqual(rejection["evidence_sha256"], control.digest(after))

            def inspect_task(role, retrieved, material, files=None, manifest=None):
                if role == "tester":
                    self.assertEqual(files[TEST], first_patch)
                    self.assertEqual(material["failed_executions"], {})
                    self.assertEqual(material["test_results"], after["cases"])
                    self.assertEqual(material["check_exit_codes"]["lint"], 0)
                    self.assertEqual([item["id"] for item in material["targets"]], ["check:types"])
                    self.assertEqual(material["technical_diagnostics"]["types"]["codes"], ["TS2352"])
                    self.assertEqual(material["replay_feedback"]["proposal_sha256"], control.digest(proposal))
                return self.reply(role, retrieved, material, files, manifest)

            self.responses["tester"] = {"files": {TEST: REPAIRED}}
            self.api.control_runs.add(51)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "51"}), patch("control.invoke", side_effect=inspect_task):
                controller = self.controller()
                controller.reconcile(7, preview=folder / "second.json")
                self.assertEqual(len(self.api.pushes), 1)
                second = json.loads((folder / "second.json").read_text(encoding="utf-8"))
                self.assertEqual(second["targets"], proposal["targets"])
                self.assertEqual(second["oracle"], proposal["oracle"])
                self.assertEqual(second["files"], {TEST: REPAIRED})
                self.assertEqual(second["replay_feedback"]["evidence_sha256"], control.digest(after))
                controller.reconcile(7, preview=folder / "duplicate.json")
                self.assertFalse((folder / "duplicate.json").exists())
                result = {**after, "run_id": "51", "green": True,
                          "checks": dict.fromkeys(after["checks"], 0), "check_failures": {}, "technical": {}}
                (folder / "proposal.json").write_text(json.dumps(second), encoding="utf-8")
                (folder / "evidence.json").write_text(json.dumps(result), encoding="utf-8")
                controller.reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertEqual(self.invocations.count("tester") - prior_invocations, 2)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)

    def test_exhausted_automatic_replays_allow_repeated_human_recovery_after_policy_refresh(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            controller, first, green = self.prepare_combined_replay_for_ci_rerun(folder)
            old = next(entry['value'] for _, entry in controller.records(7, controller.comments(7))
                       if entry['kind'] == 'approval')
            old_head = self.api.pull['head']['sha']
            broken = {**green, 'green': False, 'checks': {**green['checks'], 'types': 2},
                      'check_failures': {'types': 'TYPE_CHECK'},
                      'technical': {'types': {'files': [TEST], 'codes': ['TS2352']}}}
            self.api.replay_jobs[(50, 1)] = 'failure'
            self.api.artifacts[50, 'echo-result-7-1'] = {'proposal.json': first, 'evidence.json': broken}
            (folder / 'evidence.json').write_text(json.dumps(broken), encoding='utf-8')
            controller.reconcile(7, result=folder)
            self.responses['tester'] = {'files': {TEST: REPAIRED.replace('expect(1)', 'expect(Number(1))')}}
            self.api.control_runs.add(51)
            controller.run_id = 51
            second_path = folder / 'second' / 'proposal.json'
            controller.reconcile(7, preview=second_path)
            second = json.loads(second_path.read_text(encoding='utf-8'))
            second_failure = {**broken, 'run_id': '51'}
            self.api.replay_jobs[(51, 1)] = 'failure'
            self.api.artifacts[51, 'echo-result-7-1'] = {'proposal.json': second, 'evidence.json': second_failure}
            (second_path.parent / 'evidence.json').write_text(json.dumps(second_failure), encoding='utf-8')
            with self.assertRaises(control.OperationBlocked):
                controller.reconcile(7, result=second_path.parent)
            entries = controller.records(7, controller.comments(7))
            self.assertEqual(sum(controller.charges_test_preview(e, 8) for _, e in entries), 2)
            automatic = self.invocations.count('tester')
            controller.policy = 'human-recovery-policy'
            self.api.comment(7, PM, f"/echo refresh-plan {old['hash']} {old_head}")
            controller.reconcile(7)
            refreshed = [e['value'] for _, e in controller.records(7, controller.comments(7)) if e['kind'] == 'plan'][-1]
            self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
            self.api.set_base('6' * 40)
            controller.reconcile(7)
            rebased = object_id(old_head, 'base refresh')
            self.api.parents[rebased] = old_head
            self.api.trees[rebased] = deepcopy(self.api.trees[old_head])
            self.api.pull['head']['sha'] = rebased
            self.api.set_base('6' * 40)
            self.combined_ci()
            self.api.control_runs.add(52)
            controller.run_id = 52
            command = f"/echo recover-tests {refreshed['hash']} {rebased} 51:1"
            replacement = REPAIRED.replace('toBe(1)', 'toEqual(1)')
            payload = {'files': {TEST: replacement}, 'previous_proposal': second}
            body = f"{command}\n```json\n{json.dumps(payload)}\n```"
            self.api.comment(7, 'reader', body)
            self.api.comment(7, TM, body, updated='edited')
            controller.reconcile(7, preview=folder / 'unauthorized.json')
            self.assertFalse((folder / 'unauthorized.json').exists())
            self.assertIn('budget exhausted', self.api.statuses[rebased][0]['description'])
            self.api.comment(7, TM, body)
            self.api.control_attempts[(51, 1)] = 'in_progress'
            controller.reconcile(7, preview=folder / 'overlap.json')
            self.assertFalse((folder / 'overlap.json').exists())
            self.api.control_attempts[(51, 1)] = 'completed'
            third = folder / 'third' / 'proposal.json'
            controller.reconcile(7, preview=third)
            human = json.loads(third.read_text(encoding='utf-8'))
            self.assertEqual(human['files'], {TEST: replacement})
            self.assertEqual(human['head'], rebased)
            self.assertEqual(human['recovery']['prior_proposal'], control.digest(second))
            self.assertNotEqual(human['oracle'], second['oracle'])
            self.assertEqual(self.invocations.count('tester'), automatic)
            controller.reconcile(7, preview=folder / 'duplicate.json')
            self.assertFalse((folder / 'duplicate.json').exists())
            third_failure = {**broken, 'sha': human['tested'], 'base': human['base'], 'head': rebased, 'run_id': '52'}
            self.api.replay_jobs[(52, 1)] = 'failure'
            self.api.artifacts[52, 'echo-result-7-1'] = {'proposal.json': human, 'evidence.json': third_failure}
            (third.parent / 'evidence.json').write_text(json.dumps(third_failure), encoding='utf-8')
            with self.assertRaises(control.OperationBlocked):
                controller.reconcile(7, result=third.parent)
            self.api.control_runs.add(53)
            controller.run_id = 53
            controller.reconcile(7, preview=folder / 'without-fresh-command.json')
            self.assertFalse((folder / 'without-fresh-command.json').exists())
            # A second human request is independent of the exhausted two automatic slots.
            payload = {'files': {TEST: REPAIRED}, 'previous_proposal': human}
            self.api.comment(7, PM, f"/echo recover-tests {refreshed['hash']} {rebased} 52:1\n```json\n{json.dumps(payload)}\n```")
            fourth = folder / 'fourth' / 'proposal.json'
            controller.reconcile(7, preview=fourth)
            final = json.loads(fourth.read_text(encoding='utf-8'))
            self.assertEqual(final['oracle'], human['oracle'])
            self.assertEqual(self.invocations.count('tester'), automatic)
            entries = controller.records(7, controller.comments(7))
            self.assertEqual(sum(controller.charges_test_preview(e, 8) for _, e in entries), 2)
            self.assertEqual(sum(e['kind'] == 'preview' and bool(e['value'].get('human_recovery_comment')) for _, e in entries), 2)
            self.assertEqual(len(self.api.pushes), 1)
            replay = {**green, 'sha': final['tested'], 'base': final['base'], 'head': rebased, 'run_id': '53'}
            (fourth.parent / 'evidence.json').write_text(json.dumps(replay), encoding='utf-8')
            controller.reconcile(7, result=fourth.parent)
            self.assertEqual(self.invocations.count('test-repair-auditor'), 1)
            self.assertEqual(len(self.api.pushes), 2)
            self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)
            self.assertEqual(self.api.trees[self.api.pushes[-1]][APPLICATION], self.api.trees[rebased][APPLICATION])
            self.assertEqual(self.api.ready_calls, 0)  # Fresh published-candidate CI is still mandatory.

    def test_human_implementation_after_exhausted_budget_and_failed_session(self):
        approved = self.seeded_tests()
        controller = self.controller()
        head = self.api.pull['head']['sha']
        for i in range(2):
            controller.record(7, 'fix', {'pr': 8, 'head': object_id(i), 'key': control.digest(i),
                                         'plan': approved['hash'], 'sessions': []}, 'Automatic implementation attempt')
        self.api.sessions[0].update(state='failed', task_state='failed')
        self.api.add_ci({'f1': case('failure')}, green=False)
        self.diagnosis(('f1', 'IMPLEMENTATION_DEFECT'))
        command = f"/echo resume-implementation {approved['hash']} {head}"
        self.api.comment(7, 'reader', command)
        self.api.comment(7, TM, command, updated='edited')
        with self.assertRaisesRegex(control.OperationBlocked, 'Cloud Agent did not complete'):
            controller.reconcile(7)
        self.api.comment(7, TM, command)
        self.api.sessions[0].update(state='in_progress', task_state='in_progress')
        controller.reconcile(7)
        self.assertFalse(any(e['kind'] == 'human-implementation' for _, e in controller.records(7, controller.comments(7))))
        self.api.sessions[0].update(state='failed', task_state='failed')
        with self.assertRaisesRegex(control.OperationBlocked, 'Human implementation recovery active'):
            controller.reconcile(7)
        self.assertEqual(len(self.api.comments[8]), 0)
        fixed = object_id(head, 'human commit')
        self.api.parents[fixed] = head
        self.api.trees[fixed] = {**self.api.trees[head], APPLICATION: 'export const example = 2;\n'}
        self.api.pull['head']['sha'] = fixed
        self.api.set_base(BASE)
        self.api.add_ci({'acceptance': case('pass')})
        self.review('PASS')
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.invocations.count('reviewer'), 1)
        self.assertEqual(len(self.api.comments[8]), 0)
        entries = controller.records(7, controller.comments(7))
        self.assertEqual(sum(e['kind'] == 'fix' for _, e in entries), 2)
        owners = [e['value'] for _, e in entries if e['kind'] == 'human-implementation']
        self.assertEqual(len(owners), 1)
        self.assertEqual(owners[0]['actor'], TM)
        self.assertEqual(owners[0]['head'], head)
        self.assertEqual(self.api.trees[fixed][TEST], ORIGINAL)

    def test_human_implementation_does_not_authorize_independent_or_out_of_scope_changes(self):
        approved = self.seeded_tests()
        controller = self.controller()
        head = self.api.pull['head']['sha']
        self.api.comment(7, TM, f"/echo resume-implementation {approved['hash']} {head}")
        self.api.add_ci({'acceptance': case('pass')})
        self.review('PASS')
        controller.reconcile(7)
        self.api.pull['draft'] = True
        for path, content in ((TEST, REPAIRED), ('frontend/src/outside.ts', 'export const x = 1;\n')):
            with self.subTest(path=path):
                changed = object_id(head, path)
                self.api.trees[changed] = {**self.api.trees[head], path: content}
                self.api.parents[changed] = head
                self.api.pull['head']['sha'] = changed
                self.api.set_base(BASE)
                self.api.add_ci({'acceptance': case('pass')})
                with self.assertRaises(control.Invalid):
                    controller.reconcile(7)
                self.assertEqual(len(self.api.pushes), 1)
                self.assertEqual(self.api.ready_calls, 1)

    def test_initial_tester_exhaustion_can_be_recovered_by_human_additive_replay(self):
        approved = self.approved_pull()
        before = {'implementation': case('pass', APPLICATION, ())}
        self.api.add_ci(before)
        self.responses['tester'] = {}
        for _ in range(2):
            with self.assertRaises(control.AgentFailure):
                self.controller().reconcile(7)
        automatic = self.invocations.count('tester')
        payload = {'files': {TEST: ORIGINAL}}
        self.api.comment(7, TM, f"/echo recover-tests {approved['hash']} {HEAD} current\n```json\n{json.dumps(payload)}\n```")
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            controller = self.controller()
            controller.reconcile(7, preview=folder / 'proposal.json')
            proposal = json.loads((folder / 'proposal.json').read_text(encoding='utf-8'))
            self.assertEqual(proposal['kind'], 'coverage')
            self.assertEqual(proposal['new_files'], [TEST])
            self.assertEqual(proposal['human_recovery']['actor'], TM)
            self.assertEqual(len(self.api.pushes), 0)
            after = {'schema': 1, 'green': True, 'sha': proposal['tested'], 'base': proposal['base'], 'head': HEAD,
                     'run_id': '50', 'attempt': '1', 'checks': dict.fromkeys(control.QUALITY | {'jest'}, 0),
                     'cases': {**before, 'independent': case('pass')}}
            (folder / 'evidence.json').write_text(json.dumps(after), encoding='utf-8')
            self.responses['test-repair-auditor'] = {'verdict': 'PASS', 'references': [SPEC], 'evidence': 'Independent check added.'}
            controller.reconcile(7, result=folder)
            self.assertEqual(len(self.api.pushes), 1)
            self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], ORIGINAL)
            self.assertEqual(self.invocations.count('tester'), automatic)
            self.assertEqual(self.invocations.count('test-repair-auditor'), 1)
            entries = controller.records(7, controller.comments(7))
            self.assertEqual(sum(controller.charges_test_preview(e, 8) for _, e in entries), 0)

    def test_human_triage_is_available_without_a_valid_agent_decision(self):
        approved = self.seeded_tests()
        self.combined_ci()
        self.responses['triage'] = {}
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            controller = self.controller()
            with self.assertRaises(control.AgentFailure):
                controller.reconcile(7, preview=folder / 'failed.json')
            ci = controller.ci(self.api.pull)
            key = control.candidate_key(self.api.pull, approved['hash'], controller.policy, ci)
            self.confirm_case_diagnosis(key, actor=TM)
            data = {'files': {TEST: REPAIRED}}
            self.api.comment(7, TM, f"/echo recover-tests {approved['hash']} {ci['head']} current\n```json\n{json.dumps(data)}\n```")
            before = list(self.invocations)
            controller.reconcile(7, preview=folder / 'proposal.json')
            proposal = json.loads((folder / 'proposal.json').read_text(encoding='utf-8'))
            self.assertEqual(proposal['targets'], ['check:lint', 'check:types', 'f1'])
            self.assertEqual(self.invocations, before)
            self.assertEqual(len(self.api.pushes), 1)
            self.assertEqual(proposal['human_recovery']['actor'], TM)

    def test_combined_green_replay_can_use_existing_independent_human_audit(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            controller, proposal, after = self.prepare_combined_replay_for_ci_rerun(folder)
            approved = next(e['value'] for _, e in controller.records(7, controller.comments(7)) if e['kind'] == 'approval')
            self.responses['test-repair-auditor'] = {}
            with self.assertRaises(control.AgentFailure):
                controller.reconcile(7, result=folder)
            self.api.artifacts[50, 'echo-result-7-1'] = {'proposal.json': proposal, 'evidence.json': after}
            self.api.audit_jobs[(50, 1)] = 'failure'
            self.api.permissions['independent-reviewer'] = 'write'
            command = f"/echo audit-replay {approved['hash']} {proposal['head']} 50:1 human"
            self.api.control_runs.update({51, 52})
            controller.run_id = 51
            self.api.comment(7, PM, f'{command} {PM}')
            with self.assertRaisesRegex(control.Invalid, 'independent repository maintainer'):
                controller.reconcile(7, preview=folder / 'self-audit.json')
            self.api.comment(7, PM, f'{command} independent-reviewer')
            new = folder / 'human' / 'proposal.json'
            controller.reconcile(7, preview=new)
            revised = json.loads(new.read_text(encoding='utf-8'))
            self.assertEqual(revised['files'], proposal['files'])
            self.assertEqual(revised['targets'], proposal['targets'])
            replay = {**after, 'run_id': '51'}
            (new.parent / 'evidence.json').write_text(json.dumps(replay), encoding='utf-8')
            self.api.artifacts[51, 'echo-result-7-1'] = {'proposal.json': revised, 'evidence.json': replay}
            controller.reconcile(7, result=new.parent)
            entries = controller.records(7, controller.comments(7))
            ready = next(e['value'] for _, e in entries if e['kind'] == 'human-audit-ready')
            self.assertEqual(len(self.api.pushes), 1)
            verdict = {'verdict': 'PASS', 'references': [SPEC], 'evidence': 'Original assertions and execution identities preserved.'}
            self.api.comment(7, 'independent-reviewer', f"{controller.human_audit_header(ready)}\n```json\n{json.dumps(verdict)}\n```")
            controller.run_id = 52
            controller.reconcile(7, preview=folder / 'accepted.json')
            self.assertEqual(len(self.api.pushes), 2)
            self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)
            self.assertEqual(sum(controller.charges_test_preview(e, 8) for _, e in controller.records(7, controller.comments(7))), 1)

    def test_type_check_continuation_rejects_unchecked_double_assertions(self):
        approved = self.seeded_tests()
        previous = {TEST: "const router = mock as Router;\n"}
        self.responses["tester"] = {"files": {TEST: "const router = mock as unknown as Router;\n"}}
        with self.assertRaisesRegex(control.AgentFailure, "unchecked double assertion"):
            self.controller().generate_tests(approved, {}, {TEST},
                {"mode": "repair", "targets": [{"category": "TYPE_CHECK"}]}, repair_files=previous)

    def test_retry_findings_require_real_progress_unchanged_oracles_and_owned_failures(self):
        self.api.add_pull()
        old = self.combined_ci()
        before = {"cases": old, "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "types": 2, "lint": 1}}
        cases = {**old, "f1": {**old["f1"], "status": "pass", "details": ""}}
        after = {"green": False, "cases": cases, "checks": {**before["checks"], "lint": 0},
                 "check_failures": {"types": "TYPE_CHECK"}, "technical": {"types": {"files": [TEST]}}}
        targets = [{"id": "check:types", "category": "TYPE_CHECK", "files": [TEST]},
                   {"id": "check:lint", "category": "LINT", "files": [TEST]},
                   {"id": "f1", "files": [TEST]}]
        self.assertEqual([x["id"] for x in control.repair_retry_findings(before, after, targets, {TEST})], ["check:types"])
        no_progress = {**after, "cases": cases, "checks": {**after["checks"], "lint": 1},
                       "check_failures": {"types": "TYPE_CHECK", "lint": "LINT"},
                       "technical": {**after["technical"], "lint": {"files": [TEST]}}}
        self.assertEqual(control.repair_retry_findings({**before, "cases": cases}, no_progress, targets[:2], {TEST}), [])
        missing_check = {key: value for key, value in after["checks"].items() if key != "lint"}
        for changed in (
            {**after, "checks": missing_check},
            {**after, "report_errors": {"frontend": "MISSING"}},
            {**after, "technical": {"types": {"files": [APPLICATION]}}},
            {**after, "cases": {"passing": cases["passing"]}},
            {**after, "cases": {**cases, "f1": {**cases["f1"], "tcs": []}}},
            {**after, "cases": {**cases, "new-failure": case("failure")}},
            {**after, "checks": {**after["checks"], "java": 1}, "check_failures": {"types": "TYPE_CHECK", "java": "COMPILATION"}},
        ):
            with self.subTest(changed=changed):
                self.assertEqual(control.repair_retry_findings(before, changed, targets, {TEST}), [])

    def test_combined_repair_after_policy_refresh_preserves_published_test_and_oracle(self):
        approval = self.seeded_tests()
        controller = self.controller()
        self.combined_ci()
        old_head = self.api.pull["head"]["sha"]
        with patch("control.combined_test_failures", return_value=False):
            controller.reconcile(7)
        self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])
        controller.policy = "combined-repair-policy"
        self.api.comment(7, PM, f"/echo refresh-plan {approval['hash']} {old_head}")
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        refreshed = [event["value"] for _, event in events if event["kind"] == "plan"][-1]
        self.assertTrue(controller.policy_only_refresh(refreshed, events, approval["hash"]))
        self.api.set_base("6" * 40)
        self.combined_ci()
        self.diagnosis(("f1", "TEST_DEFECT"))
        self.responses["tester"] = {"files": {TEST: REPAIRED}}
        self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller.reconcile(7, preview=folder / "proposal.json")
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
        events = controller.records(7, controller.comments(7))
        oracles = [event["value"]["oracle"] for _, event in events if event["kind"] == "test-oracles"]
        self.assertEqual(len(oracles), 2)
        self.assertEqual(oracles[-1]["oracles"], oracles[0]["oracles"])
        self.assertEqual(proposal["oracle"], oracles[-1]["sha256"])
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertEqual(self.invocations.count("tester"), 2)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertEqual(self.api.trees[self.api.pull["head"]["sha"]][TEST], ORIGINAL)

    def test_combined_failure_with_implementation_diagnosis_is_blocked(self):
        self.seeded_tests()
        self.combined_ci()
        self.diagnosis(("f1", "IMPLEMENTATION_DEFECT"))
        with tempfile.TemporaryDirectory() as output:
            proposal = Path(output) / "proposal.json"
            self.controller().reconcile(7, preview=proposal)
            self.assertFalse(proposal.exists())
        self.assertIn("triage", self.invocations)
        self.assertEqual(self.invocations.count("tester"), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertFalse(self.api.comments[8])
        self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])

    def test_combined_replay_requires_green_and_preserves_every_execution(self):
        before = {"cases": {"f1": case("failure"), "f2": case("pass", APPLICATION, ())}}
        after = {"green": True, "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0),
                 "cases": {"f1": case("pass"), "f2": case("pass", APPLICATION, ())}}
        self.assertEqual(control.combined_repair_progress(before, after, ["f1", "check:types"]),
                         ["check:types", "f1"])
        bad = deepcopy(after)
        bad["cases"].pop("f2")
        with self.assertRaises(control.Invalid):
            control.combined_repair_progress(before, bad, ["f1"])
        bad = deepcopy(after)
        bad["cases"]["f1"]["status"] = "failure"
        bad["green"] = False
        with self.assertRaises(control.Invalid):
            control.combined_repair_progress(before, bad, ["f1"])
        bad = deepcopy(after)
        bad["checks"]["types"] = 2
        with self.assertRaises(control.Invalid):
            control.combined_repair_progress(before, bad, ["f1"])

    def test_combined_admission_rejects_unowned_skipped_or_unattributed_evidence(self):
        owned = {TEST}
        quality = [{"id": "check:lint", "kind": "TEST_DEFECT", "category": "LINT", "files": [TEST]}]
        baseline = {"cases": {"f1": case("failure")}}
        self.assertTrue(control.combined_test_failures(baseline, quality, owned))
        for failed in (case("failure", APPLICATION), case("skipped")):
            self.assertFalse(control.combined_test_failures({"cases": {"f1": failed}}, quality, owned))
        self.assertFalse(control.combined_test_failures({**baseline, "report_errors": {"frontend": "MISSING"}}, quality, owned))
        self.assertFalse(control.combined_test_failures(baseline, [{**quality[0], "kind": "INCONCLUSIVE"}], owned))
        self.assertFalse(control.combined_test_failures(baseline, [{**quality[0], "files": [APPLICATION]}], owned))

    def test_combined_java_compilation_and_jest_failure_use_signed_replay(self):
        java = "backend/src/test/java/org/c20/echo/independent/FactoryTest.java"
        original_java = "class FactoryTest { int value = 0; }\n"
        repaired_java = "class FactoryTest { int value = 1; }\n"
        def plan_two(role, *args, **kwargs):
            response = self.reply(role, *args, **kwargs)
            if role == "planner":
                response["independent_scope"].append(java)
            return response
        with patch("control.invoke", side_effect=plan_two):
            self.approved_pull()
        self.api.add_ci({"frontend::passing": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL, java: original_java}}
        self.controller().reconcile(7)
        self.assertEqual(len(self.api.pushes), 1)
        prior = {"frontend::passing": case("pass", APPLICATION, ()),
                 "frontend::f1": {**case("failure"), "details": "assertion mismatch"}}
        self.api.add_ci(prior, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1, "types": 2, "jest": 1},
            "check_failures": {"java": "COMPILATION", "types": "TYPE_CHECK"},
            "technical": {"java": {"files": [java]}, "types": {"files": [TEST], "codes": ["TS2322"]}},
            "report_errors": {"backend-unit": "NOT_EXECUTED", "backend-integration": "NOT_EXECUTED"},
        })
        self.diagnosis(("frontend::f1", "TEST_DEFECT"))
        self.responses["tester"] = {"files": {TEST: REPAIRED, java: repaired_java}}
        self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Preserved the oracle."}
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller = self.controller()
            controller.reconcile(7, preview=folder / "proposal.json")
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            self.assertEqual(proposal["targets"], ["check:java", "check:types", "frontend::f1"])
            self.assertEqual(set(proposal["files"]), {TEST, java})
            self.assertEqual(len(self.api.pushes), 1)
            after = {"schema": 1, "green": True, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                     "run_id": "50", "attempt": "1", "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0),
                     "cases": {**prior, "frontend::f1": {**prior["frontend::f1"], "status": "pass", "details": ""},
                               "backend-unit::FactoryTest::method": case("pass", java, ()),
                               "backend-integration::BootstrapIT::method": case("pass", "backend/src/test/java/BootstrapIT.java", ())}}
            bad = deepcopy(after)
            del bad["cases"]["backend-integration::BootstrapIT::method"]
            (folder / "evidence.json").write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaisesRegex(control.Invalid, "previously unavailable suite"):
                controller.reconcile(7, result=folder)
            self.assertNotIn("test-repair-auditor", self.invocations)
            self.assertEqual(len(self.api.pushes), 1)
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            controller.reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][java], repaired_java)

    def test_combined_java_test_compilation_with_typescript_assertion(self):
        java = "backend/src/test/java/org/c20/echo/independent/FactoryTest.java"
        owned = {TEST, java}
        baseline = {"cases": {"frontend::f1": case("failure"), "frontend::passing": case("pass", APPLICATION, ())},
                    "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1, "types": 2, "jest": 1},
                    "check_failures": {"java": "COMPILATION", "types": "TYPE_CHECK"},
                    "technical": {"java": {"files": [java]}, "types": {"files": [TEST], "codes": ["TS2322"]}},
                    "report_errors": {"backend-unit": "NOT_EXECUTED", "backend-integration": "NOT_EXECUTED"}}
        quality = control.quality_failures(baseline, owned)
        self.assertEqual({item["id"] for item in quality}, {"check:java", "check:types"})
        self.assertTrue(control.combined_test_failures(baseline, quality, owned))
        for changed in (
            {**baseline, "report_errors": {"backend-unit": "MISSING"}},
            {**baseline, "report_errors": {"backend-integration": "INVALID"}},
            {**baseline, "report_errors": {"frontend": "NOT_EXECUTED"}},
            {**baseline, "cases": {**baseline["cases"], "backend-unit::Other": case("pass", java, ())}},
            {**baseline, "technical": {**baseline["technical"], "java": {"files": []}}},
            {**baseline, "technical": {**baseline["technical"], "java": {"files": ["backend/src/main/java/Factory.java"]}}},
            {**baseline, "error": "invalid evidence"},
        ):
            with self.subTest(changed=changed):
                self.assertFalse(control.combined_test_failures(changed, control.quality_failures(changed, owned), owned))
        self.assertFalse(control.combined_test_failures(baseline, quality, {TEST}))
        after = {"green": True, "checks": dict.fromkeys(baseline["checks"], 0),
                 "cases": {**baseline["cases"], "frontend::f1": case("pass"),
                           "backend-unit::FactoryTest::method": case("pass", java, ()),
                           "backend-integration::BootstrapIT::method": case("pass", "backend/src/test/java/BootstrapIT.java", ())}}
        targets = ["check:java", "check:types", "frontend::f1"]
        self.assertEqual(control.combined_repair_progress(baseline, after, targets), sorted(targets))
        for removed in ("backend-unit::FactoryTest::method", "backend-integration::BootstrapIT::method", "frontend::passing"):
            bad = deepcopy(after)
            del bad["cases"][removed]
            with self.assertRaises(control.Invalid):
                control.combined_repair_progress(baseline, bad, targets)
        with self.assertRaises(control.Invalid):
            control.combined_repair_progress(baseline, {**after, "report_errors": baseline["report_errors"]}, targets)

    def test_technical_repair_replays_a_suite_that_never_executed_and_requires_audit(self):
        self.seeded_tests()
        previous = {f"bootstrap-{i}": case("pass", "frontend/tests/bootstrap/home.test.tsx", ()) for i in range(18)}
        self.api.add_ci(previous, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "jest": 1, "lint": 1, "types": 2},
            "check_failures": {"jest": "SUITE_LOAD", "lint": "LINT", "types": "TYPE_CHECK"},
            "technical": {"jest": {"files": [TEST], "cause": "NATIVE_MODULE_MOCK"},
                          "lint": {"files": [TEST]}, "types": {"files": [TEST]}},
        })
        self.responses["tester"] = {"files": {TEST: REPAIRED}}
        self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Preserved the oracle."}
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            self.controller().reconcile(7, preview=folder / "proposal.json")
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            self.assertTrue(proposal["technical"])
            self.assertEqual(proposal["targets"], ["check:jest", "check:lint", "check:types"])
            self.assertEqual(set(proposal["files"]), {TEST})
            self.assertIn({"name": "stage:fix-tests"}, self.api.pull["labels"])
            after = {"schema": 1, "green": True, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                     "run_id": "50", "attempt": "1", "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0), "cases": previous}
            result = folder / "evidence.json"
            result.write_text(json.dumps(after), encoding="utf-8")
            with self.assertRaisesRegex(control.Invalid, "suite did not produce"):
                self.controller().reconcile(7, result=folder)
            self.assertNotIn("test-repair-auditor", self.invocations)
            after["cases"] = {**previous, "new-acceptance": case("pass")}
            result.write_text(json.dumps(after), encoding="utf-8")
            self.controller().reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertIn("test-repair-auditor", self.invocations)
        self.assertNotIn("triage", self.invocations)
        self.assertFalse(self.api.comments[8])
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)

    def test_human_technical_recovery_of_unexecuted_java_is_bounded_and_audited(self):
        java = "backend/src/test/java/org/c20/echo/independent/CompileTest.java"
        hidden = "backend/src/test/java/org/c20/echo/independent/HiddenTest.java"
        original = {TEST: ORIGINAL, java: "class CompileTest {}\n", hidden: "class HiddenTest {}\n"}
        replacement = {TEST: REPAIRED, java: "class CompileTest { int fixed; }\n", hidden: "class HiddenTest { int fixed; }\n"}
        # Build the plan through the real planner response validation, using the existing fixture.
        self.responses["planner"] = {
            "schema": 1, "status": "READY_FOR_APPROVAL", "summary": "Sample",
            "references": ["TC_2.3"], "scope": [APPLICATION], "independent_scope": list(original),
            "implementation": ["Implement the approved path"], "acceptance": ["Observe the prescribed case"],
            "verification": "Use controlled synthetic fixtures", "cases": ["TC_2.3"],
            "risk": ["Check preservation of the oracle"], "incremental_checks": [],
        }
        controller = self.controller()
        controller.reconcile(7)
        approved = next(event["value"] for _, event in controller.records(7, controller.comments(7)) if event["kind"] == "plan")
        self.api.comment(7, PM, f"/echo approve {approved['hash']}")
        controller.reconcile(7)
        self.api.add_pull()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": original}
        controller.reconcile(7)
        self.assertEqual(len(self.api.pushes), 1)
        previous = {"frontend::existing::existing": case("pass", "frontend/tests/bootstrap/home.test.tsx", ())}
        self.api.add_ci(previous, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1, "jest": 1, "types": 2},
            "check_failures": {"java": "COMPILATION", "jest": "SUITE_LOAD", "types": "TYPE_CHECK"},
            "technical": {"java": {"files": [java]}, "jest": {"files": [TEST], "cause": "DIRECT_RELATIVE_IMPORT"},
                          "types": {"files": [TEST]}},
            "report_errors": {"backend-unit": "NOT_EXECUTED", "backend-integration": "NOT_EXECUTED"},
        })
        ci = controller.ci(self.api.pull)
        claims = control.quality_failures(ci, set(original))
        tree = {path: {"mode": "100644"} for path in original}
        changes = [{"filename": path, "status": "added"} for path in original]
        plan = approved["plan"]
        self.assertEqual(control.human_technical_recovery_paths(ci, claims, plan, tree, changes, replacement), set(original))
        for altered, paths, modified_tree, modified_changes in (
            ({**ci, "report_errors": {"backend-unit": "INVALID", "backend-integration": "NOT_EXECUTED"}}, replacement, tree, changes),
            ({**ci, "cases": {**previous, "backend-unit::hidden::hidden": case("pass", hidden)}}, replacement, tree, changes),
            (ci, {**replacement, "backend/src/test/java/org/c20/echo/independent/OutsideTest.java": "x"}, tree, changes),
            (ci, {TEST: REPAIRED, hidden: replacement[hidden]}, tree, changes),
            (ci, replacement, {**tree, hidden: {"mode": "120000"}}, changes),
            (ci, replacement, tree, [entry for entry in changes if entry["filename"] != hidden]),
        ):
            with self.assertRaises(control.Invalid):
                control.human_technical_recovery_paths(altered, claims, plan, modified_tree, modified_changes, paths)
        self.api.comment(7, TM, f"/echo recover-tests {approved['hash']} {ci['head']} current\n```json\n{json.dumps({'files': replacement})}\n```")
        self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Preserved the oracle."}
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            before = list(self.invocations)
            controller.reconcile(7, preview=folder / "proposal.json")
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            self.assertEqual(proposal["human_unexecuted_files"], [hidden])
            self.assertEqual(proposal["files"], replacement)
            self.assertEqual(self.invocations, before)
            self.assertEqual(len(self.api.pushes), 1)
            after = {"schema": 1, "green": True, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                     "run_id": "50", "attempt": "1", "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0),
                     "cases": {**previous, "frontend::test::acceptance": case("pass", TEST),
                               "backend-unit::CompileTest::compile": case("pass", java),
                               "backend-integration::Other::integration": case("pass", APPLICATION, ())}}
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            with self.assertRaisesRegex(control.Invalid, "execute every repaired file"):
                controller.reconcile(7, result=folder)
            self.assertNotIn("test-repair-auditor", self.invocations)
            after["cases"]["backend-unit::HiddenTest::hidden"] = case("pass", hidden)
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            controller.reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)
        for path, content in replacement.items():
            self.assertEqual(self.api.trees[self.api.pushes[-1]][path], content)

    def test_spotless_independent_file_uses_formatter_without_new_tester_and_keeps_audit(self):
        test = "backend/src/test/java/org/c20/echo/independent/ExternalServicesFactoryTest.java"
        formatted = "class ExternalServicesFactoryTest {}\n"
        with patch.multiple(__name__, TEST=test, ORIGINAL="class ExternalServicesFactoryTest  {}\n"):
            self.seeded_tests()
            previous = {"backend:TC_2.3": case("pass", test), "application": case("pass", APPLICATION, ())}
            self.api.add_ci(previous, green=False, evidence={
                "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1},
                "check_failures": {"java": "FORMAT"}, "technical": {"java": {"files": [test]}}, "report_errors": {},
            })
            self.normalizer.side_effect = lambda *args, **kwargs: {test: formatted}
            self.responses["test-repair-auditor"] = {
                "verdict": "PASS", "references": [SPEC], "evidence": "Formatting preserves the existing verification.",
            }
            controller = self.controller()
            events = controller.records(7, controller.comments(7))
            oracle = next(entry["value"]["oracle"]["sha256"] for _, entry in events if entry["kind"] == "test-oracles")
            with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
                folder = Path(output)
                controller.reconcile(7, preview=folder / "proposal.json")
                proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
                self.assertEqual((proposal["technical"], proposal["targets"], proposal["oracle"]), (True, ["check:java"], oracle))
                self.assertEqual(proposal["files"], {test: formatted})
                self.assertIn({"name": "stage:fix-tests"}, self.api.pull["labels"])
                self.assertEqual(len(self.api.pushes), 1)
                after = {"schema": 1, "green": True, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"],
                         "run_id": "50", "attempt": "1", "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0), "cases": previous}
                (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
                controller.reconcile(7, result=folder)
        self.assertEqual(self.invocations.count("test-oracles"), 1)
        self.assertEqual(self.invocations.count("tester"), 1)
        self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][test], formatted)
        self.assertFalse(self.api.comments[8])

    def test_formatter_failure_does_not_dispatch_or_publish_a_technical_repair(self):
        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")}, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "format": 1},
            "check_failures": {"format": "FORMAT"}, "technical": {"format": {"files": [TEST]}},
        })
        self.normalizer.side_effect = control.Invalid("Pinned formatter failed")
        with tempfile.TemporaryDirectory() as output:
            preview = Path(output) / "proposal.json"
            with self.assertRaisesRegex(control.Invalid, "Pinned formatter failed"):
                self.controller().reconcile(7, preview=preview)
            self.assertFalse(preview.exists())
        self.assertEqual(self.invocations.count("tester"), 1)
        self.assertFalse(self.api.comments[8])
        self.assertEqual(len(self.api.pushes), 1)

    def rejected_technical_replay(self, folder, report_failure=True):
        approval = self.seeded_tests()
        previous = {f"bootstrap-{i}": case("pass", "frontend/tests/bootstrap/home.test.tsx", ()) for i in range(18)}
        self.api.add_ci(previous, green=False, evidence={
            "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "types": 2, "jest": 1},
            "check_failures": {"types": "TYPE_CHECK", "jest": "SUITE_LOAD"},
            "technical": {"types": {"files": [TEST]}, "jest": {"files": [TEST], "cause": "NATIVE_MODULE_MOCK"}},
        })
        self.responses["tester"] = {"files": {TEST: "test('example', async () => { throw new Error('test mock'); });\n"}}
        controller = self.controller()
        controller.reconcile(7, preview=folder / "proposal.json")
        proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
        self.api.replay_jobs[(50, 1)] = "failure"
        after = {"schema": 1, "green": False, "sha": proposal["tested"], "base": proposal["base"],
                 "head": proposal["head"], "run_id": "50", "attempt": "1",
                 "checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "types": 2, "jest": 1},
                 "check_failures": {"types": "TYPE_CHECK"},
                 "technical": {"types": {"files": [TEST], "codes": ["TS7016", "untrusted diagnostic"]}},
                 "cases": {**previous, "frontend::compact": case("failure"), "frontend::expanded": case("failure")}}
        if report_failure:
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
            with self.assertRaisesRegex(control.Invalid, "failed the isolated replay"):
                controller.reconcile(7, result=folder)
        return approval, proposal, after

    def authorize_recovery(self, approval, data, actor=PM, updated=None, head=None):
        self.api.comment(7, actor, f"/echo recover-tests {approval['hash']} {head or self.api.pull['head']['sha']} 50:1\n"
                         f"```json\n{json.dumps(data)}\n```", updated=updated)

    def test_signed_technical_rejection_recovers_on_the_same_head_with_the_remaining_slot(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            approval, first, after = self.rejected_technical_replay(folder)
            controller = self.controller()
            signed = controller.records(7, controller.comments(7))
            rejection = next(event["value"] for _, event in signed if event["kind"] == "replay-rejection")
            self.assertEqual(rejection["proposal"], control.digest(first))
            self.assertEqual(rejection["diagnostics"], [
                "Jest: 2 failing executions in the proposed tests", "TS7016", "check:types",
            ])
            proposal = folder / "second" / "proposal.json"
            controller.reconcile(7, preview=proposal)
            self.assertFalse(proposal.exists())
            self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "failure")
            data = {"files": {TEST: REPAIRED.replace("expect(1)", "expect( 1 )")}, "previous_proposal": first}
            self.authorize_recovery(approval, data, actor="outsider")
            self.authorize_recovery(approval, data, updated="edited")
            self.authorize_recovery(approval, data, head="9" * 40)
            controller.reconcile(7, preview=proposal)
            self.assertFalse(proposal.exists())
            self.authorize_recovery(approval, data, actor=TM)
            self.normalizer.side_effect = lambda *args, **kwargs: {TEST: REPAIRED}
            self.api.control_runs.add(51)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "51"}):
                controller = self.controller()
                controller.reconcile(7, preview=proposal)
                recovered = json.loads(proposal.read_text(encoding="utf-8"))
                self.assertEqual(recovered["key"], first["key"])
                self.assertEqual(recovered["oracle"], first["oracle"])
                self.assertEqual(recovered["recovery"]["diagnostics"], rejection["diagnostics"])
                self.assertEqual(recovered["files"], {TEST: REPAIRED})
                self.assertEqual(len(self.api.pushes), 1)
                controller.reconcile(7, preview=folder / "third.json")
                self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "pending")
                self.assertFalse((folder / "third.json").exists())
                after.update(green=True, run_id="51", check_failures={}, technical={},
                             checks=dict.fromkeys(control.QUALITY | {"jest"}, 0))
                after["cases"].update({"frontend::compact": case("pass"), "frontend::expanded": case("pass")})
                (proposal.parent / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
                self.responses["test-repair-auditor"] = {
                    "verdict": "PASS", "references": [SPEC], "evidence": "The original expectations were preserved.",
                }
                controller.reconcile(7, result=proposal.parent)
            self.assertEqual(self.invocations.count("test-oracles"), 1)
            self.assertEqual(self.invocations.count("tester"), 2)
            self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
            self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)
            final = controller.records(7, controller.comments(7))
            self.assertEqual(final[:len(signed)], signed)
            audit = [event["value"] for _, event in final if event["kind"] == "audit"][-1]
            self.assertEqual((audit["proposal"], audit["oracle"]), (control.digest(recovered), first["oracle"]))

    def test_legacy_recovery_requires_exact_failed_job_and_rejected_proposal(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            approval, first, after = self.rejected_technical_replay(folder, report_failure=False)
            self.api.artifacts[50, "echo-proposal-7-1"] = first
            data = {"files": {TEST: REPAIRED}}
            self.authorize_recovery(approval, data, actor=TM)
            destination = folder / "recovery" / "proposal.json"
            self.api.replay_jobs[(50, 1)] = "success"
            with self.assertRaisesRegex(control.Invalid, "requires a failed isolated replay"):
                self.controller().reconcile(7, preview=destination)
            self.api.replay_jobs[(50, 1)] = "failure"
            self.authorize_recovery(approval, {**data, "previous_proposal": {**first, "oracle": "0" * 64}})
            with self.assertRaisesRegex(control.Invalid, "does not match the signed technical repair"):
                self.controller().reconcile(7, preview=destination)
            self.assertFalse(destination.exists())
            self.authorize_recovery(approval, data, actor=TM)
            self.api.control_runs.add(51)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "51"}):
                controller = self.controller()
                controller.reconcile(7, preview=destination)
                after.update(green=True, run_id="51", check_failures={}, technical={},
                             checks=dict.fromkeys(control.QUALITY | {"jest"}, 0))
                after["cases"].update({"frontend::compact": case("pass"), "frontend::expanded": case("pass")})
                (destination.parent / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
                self.responses["test-repair-auditor"] = {
                    "verdict": "CHANGES_REQUESTED", "references": [SPEC], "evidence": "The patch did not preserve the oracle.",
                }
                with self.assertRaisesRegex(control.Invalid, "did not preserve the approved oracle"):
                    controller.reconcile(7, result=destination.parent)
            self.assertEqual(len(self.api.pushes), 1)

    def completed_recovery_replay(self, folder):
        approval, first, after = self.rejected_technical_replay(folder, report_failure=False)
        self.authorize_recovery(approval, {"files": {TEST: REPAIRED}, "previous_proposal": first}, actor=TM)
        self.api.control_runs.update({51, 52})
        with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "51"}):
            proposed = folder / "recovery" / "proposal.json"
            self.controller().reconcile(7, preview=proposed)
        original = json.loads(proposed.read_text(encoding="utf-8"))
        after.update(green=True, run_id="51", check_failures={}, technical={},
                     checks=dict.fromkeys(control.QUALITY | {"jest"}, 0))
        after["cases"].update({"frontend::compact": case("pass"), "frontend::expanded": case("pass")})
        self.api.audit_jobs[(51, 1)] = "failure"
        self.api.artifacts[51, "echo-result-7-1"] = {"proposal.json": original, "evidence.json": after}
        return approval, original, after

    def authorize_audit_retry(self, approval, actor=TM):
        self.api.comment(7, actor, f"/echo audit-replay {approval['hash']} {self.api.pull['head']['sha']} 51:1")

    def test_audit_retry_reuses_current_green_evidence_and_corrects_invalid_citations(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            approval, proposal, _ = self.completed_recovery_replay(folder)
            self.authorize_audit_retry(approval, actor="reader")
            controller = self.controller()
            controller.reconcile(7, preview=folder / "unexpected.json")
            self.assertIn("human recovery", self.api.statuses[self.api.pull["head"]["sha"]][0]["description"])
            self.assertEqual(len(self.api.pushes), 1)
            self.authorize_audit_retry(approval)
            replies = []

            def audit(role, retrieved, material, files=None, manifest=None):
                self.assertEqual(role, "test-repair-auditor")
                replies.append(material)
                reference = "manifest.json" if len(replies) == 1 else SPEC
                return {"verdict": "PASS", "references": [reference], "evidence": "Both test actions remain."}

            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "52"}), patch("control.invoke", side_effect=audit):
                controller = self.controller()
                artifact = self.api.artifacts[51, "echo-result-7-1"]
                artifact["proposal.json"] = {**proposal, "oracle": "0" * 64}
                with self.assertRaisesRegex(control.Invalid, "does not match the signed technical repair"):
                    controller.reconcile(7, preview=folder / "unexpected.json")
                self.assertFalse(replies)
                artifact["proposal.json"] = proposal
                controller.reconcile(7, preview=folder / "unexpected.json")
            self.assertFalse((folder / "unexpected.json").exists())
            self.assertEqual(len(replies), 2)
            self.assertIn("task.json.citations", replies[-1]["correction"])
            self.assertEqual(replies[0]["oracle"], replies[1]["oracle"])
            self.assertEqual(len(self.api.pushes), 2)
            records = controller.records(7, controller.comments(7))
            self.assertEqual(sum(event["kind"] == "preview" for _, event in records), 2)
            audits = [event["value"] for _, event in records if event["kind"] == "audit"]
            self.assertEqual((audits[0]["proposal"], audits[0]["references"]), (control.digest(proposal), [SPEC]))

    def test_audit_retry_replays_unchanged_patch_when_the_merge_candidate_changes(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            approval, previous, after = self.completed_recovery_replay(folder)
            before = self.api.artifacts[81, "echo-ci-81-1"]
            self.api.set_base("6" * 40)
            self.api.add_ci(before["cases"], green=False,
                            evidence={field: before[field] for field in ("checks", "check_failures", "technical")})
            self.authorize_audit_retry(approval)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "52"}):
                controller = self.controller()
                path = folder / "revalidate" / "proposal.json"
                controller.reconcile(7, preview=path)
                current = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(current["files"], previous["files"])
                self.assertNotEqual(current["tested"], previous["tested"])
                self.assertEqual(current["audit_retry"]["proposal"], control.digest(previous))
                self.assertEqual(len(self.api.pushes), 1)
                result = path.parent / "evidence.json"
                result.write_text(json.dumps(after), encoding="utf-8")
                with self.assertRaisesRegex(control.Invalid, "invalidated"):
                    controller.reconcile(7, result=path.parent)
                self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Oracles preserved."}
                after.update(sha=current["tested"], base=current["base"], run_id="52")
                result.write_text(json.dumps(after), encoding="utf-8")
                controller.reconcile(7, result=path.parent)
            self.assertEqual(self.invocations.count("tester"), 2)
            self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
            self.assertEqual(len(self.api.pushes), 2)

    def test_completed_replay_recovers_interrupted_audit_and_publication_without_regeneration(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            _, proposal, after = self.completed_recovery_replay(folder)
            self.api.audit_jobs[(51, 1)] = "cancelled"
            controller = self.controller()
            controller.run_id = 52
            self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Oracles preserved."}
            new_preview = folder / "unused.json"
            with patch.object(controller, "publish", side_effect=control.Invalid("Interrupted before ref publication")):
                with self.assertRaisesRegex(control.Invalid, "Interrupted before ref publication"):
                    controller.reconcile(7, preview=new_preview)
            entries = controller.records(7, controller.comments(7))
            audit = next(event["value"] for _, event in entries if event["kind"] == "audit")
            self.assertEqual(audit["replay"]["evidence_sha256"], control.digest(after))
            self.assertEqual(audit["proposal"], control.digest(proposal))
            self.assertEqual(len(self.api.pushes), 1)
            controller.reconcile(7, preview=new_preview)
            self.assertFalse(new_preview.exists())
            self.assertEqual(self.invocations.count("tester"), 2)
            self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
            self.assertEqual(len(self.api.pushes), 2)

    def test_transient_audit_resumes_the_same_authenticated_replay_with_remaining_attempt(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            self.prepare_test_repair(folder)
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            after = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
            self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
            head = self.api.pull["head"]["sha"]
            controller = self.controller()
            with patch("control.invoke", side_effect=control.AgentFailure(
                "test-repair-auditor", "audit", "service", "Temporarily unavailable", True
            )):
                controller.reconcile(7, result=folder)
            self.assertEqual(self.api.statuses[head][0]["state"], "pending")
            self.assertEqual(len(self.api.pushes), 1)
            self.api.control_runs.add(51)
            controller = self.controller()
            controller.run_id = 51
            self.responses["test-repair-auditor"] = {
                "verdict": "PASS", "references": [SPEC], "evidence": "The original oracle was preserved.",
            }
            preview = folder / "unused.json"
            artifact = self.api.artifacts[50, "echo-result-7-1"]
            artifact["evidence.json"] = {**after, "cases": {**after["cases"], "extra": case("pass")}}
            with self.assertRaisesRegex(control.Invalid, "Replay evidence changed"):
                controller.reconcile(7, preview=preview)
            self.assertNotIn("test-repair-auditor", self.invocations)
            self.assertEqual(len(self.api.pushes), 1)
            artifact["evidence.json"] = after
            controller.reconcile(7, preview=preview)
            records = [entry for _, entry in controller.records(7, controller.comments(7))]
            attempts = [item["value"] for item in records if item["kind"] == "agent-attempt"
                        and item["value"]["role"] == "test-repair-auditor"]
            self.assertEqual(len(attempts), 2)
            self.assertTrue(all(item["key"] == control.digest(proposal) for item in attempts))
            audit, = [item["value"] for item in records if item["kind"] == "audit"]
            self.assertEqual(audit["replay"]["evidence_sha256"], control.digest(after))
            self.assertEqual(audit["proposal"], control.digest(proposal))
            self.assertFalse(preview.exists())
            self.assertEqual(len(self.api.pushes), 2)

    def test_second_transient_audit_failure_exhausts_only_the_existing_audit_budget(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            self.prepare_test_repair(folder)
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            after = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
            self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
            head = self.api.pull["head"]["sha"]
            controller = self.controller()
            preview = folder / "unused.json"
            unavailable = [
                control.AgentFailure("test-repair-auditor", "audit", "service", "Temporarily unavailable", True)
                for _ in range(2)
            ]
            with patch("control.invoke", side_effect=unavailable) as invoke:
                controller.reconcile(7, result=folder)
                self.api.control_runs.add(51)
                controller = self.controller()
                controller.run_id = 51
                with self.assertRaises(control.AgentFailure) as error:
                    controller.reconcile(7, preview=preview)
                self.assertFalse(error.exception.retryable)
                with self.assertRaisesRegex(control.OperationBlocked, "Independent audit retry limit"):
                    controller.reconcile(7, preview=preview)
            self.assertEqual(invoke.call_count, 2)
            self.assertEqual(self.api.statuses[head][0]["state"], "failure")
            self.assertEqual(len(self.api.pushes), 1)
            self.assertFalse(preview.exists())

    def test_unexecuted_signed_preview_can_be_rematerialized_once_without_another_budget_slot(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            _, proposal, _ = self.completed_recovery_replay(folder)
            del self.api.artifacts[51, "echo-result-7-1"]
            self.api.replay_jobs[(51, 1)] = "skipped"
            self.api.artifacts[51, "echo-proposal-7-1"] = {**proposal, "oracle": "0" * 64}
            controller = self.controller()
            controller.run_id = 52
            preview = folder / "restart" / "proposal.json"
            with self.assertRaisesRegex(control.Invalid, "no longer matches the approved candidate"):
                controller.reconcile(7, preview=preview)
            self.assertFalse(preview.exists())
            self.api.artifacts[51, "echo-proposal-7-1"] = proposal
            controller.reconcile(7, preview=preview)
            self.assertEqual(json.loads(preview.read_text(encoding="utf-8")), proposal)
            entries = controller.records(7, controller.comments(7))
            self.assertEqual(sum(controller.charges_test_preview(event, 8) for _, event in entries), 1)
            restart = next(event["value"] for _, event in entries if event["kind"] == "preview" and event["run"] == 52)
            self.assertEqual(restart["restart_of"], {"run": 51, "attempt": "1"})
            self.api.replay_jobs[(52, 1)] = "skipped"
            controller.reconcile(7, preview=folder / "no-second-restart.json")
            self.assertFalse((folder / "no-second-restart.json").exists())
            self.assertIn("human recovery", self.api.statuses[self.api.pull["head"]["sha"]][0]["description"])
            self.assertEqual(self.invocations.count("tester"), 2)
            self.assertEqual(len(self.api.pushes), 1)

    def test_confirmed_result_upload_failure_replays_the_same_signed_proposal_at_most_once(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller, proposal, _ = self.prepare_combined_replay_for_ci_rerun(folder)
            self.api.artifacts[50, "echo-proposal-7-1"] = proposal
            self.api.control_runs.add(52)
            controller.run_id = 52
            pages = self.api.pages

            def lost_upload(endpoint, *args, **kwargs):
                if endpoint.endswith("/artifacts"):
                    return []
                if endpoint.endswith("/jobs"):
                    jobs = pages(endpoint, *args, **kwargs)
                    jobs[0]["conclusion"] = "failure"
                    jobs[0]["steps"].append({"name": control.PREVIEW_UPLOAD_STEP, "conclusion": "failure"})
                    return jobs
                return pages(endpoint, *args, **kwargs)

            with patch.object(self.api, "pages", side_effect=lost_upload):
                preview = folder / "restart" / "proposal.json"
                controller.reconcile(7, preview=preview)
                self.assertEqual(preview.read_bytes(), (folder / "proposal.json").read_bytes())
                events = controller.records(7, controller.comments(7))
                restart = next(entry["value"] for _, entry in events if entry["kind"] == "preview" and entry["run"] == 52)
                self.assertEqual(restart["restart_of"], {"run": 50, "attempt": "1"})
                self.assertEqual(sum(controller.charges_test_preview(entry, 8) for _, entry in events), 1)
                self.api.control_attempts[(52, 1)] = "completed"
                second = folder / "second.json"
                with self.assertRaisesRegex(control.OperationBlocked, "one permitted transport restart"):
                    controller.reconcile(7, preview=second)
                self.assertFalse(second.exists())
        self.assertNotIn("test-repair-auditor", self.invocations)
        self.assertEqual(self.invocations.count("tester"), 2)
        self.assertEqual(len(self.api.pushes), 1)

    def test_result_transport_restart_requires_an_unambiguous_upload_failure_and_no_artifact(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            controller, proposal, _ = self.prepare_combined_replay_for_ci_rerun(folder)
            self.api.artifacts[50, "echo-proposal-7-1"] = proposal
            controller.run_id = 52
            pages = self.api.pages
            upload = None

            def result_jobs(endpoint, *args, **kwargs):
                if endpoint.endswith("/artifacts"):
                    return [{"name": "echo-result-7-1"}]
                if endpoint.endswith("/jobs"):
                    jobs = pages(endpoint, *args, **kwargs)
                    jobs[0]["conclusion"] = "failure"
                    if upload:
                        jobs[0]["steps"].append({"name": control.PREVIEW_UPLOAD_STEP, "conclusion": upload})
                    return jobs
                return pages(endpoint, *args, **kwargs)

            with patch.object(self.api, "pages", side_effect=result_jobs):
                preview = folder / "unexpected.json"
                controller.reconcile(7, preview=preview)
                upload = "failure"
                with self.assertRaisesRegex(control.Invalid, "despite a recorded result artifact"):
                    controller.reconcile(7, preview=preview)
                self.assertFalse(preview.exists())
        self.assertNotIn("test-repair-auditor", self.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_legacy_audit_recovery_is_granted_once_after_exact_policy_reapproval(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            approval, previous, after = self.completed_recovery_replay(folder)
            old = self.controller()
            old.run_id = 52
            previous = {**previous, "audit_retry": {"comment": 1, "actor": TM, "proposal": control.digest(previous)}}
            sha = control.digest(previous)
            old.record(7, "preview", {"pr": 8, "key": previous["key"], "proposal": sha, "head": previous["head"],
                                     "run": 52, "attempt": "1", "plan": approval["hash"], "oracle": previous["oracle"],
                                     "audit_retry_of": previous["audit_retry"]["proposal"]}, "Legacy recovery")
            for _ in range(2):
                old.record(7, "agent-attempt", {"key": sha, "role": "test-repair-auditor"}, "Legacy audit attempt")
            self.api.audit_jobs[(52, 1)] = "failure"
            self.api.artifacts[52, "echo-result-7-1"] = {"proposal.json": previous, "evidence.json": {**after, "run_id": "52"}}
            old_head = self.api.pull["head"]["sha"]
            self.api.comment(7, TM, f"/echo audit-replay {approval['hash']} {old_head} 52:1")
            with self.assertRaisesRegex(control.Invalid, "exhausted for this repair and response contract"):
                old.reconcile(7, preview=folder / "unexpected.json")
            old.policy = "corrected-verdict-contract"
            self.api.comment(7, TM, f"/echo refresh-plan {approval['hash']} {old_head}")
            old.reconcile(7)
            entries = old.records(7, old.comments(7))
            refreshed = [event["value"] for _, event in entries if event["kind"] == "plan"][-1]
            self.api.comment(7, TM, f"/echo approve {refreshed['hash']}")
            old.reconcile(7)
            prior_ci = self.api.artifacts[81, "echo-ci-81-1"]
            self.api.set_base("6" * 40)
            self.api.add_ci(prior_ci["cases"], green=False,
                            evidence={field: prior_ci[field] for field in ("checks", "check_failures", "technical")})
            self.api.comment(7, TM, f"/echo audit-replay {refreshed['hash']} {old_head} 52:1")
            self.api.control_runs.add(53)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "53"}):
                controller = self.controller()
                controller.policy = old.policy
                path = folder / "contract" / "proposal.json"
                controller.reconcile(7, preview=path)
                repaired = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(repaired["files"], previous["files"])
                self.assertNotEqual(repaired["tested"], previous["tested"])
                self.assertEqual(repaired["audit_retry"]["contract_version"], control.AUDIT_CONTRACT_VERSION)
                (path.parent / "evidence.json").write_text(json.dumps({
                    **after, "sha": repaired["tested"], "head": repaired["head"], "base": repaired["base"], "run_id": "53",
                }), encoding="utf-8")
                self.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [SPEC], "evidence": "Evidence is within the bound."}
                controller.reconcile(7, result=path.parent)
            entries = controller.records(7, controller.comments(7))
            previews = [event["value"] for _, event in entries if event["kind"] == "preview"]
            self.assertEqual(sum(not receipt.get("audit_retry_of") for receipt in previews), 2)
            self.assertFalse(controller.can_resume_legacy_audit(previews[-1], refreshed, entries))
            self.assertEqual(self.invocations.count("test-oracles"), 1)
            self.assertEqual(self.invocations.count("tester"), 2)
            self.assertEqual(self.invocations.count("test-repair-auditor"), 1)
            self.assertEqual(len(self.api.pushes), 2)

    def test_human_escalation_replays_the_same_patch_and_requires_the_designated_verdict(self):
        for expected in ("PASS", "CHANGES_REQUESTED"):
            with self.subTest(verdict=expected), tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
                self.api = MemoryGitHub()
                self.invocations.clear()
                self.api.permissions["independent-reviewer"] = "write"
                folder = Path(output)
                approved, proposal, after = self.completed_recovery_replay(folder)
                controller = self.controller()
                controller.run_id = 52
                retry = {"actor": TM, "comment": 1, "proposal": control.digest(proposal), "contract_version": 2}
                failed = {**proposal, "audit_retry": retry}
                failed_proposal = control.digest(failed)
                controller.record(7, "preview", {"pr": 8, "key": failed["key"], "proposal": failed_proposal,
                                  "head": failed["head"], "run": 52, "attempt": "1", "plan": approved["hash"],
                                  "oracle": failed["oracle"], "audit_contract_version": 2,
                                  "audit_retry_of": retry["proposal"]}, "Exhausted earlier contract correction")
                for _ in range(2):
                    controller.record(7, "agent-attempt", {"key": failed_proposal, "role": "test-repair-auditor"},
                                      "Legacy audit attempt")
                self.api.artifacts[52, "echo-result-7-1"] = {"proposal.json": failed, "evidence.json": {**after, "run_id": "52"}}
                self.api.audit_jobs[(52, 1)] = "failure"
                old_head = self.api.pull["head"]["sha"]
                self.api.comment(7, PM, f"/echo audit-replay {approved['hash']} {old_head} 52:1")
                with self.assertRaisesRegex(control.Invalid, "audit retry is exhausted"):
                    controller.reconcile(7, preview=folder / "legacy-retry.json")
                controller.policy = "native-cli-response-policy"
                self.api.comment(7, PM, f"/echo refresh-plan {approved['hash']} {old_head}")
                controller.reconcile(7)
                refreshed = [event["value"] for _, event in controller.records(7, controller.comments(7))
                             if event["kind"] == "plan"][-1]
                self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
                controller.reconcile(7)
                prior = self.api.artifacts[81, "echo-ci-81-1"]
                self.api.set_base("6" * 40)
                self.api.add_ci(prior["cases"], green=False,
                                evidence={key: prior[key] for key in ("checks", "check_failures", "technical")})
                command = f"/echo audit-replay {refreshed['hash']} {old_head} 52:1 human"
                self.api.control_runs.update({53, 54})
                with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "53"}):
                    controller.run_id = 53
                    self.api.comment(7, PM, f"{command} {TM}")
                    with self.assertRaisesRegex(control.Invalid, "independent repository maintainer"):
                        controller.reconcile(7, preview=folder / "nonindependent.json")
                    self.api.comment(7, PM, f"{command} independent-reviewer")
                    new = folder / "human" / "proposal.json"
                    controller.reconcile(7, preview=new)
                    candidate = json.loads(new.read_text(encoding="utf-8"))
                    self.assertEqual(candidate["files"], failed["files"])
                    self.assertNotEqual(candidate["oracle"], failed["oracle"])
                    self.assertNotEqual(candidate["tested"], failed["tested"])
                    self.assertEqual(candidate["audit_retry"]["proposal"], failed_proposal)
                    replay = {**after, "sha": candidate["tested"], "base": candidate["base"], "run_id": "53"}
                    evidence = new.parent / "evidence.json"
                    evidence.write_text(json.dumps({**replay, "sha": failed["tested"]}), encoding="utf-8")
                    with self.assertRaisesRegex(control.Invalid, "invalidated"):
                        controller.reconcile(7, result=new.parent)
                    evidence.write_text(json.dumps(replay), encoding="utf-8")
                    self.api.artifacts[53, "echo-result-7-1"] = {"proposal.json": candidate, "evidence.json": replay}
                    controller.reconcile(7, result=new.parent)
                    entries = controller.records(7, controller.comments(7))
                    ready = next(event["value"] for _, event in entries if event["kind"] == "human-audit-ready")
                    self.assertEqual(len(self.api.pushes), 1)
                    self.assertFalse(any(event["kind"] == "audit" for _, event in entries))
                controller.run_id = 54
                header = controller.human_audit_header(ready)
                decision = {"verdict": expected, "references": [SPEC], "evidence": "Checked test assertions and preserved executions."}
                body = f"{header}\n```json\n{json.dumps(decision)}\n```"
                self.api.comment(7, PM, body)
                self.api.comment(7, "independent-reviewer", body, updated="edited")
                controller.reconcile(7, preview=folder / "no-publication.json")
                self.assertEqual(len(self.api.pushes), 1)
                self.api.comment(7, "independent-reviewer", body)
                artifact = self.api.artifacts[53, "echo-result-7-1"]
                artifact["evidence.json"] = {**replay, "green": False}
                with self.assertRaisesRegex(control.Invalid, "does not match the signed replay"):
                    controller.reconcile(7, preview=folder / "forged-replay.json")
                artifact["evidence.json"] = replay
                if expected == "CHANGES_REQUESTED":
                    with self.assertRaisesRegex(control.Invalid, "did not preserve the approved oracle"):
                        controller.reconcile(7, preview=folder / "refused.json")
                else:
                    controller.reconcile(7, preview=folder / "verified.json")
                entries = controller.records(7, controller.comments(7))
                self.assertEqual(sum(controller.charges_test_preview(event, 8) for _, event in entries), 1)
                audits = [event["value"] for _, event in entries if event["kind"] == "audit"]
                self.assertEqual([audit["verdict"] for audit in audits], [expected])
                self.assertEqual(audits[0]["human_audit"]["reviewer"], "independent-reviewer")
                self.assertEqual(audits[0]["observed_replay"], control.replay_observation(control.audit_evidence(replay)))
                self.assertNotIn("test-repair-auditor", self.invocations)
                self.assertEqual(len(self.api.pushes), 2 if expected == "PASS" else 1)

    def test_contract_recovery_replays_exact_bytes_once_and_keeps_old_audit(self):
        test = "backend/src/test/java/org/c20/echo/independent/FactoryTest.java"
        with patch.multiple(__name__, TEST=test, ORIGINAL="class FactoryTest  {}\n"), \
                tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            plan = self.seeded_tests()
            cases = {"factory": case("pass", test), "application": case("pass", APPLICATION, ())}
            formatting_failure = {"checks": {**dict.fromkeys(control.QUALITY | {"jest"}, 0), "java": 1},
                                  "check_failures": {"java": "FORMAT"}, "technical": {"java": {"files": [test]}}}
            self.api.add_ci(cases, green=False, evidence=formatting_failure)
            old = self.controller()
            original_ci = old.ci(self.api.pull)
            events = old.records(7, old.comments(7))
            oracle = next(entry["value"]["oracle"] for _, entry in events if entry["kind"] == "test-oracles")
            key = control.candidate_key(self.api.pull, plan["hash"], old.policy, original_ci)
            proposal = {"key": key, "head": original_ci["head"], "base": original_ci["base"],
                        "tested": original_ci["sha"], "oracle": oracle["sha256"],
                        "files": {test: "class FactoryTest {}\n"}, "technical": True, "targets": ["check:java"]}
            failed = {**proposal, "files": {test: "class FactoryTest   {}\n"}}
            receipt = {"pr": 8, "key": key, "head": proposal["head"], "plan": plan["hash"], "oracle": oracle["sha256"],
                       "attempt": "1", "audit_contract_version": 1}
            prior_patch = control.digest(failed)
            old.record(7, "preview", {**receipt, "run": 50, "proposal": prior_patch}, "Rejected replay")
            old.record(7, "replay-rejection", {"proposal": prior_patch, "diagnostics": ["check:java"]}, "Formatting failed")
            self.api.control_runs.update({51, 52})
            old.run_id = 51
            proposal["recovery"] = {"comment": 99, "actor": TM, "prior_attempt": "1", "prior_run": 50,
                                    "prior_proposal": prior_patch, "diagnostics": ["check:java"]}
            archived = control.digest(proposal)
            old.record(7, "preview", {**receipt, "run": 51, "proposal": archived}, "Green replay")
            earlier = old.record(7, "audit", {"verdict": "CHANGES_REQUESTED", "key": key, "proposal": archived,
                                             "oracle": oracle["sha256"]},
                                 "Test repair audit — **CHANGES_REQUESTED**\n\nThe Java CI check failed with exit code 1.")
            after = {**{field: original_ci[field] for field in ("sha", "head", "base", "cases")},
                     "schema": 1, "green": True, "run_id": "51", "attempt": "1",
                     "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0), "report_errors": {}, "check_failures": {}, "technical": {}}
            self.api.artifacts[51, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
            self.api.audit_jobs[(51, 1)] = "failure"
            original_head = self.api.pull["head"]["sha"]
            original_reference = f"{original_ci['id']}:1"
            self.api.comment(7, TM, f"/echo audit-replay {plan['hash']} {original_head} 51:1")
            with self.assertRaisesRegex(control.Invalid, "already has an audit"):
                old.reconcile(7, preview=folder / "legacy.json")
            old.policy = "explicit-replay-evidence"
            self.api.comment(7, TM, f"/echo refresh-plan {plan['hash']} {original_head}")
            old.reconcile(7)
            refreshed = [event["value"] for _, event in old.records(7, old.comments(7)) if event["kind"] == "plan"][-1]
            self.api.comment(7, TM, f"/echo approve {refreshed['hash']}")
            old.reconcile(7)
            rebased = object_id(original_head, "policy integration")
            self.api.parents[rebased] = original_head
            self.api.trees[rebased] = deepcopy(self.api.trees[original_head])
            self.api.pull["head"]["sha"] = rebased
            self.api.set_base("6" * 40)
            self.api.add_ci(cases, green=False, evidence=formatting_failure)
            command = f"/echo audit-replay {refreshed['hash']} {rebased} 51:1 contract {earlier['id']}"
            expected_before = old.ci(self.api.pull)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "52"}):
                controller = self.controller()
                controller.policy = old.policy
                self.api.comment(7, "reader", f"{command} {original_reference}")
                controller.reconcile(7, preview=folder / "unauthorized.json")
                self.assertIn("budget exhausted", self.api.statuses[rebased][0]["description"])
                self.api.comment(7, TM, f"{command} {expected_before['id']}:1")
                with self.assertRaisesRegex(control.Invalid, "historical CI attempt is not authenticated"):
                    controller.reconcile(7, preview=folder / "wrong-ci.json")
                self.api.comment(7, TM, f"{command} {original_reference}")
                destination = folder / "formatted" / "proposal.json"
                earlier["updated_at"] = "edited"
                with self.assertRaisesRegex(control.Invalid, "historical audit comment must still be unedited"):
                    controller.reconcile(7, preview=destination)
                earlier["updated_at"] = earlier["created_at"]
                controller.reconcile(7, preview=destination)
                fresh = json.loads(destination.read_text(encoding="utf-8"))
                self.assertEqual(fresh["files"], proposal["files"])
                self.assertEqual(fresh["tested"], expected_before["sha"])
                self.assertNotEqual(fresh["tested"], proposal["tested"])
                self.assertEqual(fresh["audit_retry"]["contract_correction"]["comment"], earlier["id"])
                self.assertEqual(self.invocations, ["planner", "test-oracles", "tester"])
                controller.reconcile(7, preview=folder / "duplicate.json")
                self.assertEqual(self.api.statuses[rebased][0]["state"], "pending")
                self.assertFalse((folder / "duplicate.json").exists())

                result = destination.parent / "evidence.json"
                replay = {**after, "sha": fresh["tested"], "base": fresh["base"], "head": fresh["head"], "run_id": "52"}
                result.write_text(json.dumps({**replay, "checks": {k: v for k, v in replay["checks"].items() if k != "jest"}}),
                                  encoding="utf-8")
                with self.assertRaisesRegex(control.Invalid, "Replay is missing checks"):
                    controller.reconcile(7, result=destination.parent)
                result.write_text(json.dumps({**replay, "sha": proposal["tested"]}), encoding="utf-8")
                with self.assertRaisesRegex(control.Invalid, "invalidated or lacks full quality evidence"):
                    controller.reconcile(7, result=destination.parent)
                result.write_text(json.dumps(replay), encoding="utf-8")
                self.api.replay_jobs[(52, 1)] = "failure"
                with self.assertRaisesRegex(control.Invalid, "failed the isolated replay"):
                    controller.reconcile(7, result=destination.parent)
                self.api.replay_jobs[(52, 1)] = "success"
                self.assertEqual(len(self.api.pushes), 1)
                tasks = []

                def audit(role, retrieved, material, files=None, manifest=None):
                    self.assertEqual(role, "test-repair-auditor")
                    tasks.append(material)
                    reason = ("The Java CI check failed with exit code 1." if len(tasks) == 1
                              else "The assertion still ignores a required branch.")
                    return {"verdict": "CHANGES_REQUESTED", "references": [SPEC], "evidence": reason}

                with patch("control.invoke", side_effect=audit):
                    with self.assertRaisesRegex(control.Invalid, "did not preserve the approved oracle"):
                        controller.reconcile(7, result=destination.parent)
                self.assertEqual(len(tasks), 2)
                task = tasks[-1]
                self.assertIn("CI exit-code claim in evidence conflicts", task["correction"])
                self.assertNotIn("checks", task)
                self.assertNotIn("test_results", task)
                self.assertEqual(task["before_ci"]["check_exit_codes"]["java"], 1)
                self.assertEqual(task["current_replay"]["check_exit_codes"]["java"], 0)
                self.assertEqual(task["before_ci"]["test_executions"], task["current_replay"]["test_executions"])
                self.assertEqual(task["history"]["rejected_replays"][0]["diagnostics"], ["check:java"])
                self.assertEqual(task["history"]["audit"]["comment"], earlier["id"])
                self.assertEqual(len(self.api.pushes), 1)
                records = controller.records(7, controller.comments(7))
                audits = [(comment_id, event["value"]) for comment_id, event in records if event["kind"] == "audit"]
                self.assertEqual([value["verdict"] for _, value in audits], ["CHANGES_REQUESTED", "CHANGES_REQUESTED"])
                self.assertEqual(audits[0][0], earlier["id"])
                self.assertEqual(audits[1][1]["previous_audit"]["proposal_sha256"], archived)
                self.assertEqual(audits[1][1]["observed_replay"],
                                 control.replay_observation(task["current_replay"]))

    def human_ready(self, controller, approved):
        self.api.comment(7, PM, f"/echo request-human-review {approved['hash']}")
        controller.reconcile(7)
        return next(entry["value"] for _, entry in reversed(controller.records(7, controller.comments(7)))
                    if entry["kind"] == "human-review-ready")

    def human_reply(self, packet, verdict="PASS", login=TM, **kwargs):
        reply = {"verdict": verdict, "references": [SPEC], "evidence": "Reviewed implementation and evidence; residual obligations remain open.",
                 "independent": True}
        return self.api.comment(7, login, f"/echo human-review {packet['key']}\n```json\n{json.dumps(reply)}\n```", **kwargs)

    def test_human_specialist_review_overrides_negative_judgement_without_agent_retry(self):
        approved = self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        self.review("INCONCLUSIVE")
        controller = self.controller()
        controller.reconcile(7)
        packet = self.human_ready(controller, approved)
        self.assertEqual(len(packet["ai_review_comments"]), 1)
        self.assertEqual(self.api.ready_calls, 0)
        self.human_reply(packet, "CHANGES_REQUESTED")
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 0)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "failure")
        verdict = self.human_reply(packet)
        controller.reconcile(7)
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.invocations.count("reviewer"), 1)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "success")
        decisions = [entry["value"] for _, entry in controller.records(7, controller.comments(7))
                     if entry["kind"] == "human-specialist-review"]
        self.assertEqual([item["verdict"] for item in decisions], ["CHANGES_REQUESTED", "PASS"])
        self.assertEqual(decisions[-1]["comment"], verdict["id"])
        self.assertEqual(decisions[-1]["product_requirements_open"], packet["product_requirements_open"])

    def test_human_specialist_review_requires_independent_authorized_unedited_verdict(self):
        approved = self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        controller = self.controller()
        packet = self.human_ready(controller, approved)
        self.human_reply(packet, login="reader")
        self.human_reply(packet, updated="edited")
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 0)
        self.api.pr_commits = [{"author": {"login": TM}}]
        self.human_reply(packet)
        with self.assertRaisesRegex(control.Invalid, "independent of the PR contributors"):
            controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 0)
        self.api.pr_commits = []
        self.human_reply(packet)
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.api.permissions[TM] = "read"
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "pending")
        self.assertNotIn("reviewer", self.invocations)

    def test_human_specialist_review_is_invalidated_by_changed_evidence_not_transport(self):
        approved = self.seeded_tests()
        cases = {"acceptance": case("pass")}
        self.api.add_ci(cases)
        controller = self.controller()
        packet = self.human_ready(controller, approved)
        self.human_reply(packet)
        controller.reconcile(7)
        self.api.regenerate_candidate()
        self.api.add_ci(cases)
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "success")
        self.api.add_ci({**cases, "another": case("pass", APPLICATION, ())})
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "pending")
        fresh = next(entry["value"] for _, entry in reversed(controller.records(7, controller.comments(7)))
                     if entry["kind"] == "human-review-ready")
        self.assertNotEqual(fresh["key"], packet["key"])
        self.assertNotIn("reviewer", self.invocations)

    def test_human_specialist_review_survives_policy_only_refresh_without_agent_retry(self):
        approved = self.seeded_tests()
        cases = {"acceptance": case("pass")}
        self.api.add_ci(cases)
        controller = self.controller()
        self.review("INCONCLUSIVE")
        controller.reconcile(7)
        controller.policy = "human-specialist-review-policy"
        head = self.api.pull["head"]["sha"]
        self.api.comment(7, PM, f"/echo refresh-plan {approved['hash']} {head}")
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        refreshed = [entry["value"] for _, entry in events if entry["kind"] == "plan"][-1]
        self.api.comment(7, PM, f"/echo request-human-review {refreshed['hash']}")
        self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
        self.api.set_base("6" * 40)
        self.api.add_ci(cases)
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        packet = next(entry["value"] for _, entry in events if entry["kind"] == "human-review-ready")
        self.assertEqual(len(packet["ai_review_comments"]), 1)
        self.assertEqual(packet["plan"], refreshed["hash"])
        oracles = [entry["value"]["oracle"] for _, entry in events if entry["kind"] == "test-oracles"]
        self.assertEqual(oracles[0]["oracles"], oracles[-1]["oracles"])
        self.assertEqual(len(self.api.pushes), 1)
        self.human_reply(packet)
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.invocations.count("reviewer"), 1)
        self.assertEqual(self.invocations.count("test-oracles"), 1)

    def test_human_specialist_review_cannot_authorize_red_ci_or_deleted_verdict(self):
        approved = self.seeded_tests()
        cases = {"acceptance": case("pass")}
        self.api.add_ci(cases)
        controller = self.controller()
        packet = self.human_ready(controller, approved)
        verdict = self.human_reply(packet)
        controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 1)
        self.api.comments[7] = [item for item in self.api.comments[7] if item["id"] != verdict["id"]]
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "pending")
        self.api.add_ci(cases, green=False, evidence={"checks": {**dict.fromkeys(control.QUALITY, 0), "browser": 2},
                                                     "check_failures": {"browser": "INFRASTRUCTURE"}})
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "failure")
        self.assertNotIn("reviewer", self.invocations)

    def test_human_specialist_review_does_not_bypass_missing_coverage(self):
        approved = self.seeded_tests()
        self.api.comment(7, PM, f"/echo request-human-review {approved['hash']}")
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        controller = self.controller()
        with self.assertRaisesRegex(control.Invalid, "Missing passing test IDs"):
            controller.reconcile(7)
        self.assertFalse(any(entry["kind"] == "human-review-ready" for _, entry in controller.records(7, controller.comments(7))))
        self.assertEqual(self.api.ready_calls, 0)

    def test_reviewer_corrects_oversized_evidence_and_preserves_a_negative_verdict(self):
        from model import TEXT_LIMIT

        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        attempts = []

        def review(role, retrieved, material, files=None, manifest=None):
            self.assertEqual(role, "reviewer")
            attempts.append(material.get("correction"))
            evidence = "x" * (TEXT_LIMIT + 1) if len(attempts) == 1 else "A required observation remains open."
            return {"verdict": "CHANGES_REQUESTED", "references": [SPEC], "evidence": evidence}

        controller = self.controller()
        with patch("control.invoke", side_effect=review):
            controller.reconcile(7)
        self.assertEqual(attempts, [None, f"evidence exceeds {TEXT_LIMIT} characters (received {TEXT_LIMIT + 1})"])
        reviews = [entry["value"] for _, entry in controller.records(7, controller.comments(7)) if entry["kind"] == "review"]
        self.assertEqual(reviews[-1]["verdict"], "CHANGES_REQUESTED")
        self.assertEqual(self.api.ready_calls, 0)
        ledger = controller.records(7, controller.comments(7))
        self.assertEqual(sum(entry["kind"] == "agent-attempt" and entry["value"]["role"] == "reviewer"
                             for _, entry in ledger), 1)

    def test_ready_for_review_ci_and_rerun_reuse_the_same_signed_review(self):
        self.seeded_tests()
        cases = {"acceptance": case("pass")}
        self.api.add_ci(cases, meta={"run_attempt": 2})
        self.review("PASS")
        controller = self.controller()
        ready = self.api.ready

        def ready_with_regenerated_candidate(pull):
            ready(pull)
            self.api.regenerate_candidate()

        with patch.object(self.api, "ready", side_effect=ready_with_regenerated_candidate):
            controller.reconcile(7)
        first = self.api.runs[0]["id"]
        head = self.api.pull["head"]["sha"]

        candidate = self.api.regenerate_candidate()
        controller.reconcile(7)
        self.assertNotIn(candidate, self.api.statuses)
        self.api.add_ci(cases)
        self.review("INCONCLUSIVE")
        controller.reconcile(7)
        second = self.api.runs[0]["id"]
        self.api.runs[0]["run_attempt"] = 2
        self.api.artifacts[second, f"echo-ci-{second}-2"] = {
            **self.api.artifacts[second, f"echo-ci-{second}-1"], "attempt": "2",
        }
        controller.reconcile(7)

        reviews = [entry["value"] for _, entry in controller.records(7, controller.comments(7)) if entry["kind"] == "review"]
        self.assertEqual([(item["ci"], item["ci_attempt"], item["verdict"]) for item in reviews], [(first, 2, "PASS")])
        self.assertEqual(self.invocations.count("reviewer"), 1)
        self.assertEqual(self.api.ready_calls, 1)
        self.assertEqual(self.api.statuses[head][0]["state"], "success")

    def test_follow_up_events_hold_during_unfinished_ci_then_complete_the_nominal_issue(self):
        approval = self.propose()
        signed = self.api.comment(7, PM, f"/echo approve {approval['hash']}")
        controller = self.controller({"issue": self.api.issue, "comment": signed}, "issue_comment")
        self.assertEqual(controller.discover(), [7])
        controller.reconcile(7, defer_assignment=True)
        controller.dispatch(7)
        controller.dispatch(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.api.add_pull()
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        first = self.controller({"workflow_run": self.api.runs[0]}, "workflow_run")
        self.assertEqual(first.discover(), [7])
        first.reconcile(7)
        self.assertEqual(len(self.api.pushes), 1)
        head = self.api.pull["head"]["sha"]
        self.review("PASS")
        self.api.add_ci({"acceptance": case("pass")}, meta={"status": "in_progress", "conclusion": None})
        event = self.controller({"workflow_run": self.api.runs[0], "action": "in_progress"}, "workflow_run")
        self.assertEqual(event.discover(), [7])
        event.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")
        self.assertNotIn("reviewer", self.invocations)
        self.api.runs[0].update(status="completed", conclusion="cancelled")
        event.reconcile(7)
        self.assertIn("rerun candidate CI", self.api.statuses[head][0]["description"])
        self.api.runs[0].update(conclusion="success")
        self.api.regenerate_candidate()
        event.reconcile(7)
        event.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "success")
        self.assertEqual(self.invocations.count("reviewer"), 1)
        count = len(self.api.statuses[head])
        self.api.pull.update(state="closed", merged=True)
        self.api.issue.update(state="closed")
        for _ in range(2):
            event.reconcile(7)
        self.assertEqual(self.api.issue["labels"], [])
        self.assertEqual(len(self.api.statuses[head]), count)
        self.assertEqual(len(self.api.pushes), 1)

    def test_governance_rechecks_exact_authorization_after_ci_read(self):
        self.governance_pull()
        controller = self.controller()
        original = controller.verify_head_status

        def verify_then_revoke(pull, ci, prior):
            live = original(pull, ci, prior)
            self.api.comments[8].clear()
            return live

        with patch.object(controller, "verify_head_status", side_effect=verify_then_revoke):
            controller.reconcile(-8)
        self.assertEqual([item["state"] for item in self.api.statuses[HEAD]], ["pending"])

    def test_closed_pr_event_holds_without_dispatch_and_ignores_stale_delivery(self):
        self.seeded_tests()
        self.api.pull.update(state="closed", merged=False)
        controller = self.controller({"action": "closed", "number": 8}, "pull_request_target")
        self.assertEqual(controller.discover(), [7])
        controller.reconcile(7)
        controller.dispatch(7)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:blocked"}])
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.api.pull["state"] = "open"
        self.assertEqual(controller.discover(), [])
        self.api.issue["labels"] = [{"name": "stage:test"}]
        controller.reconcile(7)
        self.assertEqual(self.api.issue["labels"], [{"name": "stage:test"}])

    def test_missing_evidence_and_transient_agent_failure_produce_controlled_states(self):
        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        controller = self.controller()
        head = self.api.pull["head"]["sha"]
        with patch.object(controller, "load_candidate_ci", side_effect=control.EvidenceUnavailable("Run 81 evidence unavailable")):
            controller.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "failure")
        self.assertIn("Run 81", self.api.statuses[head][0]["description"])
        with patch("control.invoke", side_effect=control.AgentFailure("reviewer", "review", "service", "Temporarily unavailable", True)):
            controller.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")
        self.assertTrue(self.api.pull["draft"])
        self.review("PASS")
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "success")

    def test_policy_refresh_chain_checks_every_signed_plan(self):
        controller = self.controller()
        base = self.propose()["plan"]
        first = control.digest(base)
        second = {**base, "snapshot": {**base["snapshot"], "policy": "v2"}, "continued_from": first}
        second_hash = control.digest(second)
        third = {**second, "snapshot": {**second["snapshot"], "policy": "v3"}, "continued_from": second_hash}
        events = [(100, {"kind": "approval", "value": {"plan": base, "hash": first}}),
                  (101, {"kind": "approval", "value": {"plan": second, "hash": second_hash}})]
        latest = {"plan": third, "hash": control.digest(third)}
        self.assertTrue(controller.policy_refresh_chain(latest, events, first))
        self.assertFalse(controller.policy_refresh_chain(latest, events[:1], first))
        latest["plan"] = {**third, "scope": [*third["scope"], "frontend/src/extra.ts"]}
        self.assertFalse(controller.policy_refresh_chain(latest, events, first))

    def governance_pull(self):
        self.api.add_pull()
        self.api.pull.update(body="Governance change", draft=False)
        self.api.trees[HEAD] = {".github/workflows/harness.yml": "# candidate"}
        self.api.comment(8, PM, f"/echo governance {HEAD}")
        self.api.add_ci({"passing": case("pass")})

    def test_governance_head_status_survives_candidate_regeneration_with_same_tree(self):
        self.governance_pull()
        controller = self.controller()
        tested = self.api.pull["merge_commit_sha"]
        self.api.pull["base"]["sha"] = "5" * 40  # Stale API field, current main is BASE.
        current = self.api.regenerate_candidate()
        controller.reconcile(-8)
        self.assertEqual(controller.ci(self.api.pull)["sha"], tested)
        self.assertEqual(controller.ci(self.api.pull)["base"], BASE)
        self.assertEqual(set(self.api.statuses), {HEAD})
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "success")
        self.assertNotEqual(tested, current)
        self.api.regenerate_candidate()
        controller.reconcile(-8)
        self.assertEqual(len(self.api.statuses[HEAD]), 1)

    def test_regeneration_with_a_different_tree_or_parents_invalidates_authorization(self):
        for change in ("tree", "parents"):
            with self.subTest(change=change):
                self.api = MemoryGitHub()
                self.governance_pull()
                controller = self.controller()
                controller.reconcile(-8)
                candidate = self.api.regenerate_candidate()
                if change == "tree":
                    self.api.trees[candidate] = {".github/workflows/harness.yml": "# different contents"}
                    with self.assertRaisesRegex(control.Invalid, "candidate parents or tree"):
                        controller.reconcile(-8)
                else:
                    self.api.merge_parents[candidate] = ("5" * 40, HEAD)
                    controller.reconcile(-8)
                self.assertIn(self.api.statuses[HEAD][0]["state"], {"failure", "pending"})
                self.assertNotIn(candidate, self.api.statuses)

    def test_head_success_requires_current_base_and_head_and_exact_governance_approval(self):
        self.governance_pull()
        controller = self.controller()
        controller.reconcile(-8)
        new_base = "5" * 40
        self.api.set_base(new_base)
        self.api.comparison = "behind"
        self.api.add_ci({"passing": case("pass")})
        refreshed = self.controller({"ref": "refs/heads/main"}, "push")
        self.assertEqual(refreshed.discover(), [-8])
        refreshed.reconcile(-8)
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "pending")
        self.api.comparison = "ahead"
        new_head = "6" * 40
        self.api.trees[new_head] = self.api.trees[HEAD]
        self.api.pull["head"]["sha"] = new_head
        self.api.set_base(new_base)
        self.api.add_ci({"passing": case("pass")})
        controller.reconcile(-8)
        self.assertEqual(self.api.statuses[new_head][0]["state"], "pending")

    def test_head_success_rejects_an_unverified_head_tree_or_status_app_rule(self):
        self.governance_pull()
        controller = self.controller()
        current = self.api.pull["merge_commit_sha"]
        self.api.trees[current] = {".github/workflows/harness.yml": "# merge tree differs from HEAD"}
        with self.assertRaisesRegex(control.Invalid, "tested HEAD tree"):
            controller.reconcile(-8)
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "failure")
        self.api.trees[current] = self.api.trees[HEAD]
        checks = self.api.status_rules[0]["parameters"]["required_status_checks"]
        checks[1]["integration_id"] = 9999
        with self.assertRaisesRegex(control.Invalid, "strict CI and the configured status App"):
            controller.reconcile(-8)
        checks[1]["integration_id"] = STATUS_APP
        self.api.status_rules[0]["parameters"]["strict_required_status_checks_policy"] = False
        with self.assertRaisesRegex(control.Invalid, "strict CI and the configured status App"):
            controller.reconcile(-8)
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "failure")
        self.assertNotIn(current, self.api.statuses)

    def test_shared_head_or_other_pr_ci_does_not_authorize_governance(self):
        self.governance_pull()
        controller = self.controller()
        run = self.api.runs[-1]
        pr = run["pull_requests"][0]
        pr["number"] = 9
        controller.reconcile(-8)
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "pending")
        pr["number"] = 8
        controller.reconcile(-8)
        other = deepcopy(self.api.pull)
        other.update(number=9)
        other["head"]["repo"]["full_name"] = "other/fork"
        self.api.other_pulls[9] = other
        with self.assertRaisesRegex(control.Invalid, "Another open PR claims this HEAD"):
            controller.reconcile(-8)
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "failure")
        del self.api.other_pulls[9]
        foreign_marker = f"https://github.com/{REPO}/actions/runs/50#echo-pr-9-previous"
        self.api.statuses[HEAD][0]["target_url"] = foreign_marker
        with self.assertRaisesRegex(control.Invalid, "HEAD was already used by another PR"):
            controller.reconcile(-8)
        self.assertEqual(self.api.statuses[HEAD][0]["target_url"], foreign_marker)

    def test_incomplete_or_contradictory_green_ci_cannot_authorize_head(self):
        for checks in (dict.fromkeys(control.QUALITY, 0), {**dict.fromkeys(control.QUALITY, 0), "jest": 1}):
            with self.subTest(checks=checks):
                self.api = MemoryGitHub()
                self.governance_pull()
                run = self.api.runs[0]["id"]
                self.api.artifacts[run, f"echo-ci-{run}-1"]["checks"] = checks
                with self.assertRaisesRegex(control.Invalid, "complete passing quality"):
                    self.controller().reconcile(-8)
                self.assertEqual(self.api.statuses[HEAD][0]["state"], "failure")

    def test_legacy_candidate_status_is_only_mirrored_when_it_already_exists(self):
        self.governance_pull()
        candidate = self.api.pull["merge_commit_sha"]
        self.api.post(f"statuses/{candidate}", {"state": "pending", "context": control.STATUS_CONTEXT})
        controller = self.controller()
        controller.reconcile(-8)
        self.assertEqual(self.api.statuses[candidate][0]["state"], "success")
        authorization = self.api.comments[8].pop()
        event = {"action": "deleted", "issue": {"number": 8, "pull_request": {"url": "https://example.test"}},
                 "comment": authorization}
        self.assertEqual(self.controller(event, "issue_comment").discover(), [-8])
        controller.reconcile(-8)
        self.assertEqual(self.api.statuses[candidate][0]["state"], "pending")
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "pending")
        candidate = self.api.regenerate_candidate()
        controller.reconcile(-8)
        self.assertNotIn(candidate, self.api.statuses)

    def test_bootstrap_requires_an_authenticated_legacy_success_on_tested_commit(self):
        self.governance_pull()
        controller = self.controller()
        tested = self.api.pull["merge_commit_sha"]
        next_candidate = self.api.regenerate_candidate()
        with self.assertRaisesRegex(control.Invalid, "prior governance success"):
            controller.bootstrap_governance_status(8, HEAD, BASE)
        legacy = self.api.post(f"statuses/{tested}", {
            "state": "success", "context": control.STATUS_CONTEXT, "description": control.GOVERNANCE_SUCCESS,
            "target_url": f"https://github.com/{REPO}/actions/runs/50",
        })
        legacy["creator"] = {"id": 123}
        with self.assertRaisesRegex(control.Invalid, "prior governance success"):
            controller.bootstrap_governance_status(8, HEAD, BASE, publish=True)
        legacy["creator"] = {"id": control.BOT_ID}
        controller.bootstrap_governance_status(8, HEAD, BASE)
        self.assertNotIn(HEAD, self.api.statuses)
        self.api.control_runs.remove(50)
        with self.assertRaisesRegex(control.Invalid, "successful controller run"):
            controller.bootstrap_governance_status(8, HEAD, BASE, publish=True)
        self.api.control_runs.add(50)
        controller.run_cache.clear()
        ci = controller.bootstrap_governance_status(8, HEAD, BASE, publish=True)
        self.assertEqual(ci["sha"], tested)
        self.assertEqual(self.api.statuses[HEAD][0]["state"], "success")
        self.assertNotIn(next_candidate, self.api.statuses)

    def test_changed_evidence_requires_a_fresh_review_and_negative_review_is_reused(self):
        self.seeded_tests()
        candidate = self.api.pull["merge_commit_sha"]
        head = self.api.pull["head"]["sha"]
        cases = {"acceptance": case("pass")}
        self.api.add_ci(cases)
        self.review("PASS")
        controller = self.controller()
        controller.reconcile(7)
        changed = {**cases, "new-observation": case("pass", APPLICATION, ())}
        self.api.add_ci(changed, meta={"head_sha": candidate})

        def verify_material(role, retrieved, material, files=None, manifest=None):
            self.assertEqual(role, "reviewer")
            self.assertEqual(self.api.statuses[head][0]["state"], "pending")
            self.assertEqual(material["test_results"], changed)
            self.assertTrue(all(result == 0 for result in material["check_exit_codes"].values()))
            return {"verdict": "INCONCLUSIVE", "references": [SPEC], "evidence": "Review of the new observation is incomplete."}

        with patch("control.invoke", side_effect=verify_material) as review:
            controller.reconcile(7)
            self.api.add_ci(changed)
            controller.reconcile(7)
            self.assertEqual(review.call_count, 1)
        reviews = [entry["value"] for _, entry in controller.records(7, controller.comments(7)) if entry["kind"] == "review"]
        self.assertEqual([item["verdict"] for item in reviews], ["PASS", "INCONCLUSIVE"])
        self.assertNotEqual(reviews[0]["ci_evidence_sha256"], reviews[1]["ci_evidence_sha256"])
        self.assertEqual(self.api.statuses[head][0]["state"], "failure")

    def test_negative_ci_completing_during_review_prevents_success(self):
        self.seeded_tests()
        cases = {"acceptance": case("pass")}
        self.api.add_ci(cases)
        head = self.api.pull["head"]["sha"]

        def review(role, retrieved, material, files=None, manifest=None):
            self.assertEqual(role, "reviewer")
            self.api.add_ci(cases, green=False, evidence={"checks": {**dict.fromkeys(control.QUALITY, 0), "browser": 2},
                                                        "check_failures": {"browser": "INFRASTRUCTURE"}})
            return {"verdict": "PASS", "references": [SPEC], "evidence": "The original run passed."}

        controller = self.controller()
        with patch("control.invoke", side_effect=review):
            controller.reconcile(7)
        self.assertEqual(self.api.ready_calls, 0)
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")
        controller.reconcile(7)
        self.assertEqual(self.api.statuses[head][0]["state"], "failure")

    def test_merge_and_issue_closure_during_review_do_not_block_main_or_the_closed_issue(self):
        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        self.api.issue["labels"].append({"name": "type:feature"})
        candidate = self.api.pull["merge_commit_sha"]
        integrated = object_id(candidate, "integrated")
        controller = self.controller()
        controller.control_revision = BASE

        def review(role, retrieved, material, files=None, manifest=None):
            self.assertEqual(role, "reviewer")
            self.api.pull.update(state="closed", merged=True, merge_commit_sha=integrated, draft=False)
            self.api.main_sha = integrated
            self.api.issue["state"] = "closed"
            return {"verdict": "INCONCLUSIVE", "references": [SPEC], "evidence": "The review was still running."}

        with patch("control.invoke", side_effect=review):
            controller.reconcile(7)
        self.assertEqual(self.api.issue["labels"], [{"name": "type:feature"}])
        self.assertEqual({sha: [item["state"] for item in statuses] for sha, statuses in self.api.statuses.items()},
                         {self.api.pull["head"]["sha"]: ["pending"]})
        self.assertEqual(self.api.ready_calls, 0)

    def test_candidate_closing_during_status_lookup_does_not_publish_a_status(self):
        self.api.add_pull()
        snapshot = deepcopy(self.api.pull)
        integrated = object_id(snapshot["merge_commit_sha"], "integrated")
        get = self.api.get

        def finish_during_lookup(endpoint):
            if endpoint.endswith("/statuses?per_page=30"):
                self.api.pull.update(state="closed", merged=True, merge_commit_sha=integrated)
                self.api.main_sha = integrated
            return get(endpoint)

        with patch.object(self.api, "get", side_effect=finish_during_lookup):
            self.controller().status(snapshot, "failure", "Harness authorization or evidence rejected")
        self.assertEqual(self.api.statuses, {})

    def test_post_merge_push_is_not_a_candidate_and_manual_reconcile_cleans_the_issue(self):
        self.seeded_tests()
        candidate = self.api.pull["merge_commit_sha"]
        integrated = object_id(candidate, "integrated")
        self.api.pull.update(state="closed", merged=True, merge_commit_sha=integrated, draft=False)
        self.api.main_sha = integrated
        self.api.issue.update(state="closed", labels=[{"name": "stage:blocked"}, {"name": "type:feature"}])
        self.api.post(f"statuses/{integrated}", {"state": "failure", "context": "echo-harness"})
        post_merge = {"workflow_run": {**self.api.runs[0], "event": "push", "head_sha": integrated}}
        self.assertEqual(self.controller(post_merge, "workflow_run").discover(), [])

        dispatch = self.controller({"sender": {"login": TM, "type": "User"}, "inputs": {"issue": "7"}}, "workflow_dispatch")
        self.assertEqual(dispatch.discover(), [7])
        dispatch.reconcile(7)
        dispatch.reconcile(7)
        self.assertEqual(self.api.issue["labels"], [{"name": "type:feature"}])
        self.assertEqual({sha: [item["state"] for item in statuses] for sha, statuses in self.api.statuses.items()},
                         {integrated: ["failure"]})
        self.assertNotIn("reviewer", self.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_merge_visible_before_linked_issue_closure_does_not_readmit_implementation(self):
        self.seeded_tests()
        self.api.pull.update(state="closed", merged=True, draft=False)
        self.api.issue["labels"] = [{"name": "stage:ready-to-implement"}]
        self.api.issue["assignees"] = []
        controller = self.controller()
        controller.dispatch(7)
        controller.reconcile(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(self.api.issue["labels"], [])
        self.assertNotIn("reviewer", self.invocations)

    def test_closing_an_issue_still_blocks_its_open_pull_request(self):
        self.seeded_tests()
        self.api.issue.update(state="closed", labels=[{"name": "stage:test"}])
        self.controller().reconcile(7)
        status = self.api.statuses[self.api.pull["head"]["sha"]][0]
        self.assertEqual((status["state"], status["description"]), ("failure", "Linked Issue closed"))
        self.assertEqual(self.api.issue["labels"], [])

    def test_reviewer_rejects_invented_citations_with_at_most_two_agent_attempts(self):
        self.seeded_tests()
        self.api.add_ci({"acceptance": case("pass")})
        self.responses["reviewer"] = {"verdict": "PASS", "references": ["TC_2.3"], "evidence": "The input passes."}
        controller = self.controller()
        with self.assertRaisesRegex(control.Invalid, "task.json.citations"):
            controller.reconcile(7)
        with self.assertRaisesRegex(control.Invalid, "retry limit reached"):
            controller.reconcile(7)
        self.assertEqual(self.invocations.count("reviewer"), 2)
        self.assertEqual(self.api.ready_calls, 0)

    def test_recovery_reuses_frozen_expectations_after_policy_refresh_with_unchanged_published_test(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            approval, first, _ = self.rejected_technical_replay(folder, report_failure=False)
            controller = self.controller()
            controller.policy = "refreshed-policy"
            old_head = self.api.pull["head"]["sha"]
            self.api.comment(7, PM, f"/echo refresh-plan {approval['hash']} {old_head}")
            controller.reconcile(7)
            events = controller.records(7, controller.comments(7))
            refreshed = [event["value"] for _, event in events if event["kind"] == "plan"][-1]
            self.api.comment(7, PM, f"/echo approve {refreshed['hash']}")
            controller.reconcile(7, preview=folder / "unauthorized.json")
            new_head = "9" * 40
            self.api.trees[new_head] = deepcopy(self.api.trees[old_head])
            self.api.parents[new_head] = old_head
            self.api.pull["head"]["sha"] = new_head
            self.api.set_base("6" * 40)
            run = self.api.runs[0]["id"]
            old_ci = self.api.artifacts[run, f"echo-ci-{run}-1"]
            self.api.add_ci(old_ci["cases"], green=False,
                            evidence={field: old_ci[field] for field in ("checks", "check_failures", "technical")})
            data = {"files": {TEST: REPAIRED}, "previous_proposal": first}
            self.authorize_recovery(refreshed, data)
            self.api.control_runs.add(51)
            with patch.dict(control.os.environ, {"GITHUB_RUN_ID": "51"}):
                controller = self.controller()
                controller.policy = "refreshed-policy"
                destination = folder / "recovery" / "proposal.json"
                controller.reconcile(7, preview=destination)
                recovered = json.loads(destination.read_text(encoding="utf-8"))
                self.assertEqual(recovered["head"], new_head)
                self.assertEqual(recovered["base"], "6" * 40)
                self.assertNotEqual(recovered["oracle"], first["oracle"])
                events = controller.records(7, controller.comments(7))
                oracles = [event["value"]["oracle"] for _, event in events if event["kind"] == "test-oracles"]
                self.assertEqual(oracles[-1]["oracles"], oracles[0]["oracles"])
                self.assertEqual(recovered["oracle"], oracles[-1]["sha256"])
            self.assertEqual(self.invocations.count("test-oracles"), 1)
            self.assertEqual(self.invocations.count("tester"), 2)

    def test_tester_retry_budget_stays_exhausted_until_the_exact_plan_is_reapproved(self):
        for mode in ("repair", "coverage"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
                self.api = MemoryGitHub()
                self.invocations.clear()
                approval = self.seeded_tests()
                head = self.api.pull["head"]["sha"]
                cases = {"f1": case("failure")} if mode == "repair" else {"old": case("pass", TEST, ())}
                self.api.add_ci(cases, green=mode == "coverage")
                self.diagnosis(("f1", "TEST_DEFECT"))
                self.responses["tester"] = {}
                dest = Path(output) / "proposal.json"
                for _ in range(2):
                    with self.assertRaises(control.AgentFailure):
                        self.controller().reconcile(7, preview=dest)
                self.api.add_ci(cases, green=mode == "coverage")
                with self.assertRaisesRegex(control.AgentFailure, r"\[blocked\]"):
                    self.controller().reconcile(7, preview=dest)
                self.assertEqual(self.invocations.count("tester"), 5)
                controller = self.controller()
                attempts = [entry["value"] for _, entry in controller.records(7, controller.comments(7))
                            if entry["kind"] == "agent-attempt" and entry["value"]["role"] == mode + "-tester"]
                self.assertEqual(len(attempts), control.AGENT_ATTEMPT_LIMIT)
                self.assertFalse(dest.exists())
                controller = self.controller()
                controller.policy = "refreshed-policy"
                self.api.comment(7, PM, f"/echo refresh-plan {approval['hash']} {head}")
                controller.reconcile(7, preview=dest)
                plans = [entry["value"] for _, entry in controller.records(7, controller.comments(7))
                         if entry["kind"] == "plan"]
                self.assertFalse(dest.exists())
                self.api.comment(7, TM, f"/echo approve {plans[-1]['hash']}")
                replacement = REPAIRED if mode == "repair" else ORIGINAL + REPAIRED
                self.responses["tester"] = {"files": {TEST: replacement}}
                controller.reconcile(7, preview=dest)
                proposal = json.loads(dest.read_text(encoding="utf-8"))
                self.assertEqual(proposal["head"], head)
                self.assertEqual(proposal["files"], {TEST: replacement})
                self.assertEqual(self.invocations.count("tester"), 6)
                self.assertEqual(len(self.api.pushes), 1)

    def prepare_test_repair(self, folder):
        self.seeded_tests()
        self.api.add_ci({"f1": case("failure"), "f2": case("failure", APPLICATION, ())}, green=False)
        self.diagnosis(("f1", "TEST_DEFECT"), ("f2", "IMPLEMENTATION_DEFECT"))
        self.responses["tester"] = {"files": {TEST: REPAIRED}}
        with contextlib.redirect_stdout(StringIO()):
            self.controller().reconcile(7, preview=folder / "proposal.json")
        self.assertIn({"name": "stage:fix-tests"}, self.api.pull["labels"])
        self.assertEqual(len(self.api.pushes), 1)
        (folder / "evidence.json").write_text(json.dumps({
            "schema": 1, "sha": self.api.pull["merge_commit_sha"], "head": self.api.pull["head"]["sha"],
            "base": self.api.main_sha, "run_id": "50", "attempt": "1",
            "green": False, "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0),
            "cases": {"f1": case("pass"), "f2": case("failure", APPLICATION, ())},
        }), encoding="utf-8")

    def blocked_triage(self, folder):
        self.seeded_tests()
        self.api.add_ci({"f1": case("failure")}, green=False)
        self.diagnosis(("f1", "INCONCLUSIVE"))
        controller = self.controller()
        controller.reconcile(7, preview=folder / "proposal.json")
        decisions = [event["value"] for _, event in controller.records(7, controller.comments(7))
                     if event["kind"] == "triage"]
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["route"], "HUMAN_REVIEW")
        return decisions[0]["key"]

    def confirm_case_diagnosis(self, key, *, actor=TM, updated=None, path=TEST):
        diagnosis = {"failures": [{"id": "f1", "kind": "TEST_DEFECT", "confidence": "HIGH",
                                  "files": [path], "reference": SPEC,
                                  "evidence": "The expected constant is outside the approved observation."}]}
        self.api.comment(7, actor, f"/echo confirm-triage {key}\n```json\n{json.dumps(diagnosis)}\n```",
                         updated=updated)

    def test_authorized_confirmation_can_resume_inconclusive_triage_without_a_second_agent(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            key = self.blocked_triage(folder)
            controller = self.controller()
            proposal_file = folder / "proposal.json"
            self.confirm_case_diagnosis(key, actor="outsider")
            self.confirm_case_diagnosis(key, updated="edited")
            self.confirm_case_diagnosis("0" * 64)
            controller.reconcile(7, preview=proposal_file)
            self.assertFalse(proposal_file.exists())
            self.confirm_case_diagnosis(key, path=APPLICATION)
            with self.assertRaisesRegex(control.Invalid, "requires a supported defect diagnosis"):
                controller.reconcile(7, preview=proposal_file)
            self.assertFalse(proposal_file.exists())
            self.confirm_case_diagnosis(key)
            self.responses["tester"] = {"files": {TEST: REPAIRED}}
            controller.reconcile(7, preview=proposal_file)
            proposal = json.loads(proposal_file.read_text(encoding="utf-8"))
            self.assertEqual(proposal["targets"], ["f1"])
            self.assertEqual(set(proposal["files"]), {TEST})
            self.assertEqual(self.invocations.count("triage"), 1)
            self.assertEqual(len(self.api.pushes), 1)
            records = [event["value"] for _, event in controller.records(7, controller.comments(7))
                       if event["kind"] == "triage"]
            self.assertEqual([item["route"] for item in records], ["HUMAN_REVIEW", "TEST_REPAIR"])
            self.assertEqual(records[1]["confirmation"]["actor"], TM)

    def test_confirm_triage_cannot_override_a_policy_diagnosis(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            self.seeded_tests()
            self.api.add_ci({"f1": case("failure")}, green=False)
            self.diagnosis(("f1", "POLICY"))
            controller = self.controller()
            preview = folder / "proposal.json"
            controller.reconcile(7, preview=preview)
            signed, = [event["value"] for _, event in controller.records(7, controller.comments(7))
                       if event["kind"] == "triage"]
            self.confirm_case_diagnosis(signed["key"])
            controller.reconcile(7, preview=preview)
            self.assertFalse(preview.exists())
            self.assertEqual(len(self.api.pushes), 1)

    def test_revoked_triage_confirmation_blocks_publication_before_audit(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            key = self.blocked_triage(folder)
            self.confirm_case_diagnosis(key)
            self.responses["tester"] = {"files": {TEST: REPAIRED}}
            controller = self.controller()
            controller.reconcile(7, preview=folder / "proposal.json")
            after = {"schema": 1, "sha": self.api.pull["merge_commit_sha"], "head": self.api.pull["head"]["sha"],
                     "base": self.api.main_sha, "run_id": "50", "attempt": "1", "green": True,
                     "checks": dict.fromkeys(control.QUALITY | {"jest"}, 0), "cases": {"f1": case("pass")}}
            (folder / "evidence.json").write_text(json.dumps(after), encoding="utf-8")
            self.api.permissions[TM] = "read"
            with self.assertRaisesRegex(control.Invalid, "confirmation is no longer authorized"):
                controller.reconcile(7, result=folder)
            self.assertNotIn("test-repair-auditor", self.invocations)
            self.assertEqual(len(self.api.pushes), 1)

    def test_known_independent_repair_waits_for_a_replay_lane(self):
        self.seeded_tests()
        self.api.add_ci({"f1": case("failure")}, green=False)
        self.diagnosis(("f1", "TEST_DEFECT"))
        self.controller().reconcile(7)
        head = self.api.pull["head"]["sha"]
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")
        self.assertNotIn({"name": "stage:blocked"}, self.api.issue["labels"])
        self.assertEqual(len(self.api.pushes), 1)

    def test_triage_gets_available_frozen_oracle_without_creating_one_for_application_failures(self):
        self.approved_pull()
        self.api.add_ci({"implementation-case": case("failure", APPLICATION, ())}, green=False)
        self.diagnosis(("implementation-case", "IMPLEMENTATION_DEFECT"))

        def verify_task(role, retrieved, material, files=None, manifest=None):
            self.assertEqual(role, "triage")
            self.assertIsNone(material["oracle"])
            self.assertEqual(material["verification_scope"]["prescribed_cases"], ["TC_2.3"])
            return self.reply(role, retrieved, material, files, manifest)

        with patch("control.invoke", side_effect=verify_task):
            self.controller().reconcile(7)
        self.assertEqual(self.invocations.count("triage"), 1)
        self.assertNotIn("test-oracles", self.invocations)

    def test_mixed_failures_publish_test_only_partial_repair_after_pass_audit(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            self.prepare_test_repair(folder)
            controller = self.controller()
            controller.record(7, "triage", {"key": "older-candidate", "route": "TEST_REPAIR",
                              "failures": [{"id": "f1", "kind": "TEST_DEFECT", "evidence": "Obsolete finding"}]},
                              "Diagnosis from an older candidate.")
            self.responses["test-repair-auditor"] = {
                "verdict": "PASS", "references": [SPEC], "evidence": "Oracle unchanged as observed in the test.",
            }

            def audit_task(role, retrieved, material, files=None, manifest=None):
                if role == "test-repair-auditor":
                    self.assertEqual(material["diagnosis"]["triage_findings_before"], [{
                        "id": "f1", "kind": "TEST_DEFECT", "files": [TEST],
                        "evidence": "The synthetic case reproduces the observed defect.", "reference": SPEC,
                    }])
                    self.assertEqual(material["before_ci"]["test_executions"]["f2"]["status"], "failure")
                    self.assertEqual(material["current_replay"]["test_executions"]["f2"]["status"], "failure")
                return self.reply(role, retrieved, material, files, manifest)

            with patch("control.invoke", side_effect=audit_task):
                controller.reconcile(7, result=folder)
        self.assertEqual(len(self.api.pushes), 2)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][TEST], REPAIRED)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][APPLICATION], self.api.trees[HEAD][APPLICATION])
        self.assertFalse(self.api.comments[8])
        self.assertEqual(self.api.ready_calls, 0)

    def test_rejected_audit_does_not_publish_test_repair(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            self.prepare_test_repair(folder)
            self.responses["test-repair-auditor"] = {
                "verdict": "CHANGES_REQUESTED", "references": [SPEC], "evidence": "Oracle equivalence not proven.",
            }
            with self.assertRaisesRegex(control.Invalid, "approved oracle"):
                self.controller().reconcile(7, result=folder)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "failure")

    def test_rejected_semantic_repair_can_replay_a_new_authorized_patch_once(self):
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            folder = Path(output)
            self.prepare_test_repair(folder)
            controller = self.controller()
            proposal = json.loads((folder / "proposal.json").read_text(encoding="utf-8"))
            after = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
            self.responses["test-repair-auditor"] = {
                "verdict": "CHANGES_REQUESTED", "references": [SPEC], "evidence": "Rework the assertion.",
            }
            with self.assertRaises(control.OperationBlocked):
                controller.reconcile(7, result=folder)
            self.api.control_attempts[(50, 1)] = "completed"
            events = controller.records(7, controller.comments(7))
            approved = next(item["value"] for _, item in events if item["kind"] == "approval")
            corrected = ORIGINAL.replace("toBe(true)", "toEqual(true)")
            payload = {"files": {TEST: corrected}, "previous_proposal": proposal}
            dest = folder / "recovery" / "proposal.json"
            self.authorize_recovery(approved, payload, actor="outsider")
            controller.reconcile(7, preview=dest)
            self.assertFalse(dest.exists())
            self.authorize_recovery(approved, payload, actor=TM)
            self.api.control_runs.add(51)
            controller = self.controller()
            controller.run_id = 51
            controller.reconcile(7, preview=dest)
            recovered = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(recovered["files"], {TEST: corrected})
            self.assertEqual(recovered["oracle"], proposal["oracle"])
            self.assertEqual(recovered["targets"], proposal["targets"])
            self.assertEqual(len(self.api.pushes), 1)
            (dest.parent / "evidence.json").write_text(json.dumps({**after, "run_id": "51"}), encoding="utf-8")
            self.responses["test-repair-auditor"]["verdict"] = "PASS"
            controller.reconcile(7, result=dest.parent)
            audits = [event["value"] for _, event in controller.records(7, controller.comments(7))
                      if event["kind"] == "audit"]
            self.assertEqual([item["verdict"] for item in audits], ["CHANGES_REQUESTED", "PASS"])
            self.assertNotEqual(audits[0]["proposal"], audits[1]["proposal"])
            self.assertEqual(len(self.api.pushes), 2)

    def test_tampered_test_repair_target_is_rejected_before_audit(self):
        with tempfile.TemporaryDirectory() as output:
            folder = Path(output)
            self.prepare_test_repair(folder)
            proposal_file = folder / "proposal.json"
            proposal = json.loads(proposal_file.read_text(encoding="utf-8"))
            proposal["targets"] = ["f2"]
            proposal_file.write_text(json.dumps(proposal), encoding="utf-8")
            with self.assertRaisesRegex(control.Invalid, "invalidated"):
                self.controller().reconcile(7, result=folder)
        self.assertNotIn("test-repair-auditor", self.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_editing_the_issue_or_policy_invalidates_success_for_unchanged_candidate(self):
        for change in ("issue", "policy"):
            with self.subTest(change=change):
                self.api = MemoryGitHub()
                self.seeded_tests()
                self.api.add_ci({"acceptance": case("pass")})
                self.review("PASS")
                controller = self.controller()
                controller.reconcile(7)
                head = self.api.pull["head"]["sha"]
                if change == "issue":
                    self.api.issue["body"] += "\nMaterial edit"
                else:
                    controller.policy = "updated-policy"
                controller.reconcile(7)
                self.assertEqual(self.api.statuses[head][0]["state"], "failure")
                self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])

    def test_new_independent_blob_cannot_pass_and_recovery_restores_signed_publication(self):
        self.seeded_tests()
        signed = self.api.pull["head"]["sha"]
        unauthorized = object_id(signed, REPAIRED)
        self.api.trees[unauthorized] = {**self.api.trees[signed], TEST: REPAIRED}
        self.api.parents[unauthorized] = signed
        self.api.pull["head"]["sha"] = unauthorized
        self.api.set_base(BASE)
        self.api.add_ci({"acceptance": case("pass")})
        self.controller().reconcile(7)
        self.assertNotIn("reviewer", self.invocations)
        self.assertEqual(self.api.statuses[unauthorized][0]["state"], "failure")
        self.assertEqual(self.api.trees[self.api.pushes[-1]], self.api.trees[signed])

    def test_only_unauthorized_independent_addition_is_removed_and_no_agent_is_called(self):
        self.approved_pull()
        self.api.trees[HEAD][TEST] = ORIGINAL
        self.controller().reconcile(7)
        self.assertEqual(self.api.trees[self.api.pushes[-1]], {APPLICATION: self.api.trees[HEAD][APPLICATION]})
        self.assertEqual(self.invocations, ["planner"])

    def test_scope_recovery_does_not_overwrite_a_concurrent_head(self):
        self.approved_pull()
        self.api.trees[HEAD][TEST] = ORIGINAL
        restore = self.api.restore_independent_commit

        def move_head(*args):
            prepared = restore(*args)
            concurrent = object_id(HEAD, "another writer")
            self.api.trees[concurrent] = {**self.api.trees[HEAD], APPLICATION: "export const example = 3;\n"}
            self.api.parents[concurrent] = HEAD
            self.api.pull["head"]["sha"] = concurrent
            self.api.set_base(BASE)
            return prepared

        with patch.object(self.api, "restore_independent_commit", side_effect=move_head):
            with self.assertRaisesRegex(control.Invalid, "Branch changed"):
                self.controller().reconcile(7)
        self.assertEqual(self.api.pushes, [])
        self.assertEqual(self.api.trees[self.api.pull["head"]["sha"]][APPLICATION], "export const example = 3;\n")

    def test_planner_receives_authority_and_a_wrong_test_root_is_diagnosed(self):
        blocked_path = "frontend/tests/bootstrap/home-responsive.test.tsx"
        from model import PLAN_READY_FIELDS

        frozen = self.propose()["plan"]
        expected = {field: frozen[field] for field in PLAN_READY_FIELDS}
        issue = self.api.get("issues/7")
        attempts = []

        def rejected_plan(role, text, task, manifest):
            attempts.append(task.get("correction"))
            guide = task["path_authority"]
            self.assertIn("backend/src/main/resources/db/migration/", guide["scope"])
            self.assertIn("contracts/openapi.yaml", guide["scope"])
            self.assertIn("backend/src/test/resources/independent/fixtures/", guide["independent_scope"])
            return {**expected, "independent_scope": [blocked_path]}

        controller = self.controller()
        with patch("control.invoke", side_effect=rejected_plan):
            with self.assertRaisesRegex(control.AgentFailure, r"planner/planning.*independent_scope\[0\].*different authority"):
                controller.propose(issue, controller.plan_context(issue))
        self.assertIsNone(attempts[0])
        self.assertIn("independent_scope[0]", attempts[1])

    def test_historical_plan_does_not_block_a_current_ready_plan_and_ci_wakes_governance(self):
        approved = self.propose()
        controller = self.controller()
        old = {**approved["plan"], "snapshot": {**approved["plan"]["snapshot"], "policy": "old"}}
        controller.record(7, "plan", {"hash": control.digest(old), "request": 999, "plan": old}, "Obsolete plan")
        controller.reconcile(7)
        controller.reconcile(7)
        self.assertIn({"name": "stage:awaiting-approval"}, self.api.issue["labels"])
        self.api.add_pull()
        self.api.pull.update(body="Governance change", draft=False)
        self.api.trees[HEAD] = {".github/workflows/harness.yml": "# candidate"}
        self.api.comment(8, TM, f"/echo governance {HEAD}")
        self.api.add_ci({"passing": case("pass")}, meta={"head_sha": self.api.pull["merge_commit_sha"]})
        controller.reconcile(-8)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "pending")
        self.api.comment(8, PM, f"/echo governance {HEAD}")
        event = self.controller({"workflow_run": self.api.runs[0]}, "workflow_run")
        self.assertEqual(event.discover(), [-8])
        event.reconcile(-8)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "success")

    def test_refresh_rebinds_exhausted_oracle_budget_to_exact_reapproved_draft(self):
        original = self.approved_pull()
        controller = self.controller()
        self.api.add_ci({"implementation-case": case("pass", APPLICATION, ())})
        self.responses["tester"] = {"files": {TEST: ORIGINAL}}
        with patch("control.oracle_plan", side_effect=control.AgentFailure("tester", "oracle", "response-contract", "Invalid source", True)) as invoke:
            for attempt, stage in enumerate(("stage:test", "stage:blocked")):
                with self.assertRaises(control.Invalid):
                    controller.reconcile(7)
                self.assertIn({"name": stage}, self.api.issue["labels"])
                self.assertEqual(invoke.call_args.kwargs["correction"], "Invalid source" if attempt else None)
            with self.assertRaises(control.Invalid):
                controller.reconcile(7)
            self.assertEqual(invoke.call_count, 2)
        controller.policy = "fixed-oracle-contract"
        command = f"/echo refresh-plan {original['hash']} {HEAD}"
        self.api.comment(7, "visitor", command)
        controller.reconcile(7)
        self.assertIn({"name": "stage:blocked"}, self.api.issue["labels"])
        self.api.comment(7, TM, command)
        controller.reconcile(7)
        controller.reconcile(7)
        events = controller.records(7, controller.comments(7))
        plans = [entry["value"] for _, entry in events if entry["kind"] == "plan"]
        self.assertEqual(len(plans), 2)
        refreshed = plans[-1]
        self.assertEqual(refreshed["plan"]["scope"], original["plan"]["scope"])
        self.assertEqual(refreshed["plan"]["resume_head"], HEAD)
        self.api.comment(7, TM, f"/echo approve {refreshed['hash']}")
        controller.reconcile(7)
        self.assertEqual(len(self.api.assignments), 1)
        self.assertEqual(len(self.api.pushes), 1)
        events = controller.records(7, controller.comments(7))
        self.assertEqual(sum(row["kind"] == "agent-attempt" and row["value"]["role"] == "test-oracles" for _, row in events), 3)

    def test_missing_prescribed_case_does_not_mark_ready(self):
        self.seeded_tests()
        self.api.add_ci({"unmapped": case("pass", TEST, ())})
        with self.assertRaisesRegex(control.Invalid, "TC_2.3"):
            self.controller().reconcile(7)
        self.assertNotIn("reviewer", self.invocations)
        self.assertEqual(self.api.ready_calls, 0)

    def test_pr_link_and_trigger_authorization(self):
        self.api.add_pull()
        issue = {"number": 8, "pull_request": {"url": "https://example.invalid/pr/8"}}
        comment = {"body": "/echo governance ignored", "user": {"login": PM, "type": "User"}}
        event = {"issue": issue, "comment": comment}
        self.assertEqual(self.controller(event, "issue_comment").discover(), [7])
        self.api.pull["body"] = "Fixes #7 and closes #9"
        self.assertEqual(self.controller(event, "issue_comment").discover(), [-8])
        comment["user"]["login"] = "visitor"
        self.assertEqual(self.controller(event, "issue_comment").discover(), [])
        self.api.pull["head"]["repo"]["full_name"] = "visitor/fork"
        comment["user"]["login"] = PM
        self.assertEqual(self.controller(event, "issue_comment").discover(), [])

    def test_ordinary_commands_use_effective_repository_permissions(self):
        with patch.dict(control.os.environ, {"ECHO_PM_USERS": ""}):
            plan = self.propose()
            command = f"/echo approve {plan['hash']}"
            comment = self.api.comment(7, "reader", command)
            event = {"issue": self.api.issue, "comment": comment}
            self.assertEqual(self.controller(event, "issue_comment").discover(), [])
            self.controller().reconcile(7)
            self.assertFalse(self.api.assignments)
            comment = self.api.comment(7, TM, command)
            self.assertEqual(self.controller({**event, "comment": comment}, "issue_comment").discover(), [7])
            self.controller().reconcile(7, defer_assignment=True)
            self.api.permissions[TM] = "read"
            self.controller().dispatch(7)
            self.assertFalse(self.api.assignments)

    def test_two_open_prs_cannot_reuse_one_approved_issue(self):
        self.approved_pull()
        other = deepcopy(self.api.pull)
        other.update({"number": 9, "merge_commit_sha": "5" * 40})
        self.api.other_pulls[9] = other
        with self.assertRaisesRegex(control.Invalid, "More than one open PR"):
            self.controller().reconcile(7)
        self.assertEqual(self.api.statuses[self.api.pull["head"]["sha"]][0]["state"], "failure")
        self.assertEqual(self.api.statuses[other["head"]["sha"]][0]["state"], "failure")
        self.assertEqual(self.api.pushes, [])

    def test_dependency_latest_closure_requires_actual_integrated_closer(self):
        approved = self.propose()
        approved["plan"]["dependencies"] = [{"kind": "integration", "issue": 9}]
        controller = self.controller()
        sha = "5" * 40
        self.api.other_issues[9] = {"number": 9, "state": "closed", "state_reason": "completed", "labels": []}
        self.api.issue_events[9] = [
            {"event": "closed", "id": 8, "commit_id": "4" * 40},
            {"event": "reopened", "id": 9},
            {"event": "closed", "id": 10, "commit_id": None, "created_at": STAMP},
        ]
        closure = {"state": "CLOSED", "stateReason": "COMPLETED", "event": {
            "createdAt": STAMP, "closer": {"__typename": "PullRequest", "number": 10,
                "merged": True, "baseRefName": "main", "mergeCommit": {"oid": sha},
                "repository": {"nameWithOwner": REPO}}}}
        self.api.issue_closures[9] = closure
        with patch.object(self.api, "get", wraps=self.api.get) as get:
            controller.check_dependencies(self.api.issue, approved)
            get.assert_any_call(f"compare/{sha}...main")
        for update in (
                {"merged": False}, {"baseRefName": "develop"},
                {"repository": {"nameWithOwner": "other/repo"}},
                {"mergeCommit": None}, {"mergeCommit": {"oid": "invalid"}}):
            with self.subTest(update=update):
                bad = deepcopy(closure)
                bad["event"]["closer"].update(update)
                self.api.issue_closures[9] = bad
                with self.assertRaisesRegex(control.AdmissionWait, "lacks integrated Git evidence"):
                    controller.check_dependencies(self.api.issue, approved)
        for bad in (
                {**closure, "state": "OPEN"}, {**closure, "stateReason": "NOT_PLANNED"},
                {**closure, "event": None},
                {**closure, "event": {"createdAt": STAMP, "closer": None}},
                {**closure, "event": {**closure["event"], "createdAt": "2026-11-30T00:00:00Z"}}):
            self.api.issue_closures[9] = bad
            with self.assertRaisesRegex(control.AdmissionWait, "lacks integrated Git evidence"):
                controller.check_dependencies(self.api.issue, approved)
        self.api.issue_closures[9] = closure
        for status in ("behind", "diverged"):
            self.api.comparison = status
            with self.assertRaisesRegex(control.AdmissionWait, "not integrated"):
                controller.check_dependencies(self.api.issue, approved)
        self.api.comparison = "ahead"
        original_get = self.api.get
        # A contradictory compare response cannot authorize admission.
        for comparison in ({"status": "ahead", "behind_by": 0, "merge_base_commit": {"sha": BASE}},
                           {"status": "ahead", "behind_by": 1, "merge_base_commit": {"sha": sha}}):
            with patch.object(self.api, "get", side_effect=lambda path: (
                    comparison if path.startswith("compare/") else original_get(path))):
                with self.assertRaisesRegex(control.AdmissionWait, "not integrated"):
                    controller.check_dependencies(self.api.issue, approved)
        self.api.issue_closures[9] = {**closure, "event": {"createdAt": STAMP,
            "closer": {"__typename": "Commit", "oid": sha}}}
        controller.check_dependencies(self.api.issue, approved)
        self.api.issue_events[9].append({"event": "reopened", "id": 11})
        with self.assertRaisesRegex(control.AdmissionWait, "lacks integrated Git evidence"):
            controller.check_dependencies(self.api.issue, approved)

    def test_dependency_requires_integrated_git_evidence_and_scope_conflict_is_distinct(self):
        approved = self.propose()
        approved["plan"]["dependencies"] = [{"kind": "integration", "issue": 9}]
        controller = self.controller()
        self.api.other_issues[9] = {"number": 9, "state": "open", "labels": []}
        with self.assertRaisesRegex(control.Invalid, "not completed"):
            controller.check_dependencies(self.api.issue, approved)
        self.api.other_issues[9].update({"state": "closed", "state_reason": "completed"})
        with self.assertRaisesRegex(control.Invalid, "lacks integrated Git evidence"):
            controller.check_dependencies(self.api.issue, approved)
        self.api.issue_events[9] = [{"event": "closed", "id": 9, "commit_id": "5" * 40}]
        self.api.comparison = "diverged"
        with self.assertRaisesRegex(control.Invalid, "not integrated"):
            controller.check_dependencies(self.api.issue, approved)
        self.api.comparison = "ahead"
        controller.check_dependencies(self.api.issue, approved)
        approved["plan"]["dependencies"][0]["kind"] = "scope"
        self.api.other_issues[9]["state"] = "open"
        controller.check_dependencies(self.api.issue, approved)
        self.api.other_issues[9]["labels"] = [{"name": "stage:implementing"}]
        with self.assertRaisesRegex(control.Invalid, "Scope conflict"):
            controller.check_dependencies(self.api.issue, approved)


if __name__ == "__main__":
    unittest.main()
