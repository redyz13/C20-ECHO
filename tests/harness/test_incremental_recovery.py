"""Exercise verification reapproval over an immutable negative audit."""

import contextlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agent import oracle_context_hash, validate_oracles
from model import Invalid, browser_fixture, canonical
import test_flow as flow


RNF = "RNF_U_4"
RAD = "docs/ground-truth/requirements/rad/non-functional/requirements.md"
FIXTURE = "frontend/tests/independent/fixtures/home.browser.json"


class IncrementController(flow.SimulatedController):
    def retrieve(self, role, refs):
        manifest, text = super().retrieve(role, refs)
        manifest["selection"] = [{"path": RAD, "reasons": [f"RAD:{RNF}"]}]
        manifest["verification"] = {"selected_cases": {}, "requirements": {RNF: {"additional_verification_needed": True}}}
        return manifest, text


class IncrementalRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = flow.ControllerFlowTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.api = self.fixture.api
        self.api.issue["body"] = f"### Baseline references\n{RNF}\n\n### Dependencies\nnone"
        self.api.issue["labels"] = [{"name": "stage:blocked"}]
        self.api.add_pull()
        self.controller = IncrementController(self.api, {}, "schedule")
        self.plan = {
            "schema": 1, "status": "READY_FOR_APPROVAL", "summary": "Responsive initial view",
            "snapshot": self.controller.plan_context(self.api.issue), "references": [RNF], "scope": [flow.APPLICATION],
            "independent_scope": [flow.TEST], "acceptance": ["Visible content without horizontal overflow"],
            "implementation": ["Keep the content within the viewport"], "risk": ["Exercise a narrow viewport"],
            "verification": "Independent tests of the changed home view", "cases": [], "dependencies": [],
            "additional_verification": [RNF],
        }
        self.key = flow.control.digest(self.plan)
        plan_post = self.controller.record(7, "plan", {"hash": self.key, "plan": self.plan, "request": 5}, "Legacy plan")
        comment = self.api.comment(7, flow.TM, f"/echo approve {self.key}")
        self.approved = {"hash": self.key, "plan": self.plan, "plan_comment": plan_post["id"],
                         "actor": flow.TM, "comment": comment["id"]}
        self.controller.record(7, "approval", self.approved, "Legacy approval")
        manifest, _ = self.controller.retrieve("tester", [RNF])
        self.oracle = validate_oracles({"oracles": [{"id": RNF, "source": RAD, "setup": "Both required browser versions",
            "action": "Exercise all available functions at different widths", "expected": "Functions work without horizontal scroll"}]},
            self.approved, manifest)
        self.controller.record(7, "test-oracles", {"plan": self.key, "context": oracle_context_hash(manifest),
                               "oracle": self.oracle}, "Frozen original oracle")
        pull = self.controller.current_pull(8)
        tree, _ = self.api.tree(pull["head"]["sha"])
        self.controller.publish(self.api.issue, pull, {flow.TEST: flow.ORIGINAL}, tree, "initial", [], "0" * 64,
                                self.approved, self.oracle["sha256"])
        self.previous_cases = {"bootstrap": flow.case("pass", "frontend/tests/bootstrap/home.test.tsx", ())}
        self.quality = {"checks": {**dict.fromkeys(flow.control.QUALITY | {"jest"}, 0), "types": 2},
                        "check_failures": {"types": "TYPE_CHECK"}, "technical": {"types": {"files": [flow.TEST]}}}
        self.api.add_ci(self.previous_cases, green=False, evidence=self.quality)
        pull = self.controller.current_pull(8)
        ci = self.controller.ci(pull)
        key = flow.control.candidate_key(pull, self.key, self.plan["snapshot"]["policy"], ci)
        self.proposal = {"key": key, "tested": ci["sha"], "base": ci["base"], "head": ci["head"],
                         "targets": ["check:types"], "oracle": self.oracle["sha256"], "technical": True,
                         "files": {flow.TEST: flow.REPAIRED}}
        for number in (50, 51, 52):
            self.controller.run_id = number
            self.api.control_runs.add(number)
            receipt = {"pr": 8, "head": ci["head"], "run": number, "attempt": "1", "key": key, "plan": self.key,
                       "proposal": flow.control.digest(self.proposal) if number == 52 else str(number % 10) * 64}
            if number == 52:
                receipt["audit_retry_of"] = "1" * 64
            self.controller.record(7, "preview", receipt, "Legacy replay")
        self.green = {"schema": 1, "green": True, "sha": ci["sha"], "base": ci["base"], "head": ci["head"],
                      "run_id": "52", "attempt": "1", "checks": dict.fromkeys(flow.control.QUALITY | {"jest"}, 0),
                      "cases": {**self.previous_cases, "smoke": {**flow.case("pass", flow.TEST, ()), "requirements": [RNF]}}}
        self.api.artifacts[52, "echo-result-7-1"] = {"proposal.json": self.proposal, "evidence.json": self.green}
        self.negative = {"key": key, "proposal": flow.control.digest(self.proposal), "verdict": "CHANGES_REQUESTED"}
        self.controller.record(7, "audit", self.negative, "The style checks did not measure overflow")

    def test_amended_plan_needs_new_browser_evidence_and_preserves_audit_and_budget(self):
        head = self.api.pull["head"]["sha"]
        amendment = {"incremental_checks": [{"requirement": RNF, "criterion": 1, "scope": [flow.APPLICATION], "test": FIXTURE,
                     "observation": "Measure the home container in a browser", "remaining": "Other features and versions",
                     "browser": {"engines": ["chrome", "firefox"], "route": "/", "widths": [375, 1024],
                                 "region": "main", "visible": ["h1"]}}]}
        self.api.comment(7, flow.TM, f"/echo refresh-plan {self.key} {head}\n```json\n{json.dumps(amendment)}\n```")
        self.controller.policy = "incremental-verification"
        self.controller.reconcile(7)
        records = self.controller.records(7, self.controller.comments(7))
        refreshed = [event["value"] for _, event in records if event["kind"] == "plan"][-1]
        self.assertEqual(refreshed["plan"]["scope"], self.plan["scope"])
        self.assertEqual(refreshed["plan"]["independent_scope"], [flow.TEST, FIXTURE])
        self.assertEqual(len(self.api.pushes), 1)
        self.api.comment(7, flow.TM, f"/echo approve {refreshed['hash']}")
        self.api.set_base("6" * 40)
        self.api.add_ci(self.previous_cases, green=False, evidence=self.quality)
        self.controller.reconcile(7)
        self.api.comment(7, flow.TM, f"/echo verify-increment {refreshed['hash']} {head} 52:1")
        self.api.control_runs.add(53)
        with TemporaryDirectory() as output, patch.dict(flow.control.os.environ, {"GITHUB_RUN_ID": "53"}):
            directory = Path(output)
            controller = IncrementController(self.api, {}, "schedule")
            controller.policy = self.controller.policy
            with contextlib.redirect_stdout(StringIO()):
                controller.reconcile(7, preview=directory / "proposal.json")
            proposal = json.loads((directory / "proposal.json").read_text(encoding="utf-8"))
            check, = refreshed["plan"]["incremental_checks"]
            self.assertEqual(proposal["files"], {flow.TEST: flow.REPAIRED, FIXTURE: canonical(browser_fixture(check)) + "\n"})
            self.assertNotEqual(proposal["tested"], self.proposal["tested"])
            self.assertEqual(proposal["verification_revision"]["prior_proposal"], self.negative["proposal"])
            result = {**self.green, "sha": proposal["tested"], "head": proposal["head"], "base": proposal["base"], "run_id": "53"}
            output_file = directory / "evidence.json"
            output_file.write_text(json.dumps(result), encoding="utf-8")
            with self.assertRaisesRegex(Invalid, "missing approved observations"):
                controller.reconcile(7, result=directory)
            self.assertNotIn("test-repair-auditor", self.fixture.invocations)
            widths = check["browser"]["widths"]
            values = [dict(viewport=width, visible=True, documentWidth=width, documentContent=width,
                           regionWidth=width, regionContent=width) for width in widths]
            for engine in check["browser"]["engines"]:
                identity = f"frontend-browser::fixture::{engine}"
                result["cases"][identity] = {"id": identity, "status": "pass", "file": FIXTURE, "tcs": [],
                                               "incremental_checks": [check["id"]], "browser": {"engine": engine, "version": "1.1",
                                               "route": "/", "widths": widths, "measurements": values}}
            output_file.write_text(json.dumps(result), encoding="utf-8")
            self.fixture.responses["test-repair-auditor"] = {"verdict": "PASS", "references": [RAD],
                                                            "evidence": "The approved home measurements now pass."}
            controller.reconcile(7, result=directory)
            self.assertEqual(len(self.api.pushes), 2)
            self.api.add_ci(result["cases"])
            self.fixture.responses["reviewer"] = {"verdict": "PASS", "references": [RAD], "evidence": "The home increment passes."}
            controller.reconcile(7)
            records = controller.records(7, controller.comments(7))
            audits = [event["value"] for _, event in records if event["kind"] == "audit"]
            self.assertEqual(audits[0], self.negative)
            self.assertEqual(audits[-1]["verdict"], "PASS")
            self.assertEqual(audits[-1]["product_requirements_open"], [RNF])
            review = [event["value"] for _, event in records if event["kind"] == "review"][-1]
            self.assertEqual(review["verified_incremental_checks"], [check["id"]])
            self.assertEqual(review["product_requirements_open"], [RNF])
            self.assertEqual(sum(controller.charges_test_preview(event, 8) for _, event in records), 2)
            self.assertTrue(all(event["value"]["oracle"]["oracles"] == self.oracle["oracles"]
                                for _, event in records if event["kind"] == "test-oracles"))
