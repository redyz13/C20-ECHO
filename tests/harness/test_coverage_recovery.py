"""Exercise the additive Independent Tester path after a green but incomplete CI run."""

import contextlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import test_flow as flow
import preview
from model import (COVERAGE_ADDITION_LIMIT, TEST_DIFF_LIMIT, Invalid,
                   coverage_additions, coverage_progress, response_contract)


NEW = "frontend/tests/independent/extra.test.ts"
PRIOR = "test('existing check', () => expect(true).toBe(true));\n"
ADDED = "test('TC_2.3', () => expect(1).toBe(1));\n"


class CoverageRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = flow.ControllerFlowTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.api = self.fixture.api
        self.controller = self.fixture.controller()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.proposal = self.folder / "proposal.json"

    def seed_missing(self, new_file=False):
        def planner_with_extra_path(role, *args, **kwargs):
            result = self.fixture.reply(role, *args, **kwargs)
            if role == "planner" and new_file:
                result["independent_scope"].append(NEW)
            return result

        with patch("control.invoke", side_effect=planner_with_extra_path):
            self.fixture.approved_pull()
        self.api.add_ci({"implementation": flow.case("pass", flow.APPLICATION, ())})
        self.fixture.responses["tester"] = {"files": {flow.TEST: PRIOR}}
        self.controller.reconcile(7)
        self.api.add_ci({"old": flow.case("pass", flow.TEST, ())})
        self.fixture.responses["tester"] = {"files": {NEW: ADDED} if new_file else {flow.TEST: PRIOR + ADDED}}

    def start_replay(self):
        with contextlib.redirect_stdout(StringIO()) as output:
            self.controller.reconcile(7, preview=self.proposal)
        self.assertIn("preview=true", output.getvalue())
        return json.loads(self.proposal.read_text(encoding="utf-8"))

    def result(self, path=flow.TEST, **changed):
        data = {"schema": 1, "green": True, "sha": self.api.pull["merge_commit_sha"],
                "head": self.api.pull["head"]["sha"], "base": self.api.main_sha,
                "run_id": "50", "attempt": "1", "checks": dict.fromkeys(flow.control.QUALITY | {"jest"}, 0),
                "cases": {"old": flow.case("pass", flow.TEST, ()), "added": flow.case("pass", path)}, **changed}
        (self.folder / "evidence.json").write_text(json.dumps(data), encoding="utf-8")
        return data

    def approve_audit(self):
        self.fixture.responses["test-repair-auditor"] = {
            "verdict": "PASS", "references": [flow.SPEC], "evidence": "Added a test for the frozen case.",
        }

    def test_existing_file_expansion_is_checked_then_published_and_requires_fresh_ci(self):
        self.seed_missing()
        proposal = self.start_replay()
        self.assertEqual(proposal["targets"], ["TC_2.3"])
        self.assertEqual(proposal["new_files"], [])
        self.assertEqual(self.fixture.invocations.count("test-oracles"), 1)
        self.assertEqual(len(self.api.pushes), 1)
        self.assertTrue(self.api.pull["draft"])
        self.approve_audit()
        evidence = self.result()
        self.controller.reconcile(7, result=self.folder)
        self.assertEqual(len(self.api.pushes), 2)
        self.assertTrue(self.api.pull["draft"])
        self.assertEqual(self.api.trees[self.api.pushes[-1]][flow.TEST], PRIOR + ADDED)
        self.api.add_ci(evidence["cases"])
        self.fixture.review("PASS")
        self.controller.reconcile(7)
        self.assertFalse(self.api.pull["draft"])
        self.assertEqual(self.fixture.invocations.count("test-oracles"), 1)

    def test_replay_can_add_at_an_unused_exact_authorized_path(self):
        self.seed_missing(new_file=True)
        self.assertEqual(self.start_replay()["new_files"], [NEW])
        self.approve_audit()
        self.result(path=NEW)
        self.controller.reconcile(7, result=self.folder)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][NEW], ADDED)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][flow.TEST], PRIOR)

    def test_coverage_with_passing_new_execution_retries_owned_type_failure(self):
        self.seed_missing(new_file=True)
        proposal = self.start_replay()
        after = self.result(path=NEW, green=False, checks={**dict.fromkeys(flow.control.QUALITY | {"jest"}, 0), "types": 2},
                            check_failures={"types": "TYPE_CHECK"},
                            technical={"types": {"files": [NEW], "codes": ["TS2352"]}})
        self.api.replay_jobs[(50, 1)] = "failure"
        self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": after}
        self.controller.reconcile(7, result=self.folder)
        self.assertIn({"name": "stage:test"}, self.api.issue["labels"])
        self.assertEqual(len(self.api.pushes), 1)
        self.assertNotIn("test-repair-auditor", self.fixture.invocations)

        retry = ADDED.replace("expect(1)", "expect(Number(1))")
        self.fixture.responses["tester"] = {"files": {NEW: retry}}
        self.api.control_runs.add(51)
        with patch.dict(flow.control.os.environ, {"GITHUB_RUN_ID": "51"}):
            self.controller = self.fixture.controller()
            second = self.start_replay()
            self.assertEqual(second["files"], {NEW: retry})
            self.assertEqual(second["new_files"], [NEW])
            self.assertEqual(second["oracle"], proposal["oracle"])
            self.assertEqual(second["replay_feedback"]["evidence_sha256"], flow.control.digest(after))
            self.approve_audit()
            self.result(path=NEW, run_id="51")
            self.controller.reconcile(7, result=self.folder)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][NEW], retry)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][flow.TEST], PRIOR)
        self.assertEqual(self.fixture.invocations.count("test-repair-auditor"), 1)

    def test_human_coverage_after_two_failed_automatic_replays(self):
        self.seed_missing(new_file=True)
        first = self.start_replay()
        failure = dict(green=False, checks={**dict.fromkeys(flow.control.QUALITY | {"jest"}, 0), "types": 2},
                       check_failures={"types": "TYPE_CHECK"},
                       technical={"types": {"files": [NEW], "codes": ["TS2352"]}})
        after = self.result(path=NEW, **failure)
        self.api.replay_jobs[(50, 1)] = "failure"
        self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": first, "evidence.json": after}
        self.controller.reconcile(7, result=self.folder)
        self.fixture.responses["tester"] = {"files": {NEW: ADDED.replace("expect(1)", "expect(Number(1))")}}
        self.api.control_runs.add(51)
        with patch.dict(flow.control.os.environ, {"GITHUB_RUN_ID": "51"}):
            self.controller = self.fixture.controller()
            second = self.start_replay()
            after = self.result(path=NEW, run_id="51", **failure)
            self.api.replay_jobs[(51, 1)] = "failure"
            self.api.artifacts[51, "echo-result-7-1"] = {"proposal.json": second, "evidence.json": after}
            with self.assertRaises(flow.control.OperationBlocked):
                self.controller.reconcile(7, result=self.folder)
        events = self.controller.records(7, self.controller.comments(7))
        self.assertEqual(sum(self.controller.charges_test_preview(e, 8) for _, e in events), 2)
        approved = next(e["value"] for _, e in events if e["kind"] == "approval")
        head = self.api.pull["head"]["sha"]
        human = ADDED.replace("toBe(1)", "toEqual(1)")
        self.api.comment(7, flow.TM, f"/echo recover-tests {approved['hash']} {head} current\n```json\n"
                         + json.dumps({"files": {NEW: human}}) + "\n```")
        self.api.control_runs.add(52)
        automatic = self.fixture.invocations.count("tester")
        with patch.dict(flow.control.os.environ, {"GITHUB_RUN_ID": "52"}):
            self.controller = self.fixture.controller()
            third = self.start_replay()
            self.assertEqual(third["files"], {NEW: human})
            self.assertEqual(third["oracle"], first["oracle"])
            self.assertEqual(third["human_recovery"]["actor"], flow.TM)
            self.assertEqual(self.fixture.invocations.count("tester"), automatic)
            events = self.controller.records(7, self.controller.comments(7))
            self.assertEqual(sum(self.controller.charges_test_preview(e, 8) for _, e in events), 2)
            self.approve_audit()
            self.result(path=NEW, run_id="52")
            self.controller.reconcile(7, result=self.folder)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][NEW], human)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][flow.TEST], PRIOR)
        self.assertTrue(self.api.pull["draft"])
        self.assertEqual(self.fixture.invocations.count("test-repair-auditor"), 1)

    def test_coverage_does_not_repeat_without_passing_missing_obligation(self):
        self.seed_missing()
        self.start_replay()
        self.result(green=False, checks={**dict.fromkeys(flow.control.QUALITY | {"jest"}, 0), "types": 2},
                    check_failures={"types": "TYPE_CHECK"}, technical={"types": {"files": [flow.TEST]}},
                    cases={"old": flow.case("pass", flow.TEST, ())})
        self.api.replay_jobs[(50, 1)] = "failure"
        with self.assertRaisesRegex(Invalid, "new passing independent execution"):
            self.controller.reconcile(7, result=self.folder)
        self.assertNotIn("test-repair-auditor", self.fixture.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_existing_base_identical_test_needs_no_initial_publication(self):
        self.fixture.approved_pull()
        self.api.trees[flow.BASE] = {flow.TEST: PRIOR}
        self.api.trees[flow.HEAD][flow.TEST] = PRIOR
        pages = self.api.pages

        def diff_without_unchanged_files(path, *args, **kwargs):
            rows = pages(path, *args, **kwargs)
            if path != "pulls/8/files":
                return rows
            live = self.api.trees[self.api.pull["head"]["sha"]]
            original = self.api.trees[flow.BASE]
            return [row for row in rows if live[row["filename"]] != original.get(row["filename"])]

        patcher = patch.object(self.api, "pages", side_effect=diff_without_unchanged_files)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.api.add_ci({"old": flow.case("pass", flow.TEST, ())})
        self.fixture.responses["tester"] = {"files": {flow.TEST: PRIOR + ADDED}}
        self.assertEqual(self.start_replay()["new_files"], [])
        self.assertFalse(self.api.pushes)
        self.approve_audit()
        self.result()
        self.controller.reconcile(7, result=self.folder)
        self.assertEqual(self.api.trees[self.api.pushes[-1]][flow.TEST], PRIOR + ADDED)

    def test_additions_cannot_replace_existing_test_lines(self):
        self.seed_missing()
        self.fixture.responses["tester"] = {"files": {flow.TEST: ADDED}}
        with self.assertRaisesRegex(Invalid, "preserve all existing"):
            self.controller.reconcile(7, preview=self.proposal)
        self.assertFalse(self.proposal.exists())
        self.assertEqual(len(self.api.pushes), 1)

    def test_coverage_accepts_exactly_400_additive_lines(self):
        self.seed_missing()
        body = PRIOR + ADDED + "// independent coverage padding\n" * 399
        self.assertEqual(coverage_additions(PRIOR, body), 400)
        self.fixture.responses["tester"] = {"files": {flow.TEST: body}}
        proposal = self.start_replay()
        self.assertEqual(proposal["files"], {flow.TEST: body})
        self.assertEqual(len(self.api.pushes), 1)

    def test_coverage_rejects_401_additive_lines(self):
        self.seed_missing()
        body = PRIOR + ADDED + "// independent coverage padding\n" * 400
        self.assertEqual(coverage_additions(PRIOR, body), 401)
        self.fixture.responses["tester"] = {"files": {flow.TEST: body}}
        with self.assertRaisesRegex(Invalid, "Coverage additions exceed 400 lines"):
            self.controller.reconcile(7, preview=self.proposal)
        self.assertFalse(self.proposal.exists())
        self.assertEqual(len(self.api.pushes), 1)

    def test_missing_coverage_cannot_open_an_unapproved_test_path(self):
        self.seed_missing()
        self.fixture.responses["tester"] = {"files": {NEW: ADDED}}
        with self.assertRaisesRegex(Invalid, "exact authorized file scope"):
            self.controller.reconcile(7, preview=self.proposal)
        self.assertFalse(self.proposal.exists())

    def test_repeated_green_runs_on_one_head_cannot_create_another_preview(self):
        self.seed_missing()
        self.start_replay()
        self.proposal.unlink()
        self.api.add_ci({"old": flow.case("pass", flow.TEST, ())})
        self.controller.reconcile(7, preview=self.proposal)
        self.api.set_base("a" * 40)
        self.api.add_ci({"old": flow.case("pass", flow.TEST, ())})
        self.controller.reconcile(7, preview=self.proposal)
        self.assertFalse(self.proposal.exists())
        self.assertEqual(self.fixture.invocations.count("tester"), 2)

    def test_coverage_shares_the_independent_repair_preview_budget(self):
        self.seed_missing()
        for marker in ("a", "b"):
            self.controller.record(7, "preview", {"pr": 8, "head": marker * 40, "key": marker * 64},
                                   "Previous independent repair preview")
        self.controller.reconcile(7, preview=self.proposal)
        self.assertFalse(self.proposal.exists())
        self.assertEqual(self.fixture.invocations.count("tester"), 1)

    def test_result_without_new_coverage_is_rejected_before_audit(self):
        self.seed_missing()
        self.start_replay()
        self.result(cases={"old": flow.case("pass", flow.TEST, ())})
        with self.assertRaisesRegex(Invalid, "new passing independent execution"):
            self.controller.reconcile(7, result=self.folder)
        self.assertNotIn("test-repair-auditor", self.fixture.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_signed_report_cannot_be_substituted_across_workflow_attempts(self):
        self.seed_missing()
        self.start_replay()
        self.result(attempt="2")
        with self.assertRaisesRegex(Invalid, "stale, unauthenticated"):
            self.controller.reconcile(7, result=self.folder)
        self.assertNotIn("test-repair-auditor", self.fixture.invocations)
        self.assertEqual(len(self.api.pushes), 1)

    def test_valid_replay_still_requires_auditor_acceptance(self):
        self.seed_missing()
        self.start_replay()
        self.result()
        self.approve_audit()
        self.fixture.responses["test-repair-auditor"]["verdict"] = "CHANGES_REQUESTED"
        with self.assertRaisesRegex(Invalid, "did not preserve the approved oracle"):
            self.controller.reconcile(7, result=self.folder)
        self.assertEqual(len(self.api.pushes), 1)

    def test_audit_preparation_failure_leaves_the_same_coverage_replay_available(self):
        self.seed_missing()
        proposal = self.start_replay()
        evidence = self.result()
        self.api.artifacts[50, "echo-result-7-1"] = {"proposal.json": proposal, "evidence.json": evidence}
        head = self.api.pull["head"]["sha"]
        with patch("control.prepare_cli", side_effect=flow.control.AgentFailure(
            "test-repair-auditor", "preparation", "runtime", "Copilot runtime temporarily unavailable", True
        )), contextlib.redirect_stdout(StringIO()):
            self.controller.reconcile(7, result=self.folder)
        self.assertEqual(self.api.statuses[head][0]["state"], "pending")
        self.assertNotIn("test-repair-auditor", self.fixture.invocations)
        self.approve_audit()
        subsequent = self.folder / "unused.json"
        self.controller.reconcile(7, preview=subsequent)
        self.assertFalse(subsequent.exists())
        self.assertEqual(self.fixture.invocations.count("test-repair-auditor"), 1)
        self.assertEqual(len(self.api.pushes), 2)


class CoveragePolicyTests(unittest.TestCase):
    def test_coverage_and_repair_budgets_are_distinct(self):
        self.assertEqual(COVERAGE_ADDITION_LIMIT, 400)
        self.assertEqual(TEST_DIFF_LIMIT, 300)
        self.assertIn("Add at most 400 lines", response_contract("tester", {"mode": "coverage"})["mode_requirements"])
        self.assertIn("at most 300 added or removed lines", response_contract("tester", {"mode": "repair"})["mode_requirements"])

    def test_additive_java_members_can_precede_the_final_brace(self):
        old = "class MyTest {\n  void oldCase() {}\n}\n"
        new = "class MyTest {\n  void oldCase() {}\n  void newCase() {}\n}\n"
        self.assertEqual(coverage_additions(old, new), 1)

    def test_old_cases_cannot_be_relabelled_to_satisfy_an_obligation(self):
        before = {"old": flow.case("pass", flow.TEST, ())}
        with self.assertRaisesRegex(Invalid, "changed or disappeared"):
            coverage_progress(before, {"old": flow.case("pass")}, ["TC_2.3"], {flow.TEST})
        with self.assertRaisesRegex(Invalid, "new passing"):
            coverage_progress(before, {**before, "new": flow.case("pass", NEW)}, ["TC_2.3"], {flow.TEST})

    def test_new_execution_can_satisfy_only_the_approved_incremental_check(self):
        before = {"old": flow.case("pass", flow.TEST, ())}
        identifier = "IV_7_0123456789abcdef"
        approved = [{"id": identifier, "requirement": "RF_A_1", "test": NEW}]
        added = {**flow.case("pass", NEW, ()), "incremental_checks": [identifier]}
        self.assertEqual(coverage_progress(before, {**before, "new": added}, ["TC_2.3", identifier], {NEW}, approved),
                         [identifier])
        with self.assertRaisesRegex(Invalid, "approved TCS cases or incremental checks"):
            coverage_progress(before, {**before, "new": added}, ["RF_A_1"], {NEW}, approved)

    def test_preview_keeps_new_test_untracked_and_rejects_unexpected_files(self):
        with TemporaryDirectory() as folder, patch("preview.checked_path", side_effect=lambda name: Path(folder) / name):
            payload = {"kind": "coverage", "new_files": [NEW], "files": {NEW: ADDED}}
            preview.apply(payload)
            self.assertEqual((Path(folder) / NEW).read_text(encoding="utf-8"), ADDED)
            with patch("preview.git", side_effect=["", NEW]) as git:
                preview.check(payload)
                self.assertEqual(git.call_count, 2)
            with patch("preview.git", side_effect=["", f"{NEW}\nrogue.ts"]):
                with self.assertRaisesRegex(Invalid, "Unexpected untracked"):
                    preview.check(payload)
