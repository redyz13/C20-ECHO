"""Verify the Cloud Agent receives a reproducible implementer context."""

import contextlib
from copy import deepcopy
from io import StringIO
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/harness"))

from context import main as context_cli
from agent import oracle_contract
from control import Controller, Invalid, digest


class ImplementerContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controller = Controller(SimpleNamespace(repository="example/C20-ECHO"), {}, "schedule")
        issue = {"number": 7, "title": "Minor access", "body": "### Baseline references\nTC_2.3"}

        def planner(_role, _context, material, *, manifest):
            return {
                "schema": 1, "status": "READY_FOR_APPROVAL", "summary": "Add bounded verification",
                "implementation": ["Implement the applicable flow"], "acceptance": ["Verify the prescribed cases"],
                "risk": ["Preserve eligibility rules"], "incremental_checks": [], "scope": ["frontend/src/access.ts"],
                "independent_scope": ["frontend/tests/independent/access.test.ts"],
                "references": ["TC_2.3"], "cases": sorted(set(material["required_cases"]) | {"TC_2.5"}),
                "verification": "Use synthetic fixtures",
            }

        with patch("control.invoke", side_effect=planner):
            cls.plan = cls.controller.propose(issue, cls.controller.plan_context(issue))
        cls.approval = {"plan": cls.plan, "hash": digest(cls.plan), "plan_comment": 17}

    def test_exact_dispatch_recovers_and_verifies_role_specific_manifest(self):
        locator = self.plan["implementation_context"]
        instructions = self.controller.plan_instructions(7, self.approval)
        self.assertIn("/issues/7#issuecomment-17", instructions)
        self.assertIn(self.approval["hash"], instructions)
        self.assertIn(f"git fetch --no-tags --depth=1 origin {locator['revision']}", instructions)
        self.assertIn(f"git show {locator['revision']}:tools/harness/context.py", instructions)
        self.assertIn("--ids " + " ".join(locator["ids"]), instructions)
        self.assertIn(f"--expected-manifest-sha256 {locator['manifest_sha256']}", instructions)
        self.assertNotEqual(locator["manifest_sha256"], self.plan["context"])
        self.assertIn("TC_2.5", locator["ids"])
        with tempfile.TemporaryDirectory() as output, contextlib.redirect_stdout(StringIO()):
            self.assertEqual(context_cli(["--root", str(ROOT), "--revision", locator["revision"],
                                          "--role", "implementer", "--ids", *locator["ids"], "--output", output]), 0)
            self.assertEqual(context_cli(["--root", str(ROOT), "--verify", output,
                                          "--expected-manifest-sha256", locator["manifest_sha256"]]), 0)

    def test_dispatch_rejects_missing_or_malformed_context_locator(self):
        for field, value in (("revision", "main"), ("ids", ["TC_2.3;exit"]), ("manifest_sha256", "missing")):
            with self.subTest(field=field):
                approval = deepcopy(self.approval)
                approval["plan"]["implementation_context"][field] = value
                with self.assertRaisesRegex(Invalid, "Invalid Implementer context locator"):
                    self.controller.plan_instructions(7, approval)
        approval = deepcopy(self.approval)
        del approval["plan"]["implementation_context"]
        with self.assertRaisesRegex(Invalid, "no retrievable Implementer context"):
            self.controller.plan_instructions(7, approval)

    def test_sandbox_rnf_only_context_maps_to_the_canonical_rad_row(self):
        manifest, text = self.controller.retrieve("tester", ["RNF_U_4"])
        approval = {"plan": {"references": ["RNF_U_4"], "cases": [], "additional_verification": ["RNF_U_4"]}}
        self.assertIn(b"DG_6", text)
        self.assertEqual(oracle_contract(approval, manifest), {
            "required": {"RNF_U_4": ["docs/ground-truth/requirements/rad/non-functional/requirements.md"]}, "optional": {},
        })
