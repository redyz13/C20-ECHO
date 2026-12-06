import contextlib
from copy import copy, deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from tools.harness import context


ROOT = Path(__file__).resolve().parents[2]


class RegisterTests(unittest.TestCase):
    def test_register_rejects_duplicate_or_unsupported_yaml(self):
        examples = (
            "schema_version: 3\nschema_version: 3\n",
            "schema_version: !!int 3\n",
            "documents: &external\n",
            "documents:\n\tRAD:\n",
            "documents:\n    RAD:\n",
        )
        for value in examples:
            with self.subTest(value=value), self.assertRaises(context.ContextError):
                context.parse_register(value)

    def test_mt_json_rejects_duplicate_keys(self):
        with self.assertRaisesRegex(context.ContextError, "Duplicate key"):
            context.load_json('{"functional":{"RF_GA_1":{},"RF_GA_1":{}}}')

    def test_relative_path_rejects_navigation_and_host_paths(self):
        for path in ("../sources/a.pdf", "/absolute/a", "C:/file.md", "sub/../other", "back\\slash.md"):
            with self.subTest(path=path), self.assertRaisesRegex(context.ContextError, "Unsafe"):
                context.valid_relative(path)


class BaselineContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = context.Snapshot(ROOT)
        cls.baseline = context.Baseline(cls.snapshot)

    def build(self, role, *scope):
        return context.build_context(self.baseline, role, scope)

    def test_definitive_register_and_matrix_structure(self):
        self.assertEqual(self.baseline.register["schema_version"], 3)
        self.assertEqual(self.baseline.matrix["schema_version"], 2)
        self.assertEqual(len(self.baseline.records), 53)
        self.assertEqual(len(self.baseline.known_issues), 24)
        self.assertEqual(sum(len(row["target_files"]) for row in self.baseline.records.values()), 507)
        for entry in self.baseline.register["engineering_standards"].values():
            self.assertEqual(entry["document_status"], "approved")
            self.assertEqual(entry["validation_status"], "pending")

    def test_all_tcs_cases_are_obligations_including_unmapped_case(self):
        inventory = context.build_inventory(self.baseline)
        cases = inventory["cases"]
        self.assertEqual(inventory["required_case_count"], 44)
        self.assertEqual(len(cases), 44)
        self.assertTrue(all(case["required"] and case["status"] == "not_evaluated" for case in cases.values()))
        self.assertEqual(sum(len(case["declared_rf_ids"]) for case in cases.values()), 70)
        self.assertEqual([identifier for identifier, case in cases.items() if not case["declared_rf_ids"]], ["TC_2.3"])
        self.assertEqual(inventory["high_priority_rf_without_declared_cases"],
                         ["RF_GA_5", "RF_GU_3", "RF_GU_4", "RF_GU_5"])

    def test_minor_access_retrieves_case_and_partition_without_new_trace_link(self):
        manifest, text = self.build("tester", "RF_GA_2")
        selected = manifest["verification"]["selected_cases"]
        self.assertEqual(set(selected), {"TC_2.3", "TC_2.5", "TC_2.6", "TC_2.7"})
        self.assertEqual(selected["TC_2.3"]["declared_rf_ids"], [])
        self.assertEqual(selected["TC_2.3"]["selection_reasons"], ["required_unlinked_test_item_case"])
        self.assertIn("KI_MT_05", manifest["known_issue_ids"])
        self.assertIn("KI_TCS_01", manifest["known_issue_ids"])
        self.assertIn("KI_RAD_06", manifest["known_issue_ids"])
        self.assertIn("KI_RAD_07", manifest["known_issue_ids"])
        self.assertNotIn("KI_DPD_02", manifest["known_issue_ids"])
        self.assertIn(b"verification/tp/category-partition/minor-access.md", text)
        self.assertIn(b"Access through the minor Caller flow is denied", text)

    def test_authentication_scope_applies_tcs_disposition_to_all_auth_cases(self):
        manifest, text = self.build("tester", "TI_1")
        self.assertIn("KI_TP_01", manifest["known_issue_ids"])
        self.assertEqual(set(manifest["verification"]["selected_cases"]),
                         {"TC_1.1", "TC_1.2", "TC_1.3", "TC_1.4"})
        self.assertIn(b"verification/tcs/test-cases/TC_1.4.md", text)
        self.assertIn(b"architecture/dpd/abstract-factory.md", text)
        self.assertIn("KI_DPD_01", manifest["known_issue_ids"])

    def test_state_rule_applies_with_no_pattern_locator(self):
        self.assertNotIn(context.STATE, self.baseline.records["RNF_A_2"]["target_files"])
        manifest, text = self.build("planner", "RNF_A_2")
        self.assertIn(context.STATE.encode(), text)
        self.assertIn(b"SCD1.puml", text)
        self.assertIn("KI_RAD_02", manifest["known_issue_ids"])
        self.assertIn("KI_DPD_02", manifest["known_issue_ids"])
        self.assertIn(b"Preserve the SDD persistence boundary", text)

    def test_related_rf_context_does_not_forge_rnf_coverage(self):
        manifest, text = self.build("triage", "RNF_A_4")
        self.assertEqual(manifest["verification"]["selected_cases"], {})
        self.assertIn("KI_RAD_03", manifest["known_issue_ids"])
        self.assertIn(b"temporary client-side volatile memory", text)
        self.assertTrue(manifest["verification"]["requirements"]["RNF_A_4"]["additional_verification_needed"])
        related = [record for identifier, record in manifest["mt_records"].items() if identifier.startswith("RF_")]
        self.assertTrue(related)
        self.assertTrue(all(record["selection"] == "related_context" for record in related))

    def test_missing_rf_coverage_and_original_markers_remain_visible(self):
        manifest, _ = self.build("planner", "RF_GA_5")
        obligation = manifest["verification"]["requirements"]["RF_GA_5"]
        record = manifest["mt_records"]["RF_GA_5"]
        self.assertTrue(obligation["additional_verification_needed"])
        self.assertEqual(record["test_cases"], ["Non specificato"])
        self.assertIn("KI_MT_06", manifest["known_issue_ids"])
        self.assertTrue(any(ref["requirement"] == "RF_GA_5" for ref in manifest["unresolved_references"]))

    def test_derived_dependency_and_nested_sequence_references_are_local(self):
        manifest, text = self.build("reviewer", "RF_GAI_1")
        entries = manifest["selection"]
        self.assertTrue(any("IRichieste" in entry["path"] for entry in entries))
        self.assertTrue(any(reason.startswith("SDD declared service dependency:")
                            for entry in entries for reason in entry["reasons"]))
        self.assertIn(b"SD2_ref1.puml", text)
        self.assertNotIn(b"verification/tcs/test-cases/TC_6.10.md", text)
        self.assertFalse(any(entry["path"].startswith("docs/sources/") for entry in entries))

    def test_responsive_ui_context_includes_all_design_system_sections_for_every_role(self):
        path = self.baseline.register["engineering_standards"]["DESIGN_SYSTEM"]["path"]
        source = self.snapshot.text(path).splitlines()
        headings = [(i, line) for i, line in enumerate(source, 1)
                    if line.startswith(tuple(f"## {n}. " for n in range(1, 8)))]
        self.assertEqual(len(headings), 7)
        for role in sorted(context.ROLES):
            with self.subTest(role=role):
                manifest, markdown = self.build(role, "RNF_U_1", "RNF_U_4", "RNF_PA_1", "RNF_L_3")
                selected = {i for entry in manifest["selection"]
                            if entry["path"] == context.GROUND + "/" + path
                            for i in range(entry["start_line"], entry["end_line"] + 1)}
                self.assertTrue(set(range(headings[0][0], len(source) + 1)) <= selected)
                self.assertTrue(all(line.encode() in markdown for _, line in headings))
                context.verify_context(self.snapshot, manifest, markdown)

    def test_selection_reproducibility_and_exact_slice_evidence(self):
        manifest, markdown = self.build("planner", "RF_GA_5", "RF_GU_3", "RF_GA_5")
        self.assertEqual((manifest, markdown), self.build("planner", "RF_GU_3", "RF_GA_5"))
        included = set()
        for entry in manifest["selection"]:
            self.assertTrue(entry["path"].startswith(context.GROUND + "/"))
            path = entry["path"].removeprefix(context.GROUND + "/")
            file_lines = self.snapshot.text(path).splitlines()
            start, end = entry["start_line"], entry["end_line"]
            lines = set((path, line) for line in range(start, end + 1))
            self.assertFalse(lines & included)
            included.update(lines)
            raw = ("\n".join(file_lines[start - 1:end]) + "\n").encode("utf-8")
            self.assertEqual(entry["slice_sha256"], context.sha256(raw))
            self.assertEqual(entry["blob"], self.snapshot.extracted_blob(path).oid)
        self.assertEqual(manifest["context_sha256"], context.sha256(markdown))

    def test_payload_and_approval_evidence_are_reconstructed(self):
        manifest, markdown = self.build("planner", "RF_GA_5")
        context.verify_context(self.snapshot, manifest, markdown, manifest["manifest_sha256"])
        altered = deepcopy(manifest)
        altered["verification"]["required_tcs_total"] = 0
        altered.pop("manifest_sha256")
        altered["manifest_sha256"] = context.sha256(context.canonical_json(altered))
        with self.assertRaisesRegex(context.ContextError, "reconstructed"):
            context.verify_context(self.snapshot, altered, markdown)
        with self.assertRaisesRegex(context.ContextError, "reconstructed"):
            context.verify_context(self.snapshot, manifest, markdown + b"\n")
        with self.assertRaisesRegex(context.ContextError, "approved digest"):
            context.verify_context(self.snapshot, manifest, markdown, "0" * 64)

    def test_context_is_stale_when_extraction_or_source_tree_changes(self):
        manifest, text = self.build("planner", "RF_GA_5")
        for field in ("tree", "sources_tree"):
            with self.subTest(field=field):
                stale = copy(self.snapshot)
                setattr(stale, field, "0" * 40)
                with self.assertRaisesRegex(context.ContextError, "changed"):
                    context.verify_context(stale, manifest, text)

    def test_unknown_scope_and_over_budget_fail_explicitly(self):
        with self.assertRaisesRegex(context.ContextError, "Unknown"):
            self.build("planner", "RF_FAKE_99")
        with self.assertRaisesRegex(context.ContextError, "exceeds"):
            context.build_context(self.baseline, "tester", ["TI_2"], max_bytes=2048)

    def test_expanded_access_scope_fits_bounded_context_for_every_role(self):
        # Includes the 17 requested cases and six adjacent helper cases to
        # exercise a possible Planner expansion, not new product obligations.
        ids = ([f"TC_1.{i}" for i in range(1, 5)]
               + [f"TC_2.{i}" for i in range(1, 10)]
               + [f"TC_3.{i}" for i in range(1, 11)]
               + ["RF_GA_5", "RNF_I_1", "RNF_IN_1", "RNF_L_3", "RNF_U_4"])
        for role in sorted(context.ROLES):
            with self.subTest(role=role):
                manifest, text = self.build(role, *ids)
                self.assertLessEqual(len(text), 200 * 1024)
                self.assertEqual(len(manifest["verification"]["selected_cases"]), 23)
                self.assertEqual(manifest["context_sha256"], context.sha256(text))
                self.assertEqual(manifest["context_size_bytes"], len(text))
                context.verify_context(self.snapshot, manifest, text)
        with self.assertRaisesRegex(context.ContextError, "role=implementer"):
            context.build_context(self.baseline, "implementer", ids, max_bytes=128 * 1024)

    def test_cli_writes_evidence_and_can_verify_from_git(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(StringIO()):
            output = Path(temporary)
            self.assertEqual(context.main(["--root", str(ROOT), "--role", "planner", "--ids", "RF_GA_5",
                                           "--output", str(output)]), 0)
            self.assertTrue((output / "context.md").is_file())
            payload = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["scope"], ["RF_GA_5"])
            self.assertEqual(context.main(["--root", str(ROOT), "--verify", str(output)]), 0)

    def test_cli_rejects_protected_output_path(self):
        with contextlib.redirect_stderr(StringIO()) as errors:
            result = context.main(["--root", str(ROOT), "--role", "planner", "--ids", "RF_GA_5",
                                   "--output", str(ROOT / context.GROUND)])
        self.assertEqual(result, 2)
        self.assertIn("outside protected", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
