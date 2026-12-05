import hashlib
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/harness"))

import acceptance
from context import Baseline, Snapshot
from model import Invalid


class ProductAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = Baseline(Snapshot(ROOT))
        cls.revision = cls.baseline.snapshot.commit
        cls.tcs, cls.additional = acceptance.obligations(cls.baseline)

    def setUp(self):
        self.api = Mock(repository="test/echo")
        self.path = "frontend/tests/independent/flows.test.ts"
        self.repo_id = 17
        self.run_id = 123
        self.attempt = 2
        self.artifact = {
            "id": 789, "name": "echo-observations-456-1", "expired": False,
            "size_in_bytes": 1000, "digest": "sha256:" + "d" * 64,
            "workflow_run": {
                "id": 456, "repository_id": self.repo_id, "head_repository_id": self.repo_id,
                "head_sha": self.revision, "head_branch": "main",
            },
        }
        self.run = {
            "id": self.run_id, "path": ".github/workflows/ci.yml", "event": "push", "head_branch": "main",
            "head_repository": {"full_name": self.api.repository}, "head_sha": self.revision,
            "status": "completed", "conclusion": "success", "run_attempt": self.attempt,
        }
        self.observation_run = {
            **self.run, "id": 456, "path": acceptance.WORKFLOW, "event": "workflow_dispatch",
            "run_attempt": 1, "actor": {"login": "observer"},
        }
        self.cases = {}
        self.coverage = {}
        for offset, obligation in enumerate(sorted(self.tcs | self.additional)):
            if obligation in acceptance.ATTACHED:
                self.coverage[obligation] = [{"report": obligation}]
                continue
            test = f"frontend::independent flows::scenario {offset}"
            self.coverage[obligation] = [{"test": test, "file": self.path}]
            self.cases[test] = {"id": test, "status": "pass", "file": self.path,
                                "tcs": [obligation] if obligation in self.tcs else [],
                                "product_requirements": [obligation] if acceptance.REQUIREMENT.fullmatch(obligation) else []}
        self.paths = {self.path: "a" * 40}
        self.report_data = {obligation: {"artifact": self.artifact["id"], "digest": self.artifact["digest"]}
                            for obligation in acceptance.ATTACHED}
        self.recorded_observations = {"schema": 1, "revision": self.revision, "observed_by": "observer", "results": {
            obligation: {"result": "pass", "environment": "Controlled browser and native lab",
                         "procedure": f"Run {obligation}", "expected": "Expected scenario result",
                         "observed": "Expected scenario result"} for obligation in acceptance.ATTACHED
        }}
        self.payload = {
            "schema": 1, "revision": self.revision, "ci_run": self.run_id,
            "coverage": self.coverage, "reports": self.report_data,
        }
        self.ci = {
            "schema": 1, "sha": self.revision, "head": self.revision, "base": self.revision,
            "green": True, "run_id": str(self.run_id), "attempt": str(self.attempt),
            "checks": dict.fromkeys(acceptance.QUALITY | {"jest"}, 0), "cases": self.cases,
        }
        self.endpoints = {
            f"actions/runs/{self.run_id}": self.run,
            f"actions/artifacts/{self.artifact['id']}": self.artifact,
            "actions/runs/456": self.observation_run,
            "git/ref/heads/main": {"object": {"sha": self.revision}},
        }
        self.api.get.side_effect = self.endpoints.__getitem__

    def accept(self):
        with (patch.object(acceptance.Controller, "load_artifact", return_value=self.ci) as load,
              patch.object(acceptance, "test_paths", return_value=self.paths),
              patch.object(acceptance, "observation_archive", return_value=self.recorded_observations)):
            result = acceptance.accepted(self.api, self.baseline, self.payload, "pm", self.repo_id)
        load.assert_called_once_with(self.run_id, f"echo-ci-{self.run_id}-{self.attempt}")
        return result

    def test_baseline_requires_all_prescribed_and_project_wide_obligations(self):
        self.assertEqual(len(self.tcs), 44)
        self.assertIn("TC_2.3", self.tcs)
        self.assertIn("RF_GC_1", self.additional)
        self.assertIn("RNF_P_1", self.additional)
        self.assertIn("KI_TCS_03", self.additional)

    def test_approval_is_tied_to_real_passing_executions_not_name_tags(self):
        result = self.accept()
        self.assertEqual(result["tcs_count"], 44)
        self.assertEqual(result["revision"], self.revision)
        self.assertEqual(result["coverage"]["TC_2.3"][0]["blob"], self.paths[self.path])
        self.assertEqual(result["reports"]["TP_MANUAL_API"]["run"], 456)
        self.assertEqual(result["reports"]["TP_MANUAL_API"]["observed_by"], "observer")

    def test_incremental_or_legacy_requirement_tags_cannot_satisfy_product_acceptance(self):
        for requirement in ("RNF_U_4", "RNF_P_1", "RNF_L_4", "RNF_A_1"):
            with self.subTest(requirement=requirement):
                case = self.cases[self.coverage[requirement][0]["test"]]
                valid = case["product_requirements"]
                case["product_requirements"] = []
                case["requirements"] = [requirement]
                with self.assertRaisesRegex(Invalid, "Require full product evidence"):
                    self.accept()
                case["product_requirements"] = valid
                case["incremental_checks"] = ["IV_2_0123456789abcdef"]
                with self.assertRaisesRegex(Invalid, "incremental results do not qualify"):
                    self.accept()
                del case["incremental_checks"]
        self.assertEqual(self.accept()["tcs_count"], 44)
        tcs_case = self.cases[self.coverage["TC_2.3"][0]["test"]]
        tcs_case["incremental_checks"] = ["IV_2_0123456789abcdef"]
        with self.assertRaisesRegex(Invalid, "incremental results do not qualify"):
            self.accept()

    def test_tag_in_runner_output_cannot_replace_the_approved_mapping(self):
        entry = self.coverage.pop("TC_2.3")[0]
        self.cases[entry["test"]]["tcs"] = ["TC_2.3"]
        with self.assertRaisesRegex(Invalid, "missing.*TC_2.3"):
            self.accept()

    def test_rejects_repeated_tcs_execution(self):
        entry = self.coverage["TC_2.2"][0]
        self.coverage["TC_2.3"] = [entry]
        self.cases[entry["test"]]["tcs"].append("TC_2.3")
        with self.assertRaisesRegex(Invalid, "own observed CI execution"):
            self.accept()

    def test_rejects_a_passing_test_with_a_different_case_identifier(self):
        entry = self.coverage["TC_2.3"][0]
        self.cases[entry["test"]]["tcs"] = ["TC_2.2"]
        with self.assertRaisesRegex(Invalid, "does not report prescribed case TC_2.3"):
            self.accept()

    def test_rejects_untracked_or_changed_path(self):
        entry = self.coverage["TC_2.3"][0]
        path = "frontend/tests/independent/another.test.ts"
        entry["file"] = path
        self.cases[entry["test"]]["file"] = path
        with self.assertRaisesRegex(Invalid, "No passing execution"):
            self.accept()

    def test_rejects_nonindependent_prescribed_test(self):
        entry = self.coverage["TC_2.3"][0]
        path = "frontend/tests/flows.test.ts"
        entry["file"] = path
        self.paths[path] = "b" * 40
        self.cases[entry["test"]]["file"] = path
        with self.assertRaisesRegex(Invalid, "No passing execution"):
            self.accept()

    def test_rejects_missing_or_skipped_execution_and_structural_errors(self):
        key = self.coverage["TC_2.3"][0]["test"]
        self.cases[key]["status"] = "skipped"
        with self.assertRaisesRegex(Invalid, "CI report is incomplete"):
            self.accept()
        self.cases.pop(key)
        with self.assertRaisesRegex(Invalid, "No passing execution"):
            self.accept()
        self.ci["report_errors"] = ["Truncated report"]
        with self.assertRaisesRegex(Invalid, "CI report is incomplete"):
            self.accept()

    def test_rejects_different_commit_or_run_attempt(self):
        self.ci["attempt"] = "1"
        with self.assertRaisesRegex(Invalid, "CI report is incomplete"):
            self.accept()
        self.ci["attempt"] = str(self.attempt)
        self.endpoints["git/ref/heads/main"]["object"]["sha"] = "0" * 40
        with self.assertRaisesRegex(Invalid, "main changed"):
            self.accept()

    def test_rejects_untrusted_ci_workflow_and_other_event(self):
        self.run["path"] = ".github/workflows/unapproved.yml"
        with self.assertRaisesRegex(Invalid, "successful CI push run"):
            self.accept()
        self.run["path"] = ".github/workflows/ci.yml"
        self.run["event"] = "pull_request"
        with self.assertRaisesRegex(Invalid, "successful CI push run"):
            self.accept()

    def test_rejects_manual_report_from_another_revision_or_wrong_digest(self):
        self.artifact["workflow_run"]["head_sha"] = "0" * 40
        with self.assertRaisesRegex(Invalid, "from another revision"):
            self.accept()
        self.artifact["workflow_run"]["head_sha"] = self.revision
        self.artifact["digest"] = "sha256:" + "e" * 64
        with self.assertRaisesRegex(Invalid, "changed"):
            self.accept()

    def test_requires_platform_report_for_native_integration(self):
        self.coverage["STACK_NATIVE_INTEGRATION"] = self.coverage["RF_GC_1"]
        with self.assertRaisesRegex(Invalid, "attached environment report"):
            self.accept()

    def test_rejects_relabelled_manual_report_or_untrusted_recording_workflow(self):
        self.recorded_observations["results"].pop("TP_MANUAL_API")
        with self.assertRaisesRegex(Invalid, "does not verify TP_MANUAL_API"):
            self.accept()
        self.observation_run["path"] = ".github/workflows/ci.yml"
        with self.assertRaisesRegex(Invalid, "trusted acceptance workflow"):
            self.accept()

    def test_records_only_complete_observations_for_the_current_revision(self):
        payload = {key: value for key, value in self.recorded_observations.items() if key != "observed_by"}
        self.assertEqual(acceptance.observation_record(payload, self.revision, "observer", self.additional),
                         self.recorded_observations)
        payload["results"]["TP_MANUAL_API"]["procedure"] = ""
        with self.assertRaisesRegex(Invalid, "procedure"):
            acceptance.observation_record(payload, self.revision, "observer", self.additional)

    def test_archive_digest_binds_actual_recorded_contents(self):
        self.api.origin = "https://api.github.com"
        self.api.repo = "repos/test/echo"
        self.api.token = "synthetic-token"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("observations.json", json.dumps(self.recorded_observations))
        content = buffer.getvalue()
        digest = "sha256:" + hashlib.sha256(content).hexdigest()
        with patch.object(acceptance.urllib.request, "urlopen", return_value=io.BytesIO(content)):
            self.assertEqual(acceptance.observation_archive(self.api, 789, digest), self.recorded_observations)
        with patch.object(acceptance.urllib.request, "urlopen", return_value=io.BytesIO(content)):
            with self.assertRaisesRegex(Invalid, "digest"):
                acceptance.observation_archive(self.api, 789, "sha256:" + "f" * 64)

    def test_only_authenticated_pm_can_dispatch_or_rerun_gate(self):
        env = {
            "GITHUB_REPOSITORY": "test/echo", "GITHUB_REF": "refs/heads/main", "GITHUB_ACTOR": "pm",
            "GITHUB_TRIGGERING_ACTOR": "pm", "GITHUB_EVENT_NAME": "workflow_dispatch", "ECHO_PM_USERS": "PM",
            "GITHUB_WORKFLOW_REF": "test/echo/.github/workflows/acceptance.yml@refs/heads/main",
        }
        event = {"sender": {"login": "pm", "type": "User"}}
        self.assertEqual(acceptance.approver(event, env), "pm")
        for change in ({"GITHUB_TRIGGERING_ACTOR": "contributor"},
                       {"GITHUB_REF": "refs/heads/feature"}, {"GITHUB_EVENT_NAME": "pull_request"}):
            with self.subTest(change=change), self.assertRaisesRegex(Invalid, "authenticated project manager"):
                acceptance.approver(event, {**env, **change})


if __name__ == "__main__":
    unittest.main()
