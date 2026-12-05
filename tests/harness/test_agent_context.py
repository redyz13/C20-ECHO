"""Verify what planning and test design can see before invoking a model."""

import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


HARNESS = Path(__file__).resolve().parents[2] / "tools/harness"
sys.path.insert(0, str(HARNESS))
from agent import cli_failure, invoke, oracle_contract, oracle_plan, planner_application, validate_oracles
from model import Invalid
from test_contracts import cli_frames


REVISION = "1" * 40
API = "contracts/openapi.yaml"
JUSTICE = "frontend/src/access/Eligibility.ts"
OTHER = "frontend/src/matching/Other.ts"
CASE = "TC_2.3"
CASE_SOURCE = f"docs/ground-truth/verification/tcs/test-cases/{CASE}.md"
RAD = "docs/ground-truth/requirements/rad/functional/requirements.md"


class PlannerApplicationTests(unittest.TestCase):
    def test_inventory_uses_only_regular_application_blobs_at_planning_commit(self):
        project = Path("trusted-checkout")
        entries = [
            ("100644", "a", API), ("100644", "b", JUSTICE), ("100644", "c", OTHER),
            ("100644", "d", "frontend/src/generated/client.gen.ts"),
            ("120000", "e", "frontend/src/access/EligibilityLink.ts"),
            ("100644", "f", "frontend/src/.env"), ("100644", "g", ".github/workflows/ci.yml"),
        ]
        tree = b"".join(f"{mode} blob {oid * 40}\t{path}\0".encode() for mode, oid, path in entries)
        contract = b"openapi: 3.0.3\n"
        source = b"export interface Eligibility {};\n"

        def fake_git(root, command, *args):
            self.assertEqual(root, project)
            if command == "ls-tree":
                self.assertEqual(args[:3], ("-r", "-z", REVISION))
                return tree
            self.assertIn(args[-1], {"a" * 40, "b" * 40})
            evidence = contract if args[-1] == "a" * 40 else source
            return str(len(evidence)).encode() if args[0] == "-s" else evidence

        with patch("agent.git", side_effect=fake_git):
            inventory, excerpts = planner_application(project, REVISION, {"title": "Eligibility"})
        self.assertEqual(inventory["git_commit"], REVISION)
        self.assertEqual(inventory["paths"], [API, JUSTICE, "frontend/src/generated/client.gen.ts", OTHER])
        self.assertEqual(inventory["excerpts"], {API: "a" * 40, JUSTICE: "b" * 40})
        self.assertEqual(excerpts, {API: contract.decode(), JUSTICE: source.decode()})

    def test_explicit_source_path_precedes_inventory_limit_and_excerpts_are_bounded(self):
        target = "frontend/src/Zulu.ts"
        entries = [f"100644 blob {'a' * 40}\tfrontend/src/A{i:03}.ts\0" for i in range(110)]
        tree = ("".join(entries) + f"100644 blob {'b' * 40}\t{target}\0").encode()
        text = ("// header\n" * 280 + "export enum Zulu { Max }\n" + "// tail\n" * 450).encode()
        with patch("agent.git", side_effect=[tree, str(len(text)).encode(), text]):
            inventory, excerpts = planner_application(Path("checkout"), REVISION, {
                "title": "Update transport", "body": f"Relevant source: {target}. Inspect the declared type.",
            })
        self.assertEqual(len(inventory["paths"]), 96)
        self.assertEqual(inventory["omitted_paths"], 15)
        self.assertIn(target, inventory["paths"])
        self.assertIn("export enum Zulu", excerpts[target])
        self.assertLessEqual(len(excerpts[target].encode()), 4_800)

    def test_generic_directory_terms_do_not_select_unrelated_code(self):
        tree = f"100644 blob {'a' * 40}\t{OTHER}\0".encode()
        with patch("agent.git", return_value=tree) as git:
            inventory, excerpts = planner_application(Path("checkout"), REVISION,
                                                      {"title": "Wire app frontend to backend"})
        git.assert_called_once()
        self.assertEqual(inventory["paths"], [OTHER])
        self.assertEqual(excerpts, {})


class OracleIsolationTests(unittest.TestCase):
    def setUp(self):
        self.approval = {"hash": "a" * 64, "plan": {
            "references": ["RF_GA_1"], "cases": [CASE], "additional_verification": [],
            "acceptance": ["Candidate-dependent text must not be copied blindly"],
            "scope": [JUSTICE],
        }}
        self.manifest = {"manifest_sha256": "1" * 64, "context_sha256": "2" * 64,
                         "selection": [{"path": CASE_SOURCE}, {"path": RAD, "reasons": ["RAD:RF_GA_1"]}]}
        self.oracle = {"id": CASE, "source": CASE_SOURCE, "setup": "Use a synthetic caller.",
                       "action": "Exercise the operation.", "expected": "Access is denied."}

    def test_oracle_invocation_receives_only_specs_and_obligations(self):
        invoker = Mock(return_value={"oracles": [self.oracle]})
        frozen = oracle_plan(self.approval, self.manifest, "Prescribed behavior", invoker=invoker)
        invoker.assert_called_once_with("tester", "Prescribed behavior", {
            "mode": "oracle", "references": ["RF_GA_1"], "cases": [CASE],
            "additional_verification": [], "context_manifest": self.manifest["manifest_sha256"],
            "oracle_contract": {"required": {CASE: [CASE_SOURCE]}, "optional": {"RF_GA_1": [RAD]}},
            "correction": None,
        }, manifest=self.manifest)
        self.assertEqual(frozen["oracles"], [self.oracle])
        different_revision = {**self.manifest, "manifest_sha256": "c" * 64}
        response = {"oracles": frozen["oracles"]}
        self.assertEqual(validate_oracles(response, self.approval, different_revision), frozen)
        self.assertNotEqual(validate_oracles(response, {**self.approval, "hash": "b" * 64}, self.manifest), frozen)

    def test_oracle_format_recovery_cannot_expose_candidate_material(self):
        invoker = Mock(side_effect=[{"unexpected": []}, {"oracles": [self.oracle]}])
        frozen = oracle_plan(self.approval, self.manifest, "Prescribed behavior", invoker=invoker)
        self.assertEqual(frozen["oracles"], [self.oracle])
        self.assertEqual(invoker.call_count, 2)
        first, second = [call.args[2] for call in invoker.call_args_list]
        self.assertEqual({k: v for k, v in first.items() if k != "correction"},
                         {k: v for k, v in second.items() if k != "correction"})
        self.assertIn("missing required fields: oracles", second["correction"])
        self.assertNotIn("plan", second)
        self.assertNotIn("scope", second)
        self.assertNotIn("files", second)
        for call in invoker.call_args_list:
            self.assertEqual(call.kwargs, {"manifest": self.manifest})

    def test_prescribed_oracle_must_use_its_own_case_and_cover_plan_obligations(self):
        with self.assertRaisesRegex(Invalid, "own test case"):
            validate_oracles({"oracles": [{**self.oracle, "source": RAD}]}, self.approval, self.manifest)
        with self.assertRaisesRegex(Invalid, "Missing specification oracles: TC_2.3"):
            validate_oracles({"oracles": [{**self.oracle, "id": "RF_GA_1", "source": RAD}]},
                             self.approval, self.manifest)
        with self.assertRaisesRegex(Invalid, "id repeats TC_2.3"):
            validate_oracles({"oracles": [self.oracle, self.oracle]}, self.approval, self.manifest)

    def test_non_tcs_oracle_requires_the_selected_row_for_the_exact_requirement(self):
        wrong = {**self.oracle, "id": "RF_GA_1", "source": CASE_SOURCE}
        with self.assertRaisesRegex(Invalid, "own RAD requirement"):
            validate_oracles({"oracles": [self.oracle, wrong]}, self.approval, self.manifest)

    def test_oracle_container_receives_only_specification_artifacts(self):
        seen = []

        def capture(command, cwd, **options):
            files = sorted(path.relative_to(cwd).as_posix() for path in cwd.rglob("*") if path.is_file())
            self.assertEqual(files, [".copilot/agents/tester.agent.md", "context.md", "manifest.json", "task.json"])
            self.assertEqual(command.count("--mount"), 1)
            self.assertIn(f"type=bind,src={cwd},dst=/task,readonly", command)
            self.assertIn("--available-tools=view,grep,glob", command)
            self.assertEqual((cwd / "context.md").read_text(encoding="utf-8"), "Specification only")
            seen.append(json.loads((cwd / "task.json").read_text(encoding="utf-8")))
            return subprocess.CompletedProcess(command, 0, stdout=cli_frames(json.dumps({"oracles": [self.oracle]})))

        environment = SimpleNamespace(environ={"ECHO_COPILOT_REQUEST_TOKEN": "test-fixture"})
        with patch("agent.os", environment), \
                patch("agent.subprocess.run", side_effect=capture):
            frozen = oracle_plan(self.approval, self.manifest, "Specification only")
        self.assertEqual(frozen["oracles"], [self.oracle])
        self.assertEqual(len(seen), 1)
        self.assertEqual(set(seen[0]), {"mode", "references", "cases", "additional_verification", "context_manifest",
                                       "oracle_contract", "correction", "response_contract"})
        self.assertIn("1500", seen[0]["response_contract"]["setup_action_expected"])
        oracle_input = {key: value for key, value in seen[0].items() if key != "response_contract"}
        with self.assertRaisesRegex(Invalid, "cannot see candidate"):
            invoke("tester", "Specification only", {**oracle_input, "test_results": {}}, manifest=self.manifest)
        with self.assertRaisesRegex(Invalid, "cannot see candidate"):
            invoke("tester", "Specification only", oracle_input, files={JUSTICE: "Candidate code"}, manifest=self.manifest)

    def test_rnf_only_mixed_and_fallback_require_the_exact_selected_sources(self):
        rid = "RNF_U_4"
        source = "docs/ground-truth/requirements/rad/non-functional/requirements.md"
        manifest = {**self.manifest, "selection": [*self.manifest["selection"], {"path": source, "reasons": [f"RAD:{rid}"]}]}
        oracle = {**self.oracle, "id": rid, "source": source}
        for cases, verification, entries in (([], [rid], [oracle]), ([CASE], [rid], [self.oracle, oracle]), ([], [], [oracle])):
            with self.subTest(cases=cases, verification=verification):
                approval = {**self.approval, "plan": {"references": [rid], "cases": cases, "additional_verification": verification}}
                self.assertEqual(set(oracle_contract(approval, manifest)["required"]), {rid, *cases})
                self.assertEqual(len(validate_oracles({"oracles": entries}, approval, manifest)["oracles"]), len(entries))
                with self.assertRaisesRegex(Invalid, r"oracles\[0\]\.id"):
                    validate_oracles({"oracles": [{**oracle, "id": "DG_6"}]}, approval, manifest)
                with self.assertRaisesRegex(Invalid, r"oracles\[0\]\.source"):
                    validate_oracles({"oracles": [{**oracle, "source": RAD}]}, approval, manifest)

    def test_cli_classification_never_emits_raw_output(self):
        result = subprocess.CompletedProcess([], 1, stdout=b"private prompt", stderr=b"no usable roots token=private email@example.org")
        error = cli_failure("tester", "oracle", result)
        self.assertIn("tester/oracle [tls]", str(error))
        self.assertNotIn("private", str(error))
        self.assertNotIn("example.org", str(error))


if __name__ == "__main__":
    unittest.main()
