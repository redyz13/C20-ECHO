import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/harness"))

from model import (  # noqa: E402
    Invalid, allowed_path, authorize_approval, candidate_key, decide, dependencies,
    digest, enforce_diff, missing_obligations, object_json, plan, repair_progress,
    reports, validate_verdict,
)
from preview import load  # noqa: E402
from agent import CLI_DIAGNOSTIC_LIMIT, CLI_VERSION, cli_reply, invoke, response_failure  # noqa: E402


SOURCE = "backend/src/main/java/org/c20/echo/Access.java"
TEST = "frontend/tests/independent/login.test.tsx"
PLAN = {"schema": 1, "status": "READY_FOR_APPROVAL", "summary": "Login boundary",
        "references": ["RF_GA_4"], "scope": [SOURCE], "independent_scope": [TEST],
        "implementation": ["Use server-side authorization"], "acceptance": ["Access succeeds"],
        "verification": "Independent functional and negative tests", "cases": ["TC_1.1"],
        "risk": ["Preserve the authentication boundary"], "incremental_checks": []}
SNAPSHOT = {"issue": 1, "issue_hash": "current", "baseline": "authority", "policy": "trusted"}


def cli_frame(event, **data):
    return {"type": event, "id": "test", "parentId": None, "timestamp": "test", "data": data}


def cli_frames(content, *, extra=(), final_turn="0", exit_code=0, ending=()):
    return b"\n".join(json.dumps(item).encode("utf-8") for item in [
        cli_frame("session.start", copilotVersion=CLI_VERSION, sessionId="synthetic"),
        cli_frame("assistant.turn_start", turnId="0"),
        *extra,
        cli_frame("assistant.message", turnId=final_turn, toolRequests=[], content=content),
        cli_frame("assistant.turn_end", turnId=final_turn),
        *ending,
        {"type": "result", "sessionId": "synthetic", "exitCode": exit_code},
    ]) + b"\n"


class ModelTests(unittest.TestCase):
    def test_exact_plan_approval_survives_later_plan(self):
        first = plan(PLAN, SNAPSHOT, [], ["TC_1.1"], ["RF_GA_4"])
        second = {**first, "summary": "Another plan"}
        approved = authorize_approval("/echo approve " + digest(first), True,
                                      {digest(first): first, digest(second): second}, SNAPSHOT)
        self.assertEqual(approved, (digest(first), first))

    def test_spoofed_or_stale_approval(self):
        p = plan(PLAN, SNAPSHOT, [], ["TC_1.1"], ["RF_GA_4"])
        key = digest(p)
        for permitted, snapshot in ((False, SNAPSHOT), (True, {**SNAPSHOT, "policy": "different"})):
            with self.subTest(permitted=permitted, snapshot=snapshot), self.assertRaises(Invalid):
                authorize_approval("/echo approve " + key, permitted, {key: p}, snapshot)

    def test_plan_cannot_omit_canonical_test_case_or_override_reference(self):
        for edited in ({**PLAN, "cases": []}, {**PLAN, "references": ["RF_GA_5"]}):
            with self.assertRaises(Invalid):
                plan(edited, SNAPSHOT, [], ["TC_1.1"], ["RF_GA_4"])

    def test_protected_files_and_configurations_cannot_enter_plan(self):
        for path in ("docs/ground-truth/README.md", "docs/sources/RAD.pdf", ".github/workflows/ci.yml",
                     "backend/pom.xml", "frontend/package-lock.json", "frontend/.npmrc",
                     "frontend/src/../eslint.config.cjs", TEST):
            with self.subTest(path=path), self.assertRaises(Invalid):
                plan({**PLAN, "scope": [path]}, SNAPSHOT, [], ["TC_1.1"], ["RF_GA_4"])
        allowed_path("backend/src/main/resources/db/migration/V2__auth.sql")
        allowed_path("frontend/tests/independent/fixtures/login.json", True)

    def test_unapproved_or_renamed_tests_refused(self):
        change = {"filename": TEST, "status": "modified"}
        with self.assertRaises(Invalid):
            enforce_diff([change], [SOURCE], {})
        enforce_diff([change], [SOURCE], {TEST})
        with self.assertRaises(Invalid):
            enforce_diff([dict(change, status="renamed", previous_filename=SOURCE)], [SOURCE], {TEST})

    def test_dependencies_distinguish_blocking_contract_and_scope_conflict(self):
        self.assertEqual(dependencies("### Dependencies\ncontract #2\nscope #9\n"),
                         [{"kind": "contract", "issue": 2}, {"kind": "scope", "issue": 9}])
        for body in ("unknown #9", "scope #9\ncontract #9", "http://example.test"):
            with self.assertRaises(Invalid):
                dependencies("### Dependencies\n" + body)

    def test_json_duplicate_keys_and_invalid_patch_are_rejected(self):
        with self.assertRaises(Invalid):
            object_json('{"status":"PASS","status":"FAIL"}')
        with tempfile.TemporaryDirectory() as directory:
            proposal = Path(directory) / "proposal.json"
            proposal.write_text('{"tested":"bad","base":"bad","key":"bad","files":{}}', encoding="utf-8")
            with self.assertRaises(Invalid):
                load(proposal)

    def test_ci_is_bound_to_base_head_run_and_approval(self):
        pull = {"number": 123, "head": {"sha": "a" * 40}, "base": {"sha": "b" * 40}}
        run = {"head": "a" * 40, "base": "b" * 40, "sha": "c" * 40, "id": 17, "attempt": 1}
        key = candidate_key(pull, "approval", "policy", run)
        self.assertNotEqual(key, candidate_key(pull, "different approval", "policy", run))
        self.assertNotEqual(key, candidate_key(pull, "approval", "policy", {**run, "attempt": 2}))
        with self.assertRaises(Invalid):
            candidate_key(pull, "approval", "policy", {**run, "base": "d" * 40})

    def test_obligations_do_not_count_skipped_or_implementation_tests(self):
        self.assertEqual(missing_obligations({
            "it": {"status": "pass", "file": TEST, "tcs": ["TC_1.1"], "requirements": ["RF_GA_4"]},
            "skip": {"status": "skipped", "file": TEST, "tcs": ["TC_2.3"]},
            "unit": {"status": "pass", "file": SOURCE, "tcs": ["TC_6.1"]},
        }, ["TC_1.1", "TC_2.3", "TC_6.1"], ["RF_GA_4", "RNF_A_4"]),
            ["RNF_A_4", "TC_2.3", "TC_6.1"])


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)

    def junit(self, content):
        path = Path(self.scratch.name) / "junit.xml"
        path.write_text(content, encoding="utf-8")
        return {"frontend": [path]}

    def test_junit_pass_fail_error_skip_and_scope(self):
        paths = self.junit(
            '<testsuite tests="4" name="test" file="' + TEST + '">'
            '<testcase classname="A" name="TC_2.3 valid"/>'
            '<testcase classname="A" name="x"><failure message="m"/></testcase>'
            '<testcase classname="A" name="y"><error/></testcase>'
            '<testcase classname="A" name="z"><skipped/></testcase></testsuite>'
        )
        cases = reports(paths, {"frontend": 1})
        self.assertEqual({item["status"] for item in cases.values()}, {"pass", "failure", "error", "skipped"})
        self.assertEqual(cases["frontend::A::TC_2.3 valid"]["tcs"], ["TC_2.3"])
        self.assertEqual(cases["frontend::A::x"]["file"], TEST)
        with self.assertRaises(Invalid):
            reports(paths, {"frontend": 0})

    def test_junit_rejects_duplicate_and_missing_reports(self):
        for content in (
            '<testsuite tests="2"><testcase name="x"/><testcase name="x"/></testsuite>',
            '<testsuite tests="2"><testcase name="x"/></testsuite>',
            '<testsuite tests="0"/>',
            '<!DOCTYPE testsuite><testsuite tests="1"><testcase name="x"/></testsuite>',
        ):
            with self.subTest(content=content), self.assertRaises(Invalid):
                reports(self.junit(content), {"frontend": 0})
        with self.assertRaises(Invalid):
            reports({"frontend": []}, {"frontend": 0})

    def test_mixed_failure_routing_and_bad_test_attribution(self):
        observed = {"test": {"status": "failure", "file": TEST}, "app": {"status": "error"}}
        common = {"confidence": "HIGH", "reference": "Actual source", "evidence": "Actual failure"}
        reports_data = {"failures": [
            {"id": "test", "kind": "TEST_DEFECT", "files": [TEST], **common},
            {"id": "app", "kind": "IMPLEMENTATION_DEFECT", "files": [], **common},
        ]}
        self.assertEqual(decide(observed, reports_data, [TEST], ["Actual source"])[0], "TEST_REPAIR")
        self.assertEqual(decide(observed, reports_data, [], ["Actual source"])[0], "IMPLEMENTATION_REPAIR")
        reports_data["failures"][1]["kind"] = "POLICY"
        self.assertEqual(decide(observed, reports_data, [TEST], ["Actual source"])[0], "HUMAN_REVIEW")
        reports_data["failures"].pop()
        with self.assertRaises(Invalid):
            decide(observed, reports_data, [TEST], ["Actual source"])

    def test_repair_progress_needs_actual_pass_and_preserves_oracles(self):
        before = {"test": {"status": "failure"}, "app": {"status": "error"}, "green": {"status": "pass"}}
        after = {**before, "test": {"status": "pass"}}
        self.assertEqual(repair_progress(before, after, ["test"]), ["test"])
        for bad in (
            {**before, "test": {"status": "failure", "details": "message changed"}},
            {**after, "green": {"status": "skipped"}},
            {**after, "green": {"status": "error"}},
            {"test": {"status": "pass"}, "app": {"status": "error"}},
        ):
            with self.assertRaises(Invalid):
                repair_progress(before, bad, ["test"])

    def test_audit_and_review_must_reference_retrieved_material(self):
        args = ({"PASS", "CHANGES_REQUESTED", "INCONCLUSIVE"}, {"docs/rf.md"})
        for verdict in ("PASS", "CHANGES_REQUESTED"):
            self.assertEqual(validate_verdict(
                {"verdict": verdict, "evidence": "checked", "references": ["docs/rf.md"]}, *args
            ), verdict)
        with self.assertRaises(Invalid):
            validate_verdict({"verdict": "PASS", "evidence": "checked", "references": ["other"]}, *args)

    def test_verdict_diagnoses_evidence_presence_type_empty_and_size_separately(self):
        from model import TEXT_LIMIT, response_contract
        args = ({"PASS", "CHANGES_REQUESTED", "INCONCLUSIVE"}, ["docs/rf.md"])
        good = {"verdict": "CHANGES_REQUESTED", "evidence": "x" * TEXT_LIMIT, "references": ["docs/rf.md"]}
        self.assertEqual(validate_verdict(good, *args), "CHANGES_REQUESTED")
        for malformed, reason in (
            ({key: value for key, value in good.items() if key != "evidence"}, "missing required fields: evidence"),
            ({**good, "evidence": ["text"]}, "evidence must be a string"),
            ({**good, "evidence": " \n"}, "evidence must contain non-whitespace text"),
            ({**good, "evidence": "x" * (TEXT_LIMIT + 1)}, f"evidence exceeds {TEXT_LIMIT} characters"),
            ({**good, "verdict": "APPROVE"}, "verdict must be one of"),
            ({**good, "references": [0]}, r"references\[0\] must be a string"),
            ({**good, "references": ["invented"]}, r"references\[0\] must be a verbatim path"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(Invalid, reason):
                validate_verdict(malformed, *args)
        replay = {"green": True, "check_exit_codes": {"java": 0}, "test_executions": {"one": {"status": "pass"}}}
        for role, observation in (("test-repair-auditor", replay), ("reviewer", None)):
            material = {"citations": args[1], "current_replay": observation}
            contract = response_contract(role, material)
            self.assertIn(str(TEXT_LIMIT), contract["evidence"])
            self.assertEqual(validate_verdict(contract["format_example"], *args, observation), "INCONCLUSIVE")

    def test_auditor_validates_current_machine_observations_and_can_reject_green_replay(self):
        from model import replay_observation

        replay = {"green": True, "check_exit_codes": {"java": 0},
                  "test_executions": {"existing-case": {"status": "pass"}}}
        args = ({"PASS", "CHANGES_REQUESTED", "INCONCLUSIVE"}, ["docs/rf.md"], replay)
        reply = {"verdict": "CHANGES_REQUESTED", "evidence": "The assertion no longer checks the expected role.",
                 "references": ["docs/rf.md"]}
        self.assertEqual(validate_verdict(reply, *args), "CHANGES_REQUESTED")
        with self.assertRaisesRegex(Invalid, "must contain only"):
            validate_verdict({**reply, "observed_replay": replay_observation(replay)}, *args)
        with self.assertRaisesRegex(Invalid, "CI exit-code claim in evidence conflicts"):
            validate_verdict({**reply, "evidence": "The Java CI check failed with exit code 1."}, *args)
        with self.assertRaisesRegex(Invalid, "Replay lacks complete"):
            replay_observation({**replay, "test_executions": {}})
        with self.assertRaisesRegex(Invalid, "Replay green status conflicts"):
            replay_observation({**replay, "check_exit_codes": {"java": 1}})

    def test_triage_rejects_bad_nested_field_and_invented_reference(self):
        observed = {"opaque-test-id": {"status": "failure", "file": TEST}}
        good = {"id": "opaque-test-id", "kind": "TEST_DEFECT", "confidence": "HIGH",
                "reference": "docs/source.md", "evidence": "Observed", "files": [TEST]}
        for entry, reason in (
            ([], "must be a JSON object"),
            ({**good, "kind": {}}, "kind must be a string"),
            ({**good, "confidence": "MEDIUM"}, "confidence must be one of"),
            ({**good, "reference": "made up"}, "reference must be a verbatim path"),
            ({**good, "files": [[]]}, r"files\[0\] must be a string"),
        ):
            with self.assertRaisesRegex(Invalid, reason):
                decide(observed, {"failures": [entry]}, [TEST], ["docs/source.md"])

    def test_tester_file_contract_shows_an_exact_authorized_path_in_the_response_envelope(self):
        from model import response_contract

        for mode in ("initial", "coverage", "repair"):
            with self.subTest(mode=mode):
                result = response_contract("tester", {"mode": mode, "allowed_files": [TEST]})
                from agent import framed_test_files
                example = result["file_transport"]["example"]
                normalized = framed_test_files(example, {TEST})
                self.assertEqual(list(normalized), result["fields"])
                self.assertEqual(list(normalized["files"]), [TEST])
                self.assertEqual(normalized["files"][TEST], "<complete raw source text>\n")
                self.assertIn("not JSON", result["envelope_rules"])
                self.assertNotIn("format_example", result)

    def test_scoped_evidence_is_bound_to_objective_file_and_never_closes_product_obligations(self):
        from model import incremental_checks, issue_verification, missing_issue_obligations
        requirements = ["RNF_U_4", "RNF_P_1", "RNF_L_4", "RNF_A_1"]
        checks = [
            {"requirement": identifier, "criterion": 1, "scope": ["frontend/app/index.tsx"], "test": TEST,
             "observation": observation, "remaining": remaining}
            for identifier, observation, remaining in zip(requirements, (
                "Home layout at a compact width", "The UI stays responsive during one pending request",
                "A requester cannot see the listener's private fields in this view", "One escalation is recorded and visible to its Supervisor within 30 seconds under stable conditions",
            ), (
                "Other features and browser versions", "Other calls to external resources",
                "Other actors, views and data flows", "Other escalation paths and stable load conditions",
            ))
        ]
        plan = {"snapshot": SNAPSHOT, "scope": ["frontend/app/index.tsx"], "independent_scope": [TEST],
                "acceptance": ["Observe the changed screen"], "cases": ["TC_1.1"], "additional_verification": requirements}
        plan["incremental_checks"] = incremental_checks(plan, checks)
        verification = issue_verification(plan)
        legacy = {"old": {"file": TEST, "status": "pass", "tcs": [], "requirements": requirements}}
        self.assertEqual(len(missing_issue_obligations(legacy, plan["cases"], plan["incremental_checks"])), 5)
        executions = {"canonical": {"file": TEST, "status": "pass", "tcs": ["TC_1.1"]}}
        for check in verification["incremental_checks"]:
            executions[check["id"]] = {"file": TEST, "status": "pass", "tcs": [], "incremental_checks": [check["id"]]}
        self.assertEqual(missing_issue_obligations(executions, plan["cases"], plan["incremental_checks"]), [])
        self.assertEqual(verification["product_requirements_open"], requirements)
        first = plan["incremental_checks"][0]["id"]
        executions[first]["file"] = "frontend/tests/independent/unapproved.test.tsx"
        self.assertEqual(missing_issue_obligations(executions, plan["cases"], plan["incremental_checks"]), [first])
        amended = [{**checks[0], "observation": "Home layout at two widths"}, *checks[1:]]
        self.assertNotEqual(incremental_checks(plan, amended)[0]["id"], first)
        with self.assertRaisesRegex(Invalid, "each additional verification requirement"):
            incremental_checks(plan, checks[:-1])
        with self.assertRaisesRegex(Invalid, "exact application scope"):
            incremental_checks(plan, [{**checks[0], "scope": ["frontend/app/outside.tsx"]}, *checks[1:]])

    def test_browser_increment_needs_measured_layout_for_every_approved_engine(self):
        from model import incremental_checks, missing_issue_obligations
        fixture = "frontend/tests/independent/fixtures/home.browser.json"
        plan = {"snapshot": SNAPSHOT, "scope": ["frontend/app/index.tsx"], "independent_scope": [fixture],
                "acceptance": ["Observe no horizontal overflow"], "additional_verification": ["RNF_U_4"]}
        checks = incremental_checks(plan, [{"requirement": "RNF_U_4", "criterion": 1, "scope": plan["scope"],
            "test": fixture, "observation": "Measure actual overflow", "remaining": "Other features and versions",
            "browser": {"engines": ["chrome", "firefox"], "route": "/", "widths": [375, 1024],
                        "region": "[data-testid=scroll]", "visible": ["h1"]}}])
        objective = checks[0]["id"]
        observations = [dict(viewport=width, visible=True, documentWidth=width, documentContent=width,
                             regionWidth=width, regionContent=width) for width in [375, 1024]]
        cases = {}
        for engine in ("chrome", "firefox"):
            identity = "frontend-browser::fixture::" + engine
            cases[identity] = {"id": identity, "status": "pass", "file": fixture, "tcs": [],
                               "incremental_checks": [objective], "browser": {"engine": engine, "version": "1.2",
                               "route": "/", "widths": [375, 1024], "measurements": observations}}
        self.assertEqual(missing_issue_obligations(dict(list(cases.items())[:1]), [], checks), [objective])
        self.assertEqual(missing_issue_obligations(cases, [], checks), [])
        observations[0]["regionContent"] = 376
        self.assertEqual(missing_issue_obligations(cases, [], checks), [objective])


class FormatCorrectionTests(unittest.TestCase):
    def test_all_roles_revalidate_and_keep_the_same_task(self):
        from agent import CLI_MODES, validated_response
        from model import require_fields

        for role, modes in CLI_MODES.items():
            for mode in modes:
                with self.subTest(role=role, mode=mode):
                    original = {"mode": mode, "evidence": {"exact": "immutable"}, "correction": "Prior semantic rejection"}
                    tasks = []

                    def request(task):
                        tasks.append(task)
                        return {"extra": "discarded"} if len(tasks) == 1 else {"required": "valid"}

                    def validate(reply):
                        require_fields(reply, ("required",))
                        return reply["required"]

                    self.assertEqual(validated_response(role, mode, original, request, validate), "valid")
                    self.assertEqual(len(tasks), 2)
                    self.assertEqual(tasks[0], original)
                    self.assertIsNot(tasks[0], original)
                    self.assertIn("Prior semantic rejection", tasks[1]["correction"])
                    self.assertIn("missing required fields: required", tasks[1]["correction"])
                    self.assertEqual(tasks[1]["evidence"], original["evidence"])
                    self.assertEqual(original["correction"], "Prior semantic rejection")

    def test_transport_failure_is_corrected_but_timeout_and_semantic_errors_are_not(self):
        from agent import AgentFailure, FORMAT_FAILURES, validated_response
        from unittest.mock import Mock

        for category in sorted(FORMAT_FAILURES):
            with self.subTest(category=category):
                request = Mock(side_effect=[AgentFailure("planner", "planning", category, "Bad response", True), {"ok": True}])
                self.assertEqual(validated_response("planner", "planning", {}, request, lambda value: value), {"ok": True})
                self.assertEqual(request.call_count, 2)
        for category in ("timeout", "service", "authentication", "response-semantic"):
            request = Mock(side_effect=AgentFailure("planner", "planning", category, "Not a format failure", True))
            with self.subTest(category=category), self.assertRaises(AgentFailure):
                validated_response("planner", "planning", {}, request, lambda value: value)
            self.assertEqual(request.call_count, 1)

    def test_persistent_malformed_response_fails_closed_after_one_correction(self):
        from agent import AgentFailure, validated_response
        from model import require_fields
        from unittest.mock import Mock

        request = Mock(return_value={"files": {}, "unauthorized": "not accepted"})
        with self.assertRaisesRegex(AgentFailure, "unexpected fields: unauthorized"):
            validated_response("tester", "repair", {}, request, lambda value: require_fields(value, ("files",)))
        self.assertEqual(request.call_count, 2)

    def test_planner_incremental_contract_matches_validator_and_rejects_resource_fixture(self):
        from model import incremental_checks, response_contract, EXECUTABLE_TEST_SUFFIXES

        resource = "backend/src/test/resources/independent/fixtures/identity.json"
        approved = {**PLAN, "snapshot": SNAPSHOT, "additional_verification": ["RNF_IN_1"],
                    "independent_scope": [TEST, resource]}
        check = {"requirement": "RNF_IN_1", "criterion": 1, "scope": [SOURCE], "test": resource,
                 "observation": "Check simulated identity", "remaining": "Later workflows"}
        contract = response_contract("planner", approved)
        for suffix in EXECUTABLE_TEST_SUFFIXES:
            self.assertIn(suffix, contract["incremental_checks"]["test"])
        self.assertIn("ordinary JSON", contract["incremental_checks"]["test"])
        self.assertIn("snapshot", contract["envelope_rules"])
        with self.assertRaisesRegex(Invalid, "must be an executable test"):
            incremental_checks(approved, [check])
        self.assertEqual(incremental_checks(approved, [{**check, "test": TEST}])[0]["test"], TEST)


class AgentTransportTests(unittest.TestCase):
    def setUp(self):
        auth = patch("agent.os", SimpleNamespace(environ={"ECHO_COPILOT_REQUEST_TOKEN": "fixture-only"}))
        auth.start()
        self.addCleanup(auth.stop)

    def test_transport_leaves_format_retry_to_the_role_budget(self):
        with patch("agent.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout=cli_frames("not JSON"))) as calls:
            with self.assertRaisesRegex(Invalid, "response-syntax"):
                invoke("planner", "scope", {})
        self.assertEqual(calls.call_count, 1)
        invocation = calls.call_args.args[0]
        self.assertIn("--read-only", invocation)
        self.assertIn("--env=COPILOT_GITHUB_TOKEN", invocation)
        self.assertNotIn("--env=GH_TOKEN", invocation)
        self.assertNotIn("--env=COPILOT_ASSIGN_TOKEN", invocation)
        self.assertEqual(invocation[invocation.index("--output-format") + 1], "json")
        self.assertIn("--no-auto-update", invocation)
        self.assertIn("--sync-session=off", invocation)

    def test_native_jsonl_response_is_revalidated_after_a_missing_field(self):
        from agent import validated_response
        from model import require_fields

        malformed = subprocess.CompletedProcess([], 0, stdout=cli_frames('{}'))
        valid = subprocess.CompletedProcess([], 0, stdout=cli_frames('{"files":{"frontend/tests/independent/login.test.tsx":"test text"}}'))
        tasks = []
        material = {"mode": "repair", "allowed_files": [TEST], "correction": None}

        def request(task):
            tasks.append(task)
            return invoke("tester", "Specification", task)

        def validate(reply):
            require_fields(reply, ("files",))
            return reply["files"]

        with patch("agent.subprocess.run", side_effect=[malformed, valid]) as calls:
            self.assertEqual(validated_response("tester", "repair", material, request, validate), {TEST: "test text"})
        self.assertEqual(calls.call_count, 2)
        self.assertIn("missing required fields: files", tasks[1]["correction"])
        self.assertEqual(tasks[1]["allowed_files"], material["allowed_files"])

    def test_framed_source_round_trips_without_json_escaping_in_all_file_modes(self):
        from control import Controller
        from model import TEST_FILE_PROTOCOL
        second = "backend/src/test/java/org/c20/echo/access/independent/AdultAccessFlowTest.java"
        source = 'test("TC_1.1", () => expect("\\n").toBe("\\n"));\n// café 😀\n// ```\n\n'
        java = 'class AdultAccessFlowTest { String text = "quoted"; }\n'
        sources = {TEST: source, second: java}
        framed = TEST_FILE_PROTOCOL + "\n" + "".join(
            f"ECHO-FILE {path}\n{body}ECHO-END-FILE\n" for path, body in sources.items()
        ) + "ECHO-END"
        # A real CLI envelope with the same empty reasoning and read-tool
        # events observed in the sandbox, then a single final answer.
        extra = (cli_frame("assistant.message", turnId="0", content="", toolRequests=[{"name": "view"}]),
                 cli_frame("tool.execution_complete", success=True),
                 cli_frame("assistant.turn_end", turnId="0"), cli_frame("assistant.turn_start", turnId="1"),
                 cli_frame("assistant.message", turnId="1", content="", toolRequests=[]))
        for mode in ("initial", "coverage", "repair"):
            with self.subTest(mode=mode), patch("agent.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, stdout=cli_frames(framed, extra=extra, final_turn="1")
            )) as runner:
                reply = invoke("tester", "Specification", {"mode": mode, "allowed_files": list(sources)})
                self.assertEqual(reply, {"files": sources})
                self.assertEqual(Controller.test_files(reply["files"], sources), sources)
                command = runner.call_args.args[0]
                self.assertIn("--read-only", command)
                self.assertIn("--available-tools=view,grep,glob", command)
                self.assertIn("--allow-tool=read", command)
                self.assertIn("response_contract.file_transport", command[-1])
                self.assertEqual(runner.call_count, 1)
        self.assertEqual(cli_reply(cli_frames(framed + "\n"), file_paths=set(sources)), {"files": sources})

    def test_framed_transport_rejects_mixed_incomplete_or_unauthorized_responses(self):
        from model import TEST_FILE_BYTES, TEST_FILE_LIMIT, TEST_FILE_PROTOCOL
        from agent import framed_test_files
        source = f"ECHO-FILE {TEST}\ntest('TC_1.1', () => {{}});\nECHO-END-FILE\n"
        valid = f"{TEST_FILE_PROTOCOL}\n{source}ECHO-END\n"
        other = "frontend/tests/independent/other.test.tsx"
        for invalid in (
            valid + "Explanation", "Explanation\n" + valid, valid + valid,
            valid + '{"files":{}}', "```\n" + valid + "```", valid.replace("ECHO-END\n", ""),
            valid.replace("ECHO-END-FILE\n", ""), valid.replace("ECHO-END-FILE\n", "ECHO-END\n"),
            valid.replace("ECHO-END-FILE\n", f"ECHO-FILE {other}\nECHO-END-FILE\n"),
            valid.replace("ECHO-END-FILE\n", f"{TEST_FILE_PROTOCOL}\nECHO-END-FILE\n"),
            valid.replace(TEST, other), valid.replace(TEST, "../" + TEST),
            valid.replace(TEST, SOURCE), f"{TEST_FILE_PROTOCOL}\n{source}{source}ECHO-END\n",
            f"{TEST_FILE_PROTOCOL}\nECHO-END\n", valid.replace("\n", "\r\n"),
            valid.replace("test(", "\0test("), valid.replace("test('TC_1.1', () => {});", " "),
            valid.replace("test('TC_1.1', () => {});", "é" * TEST_FILE_BYTES),
        ):
            with self.subTest(size=len(invalid)), self.assertRaises(Invalid):
                cli_reply(cli_frames(invalid), file_paths={TEST})
        authorized = {f"frontend/tests/independent/file-{i}.test.tsx" for i in range(TEST_FILE_LIMIT + 1)}
        oversized = TEST_FILE_PROTOCOL + "\n" + "".join(
            f"ECHO-FILE {path}\ntest('x', () => {{}});\nECHO-END-FILE\n" for path in sorted(authorized)
        ) + "ECHO-END"
        with self.assertRaisesRegex(Invalid, "file count limit"):
            framed_test_files(oversized, authorized)
        # Even an erroneously authorized application path cannot pass the independent authority check.
        with self.assertRaisesRegex(Invalid, "noncanonical or protected path"):
            framed_test_files(valid.replace(TEST, SOURCE), {SOURCE})

    def test_framed_transport_never_replaces_content_or_other_roles_validation(self):
        from control import Controller
        from model import TEST_FILE_PROTOCOL
        raw = f"{TEST_FILE_PROTOCOL}\nECHO-FILE {TEST}\ntest.skip('TC_1.1', () => {{}});\nECHO-END-FILE\nECHO-END"
        with self.assertRaises(Invalid):
            cli_reply(cli_frames(raw))  # planner, oracle, triage, auditor, reviewer stay JSON-only
        decoded = cli_reply(cli_frames(raw), file_paths={TEST})
        with self.assertRaisesRegex(Invalid, "may not disable tests"):
            Controller.test_files(decoded["files"], {TEST})
        for legacy in ({"files": {TEST: "test text\n"}}, {TEST: "test text\n"}):
            self.assertEqual(cli_reply(cli_frames(json.dumps(legacy)), file_paths={TEST}), legacy)
        for ambiguous in ('{}\n{}', '{"files":{}}\nExplanation', '{"files":{},"files":{}}'):
            with self.assertRaises(Invalid):
                cli_reply(cli_frames(ambiguous), file_paths={TEST})

    def test_rejected_final_payload_diagnostics_distinguish_suffix_without_content(self):
        from agent import cli_event_structure
        for suffix, kind in (("\n{\"other\":\"sensitive\"}", "object"), ("\n[]", "array"),
                             ("\n```", "fence"), ("\nsensitive explanation", "other"), ("", "none")):
            text = '{"private":"sensitive"}' + suffix
            frame = cli_frame("assistant.message", turnId="0", phase="final_answer", content=text)
            stream = cli_event_structure(cli_frames("", extra=(frame,)))
            shape, = (event["payload_shape"] for event in stream["events"] if "payload_shape" in event)
            self.assertEqual(shape, {"bytes": len(text.encode("utf-8")), "kind": "json-object", "suffix": kind})
            self.assertNotRegex(json.dumps(stream), r"sensitive|private")

    def test_strict_native_envelope_single_fence_and_intermediate_tool_event(self):
        extra = ({"type": "assistant.message", "id": "read", "parentId": "test", "timestamp": "test",
                  "data": {"turnId": "0", "content": "Reading the specification", "toolRequests": [{"name": "view"}]}},)
        response = '{"verdict":"INCONCLUSIVE","references":["docs/rf.md"],"evidence":"Synthetic."}'
        self.assertEqual(cli_reply(cli_frames(response, extra=extra)), json.loads(response))
        transitions = (*extra,
                       {**extra[0], "type": "assistant.turn_end", "data": {"turnId": "0"}},
                       {**extra[0], "type": "assistant.turn_start", "data": {"turnId": "1"}})
        self.assertEqual(cli_reply(cli_frames(response, extra=transitions, final_turn="1")), json.loads(response))
        self.assertEqual(cli_reply(cli_frames("```json\n" + response + "\n```")), json.loads(response))
        final = {**extra[0], "data": {"turnId": "0", "content": response, "toolRequests": []}}
        with self.assertRaisesRegex(Invalid, "multiple final"):
            cli_reply(cli_frames(response, extra=(final,)))

    def test_live_cli_sequence_of_empty_messages_before_tools_and_final_answer(self):
        blank = cli_frame("assistant.message", turnId="0", toolRequests=[], content="")
        tool = cli_frame("assistant.message", turnId="0", toolRequests=[{"name": "view"}],
                         phase="commentary", content="Reading the specification")
        next_turn = cli_frame("assistant.message", turnId="1", toolRequests=[], content="")
        extra = (blank, blank, tool, cli_frame("tool.execution_complete", success=True),
                 cli_frame("assistant.turn_end", turnId="0"), cli_frame("assistant.turn_start", turnId="1"),
                 next_turn, next_turn)
        raw = cli_frames('{"verdict":"PASS"}', extra=extra, final_turn="1", ending=(cli_frame("assistant.idle"),))
        self.assertEqual(cli_reply(raw), {"verdict": "PASS"})

    def test_commentary_and_optional_tool_requests_do_not_create_extra_answers(self):
        commentary = cli_frame("assistant.message", turnId="0", phase="commentary", content="Checking evidence")
        final = cli_frame("assistant.message", turnId="0", phase="final_answer", content='{"verdict":"PASS"}')
        self.assertEqual(cli_reply(cli_frames("", extra=(commentary, final))), {"verdict": "PASS"})
        with self.assertRaisesRegex(Invalid, "multiple final"):
            cli_reply(cli_frames('{"verdict":"PASS"}', extra=(commentary, final)))
        with self.assertRaisesRegex(Invalid, "toolRequests must be an array"):
            cli_reply(cli_frames("{}", extra=(
                cli_frame("assistant.message", turnId="0", content="", toolRequests=None),
            )))

    def test_reply_requires_matching_turn_and_session_result(self):
        with self.assertRaisesRegex(Invalid, "unexpected turn"):
            cli_reply(cli_frames("{}", final_turn="1"))
        raw = cli_frames("{}").replace(b'"sessionId": "synthetic", "exitCode"',
                                       b'"sessionId": "another", "exitCode"')
        with self.assertRaisesRegex(Invalid, "Unexpected CLI result record"):
            cli_reply(raw)

    def test_empty_truncated_malformed_and_ambiguous_responses_have_distinct_categories(self):
        missing_result = b"\n".join(cli_frames("{}").splitlines()[:-1])
        for raw, category in (
            (b"", "response-empty"),
            (cli_frames(" "), "response-empty"),
            (cli_frames('{"verdict":'), "response-incomplete"),
            (missing_result, "response-incomplete"),
            (cli_frames('{"x":"text'), "response-incomplete"),
            (cli_frames('{"x":]'), "response-syntax"),
            (cli_frames('{"x":1,"x":2}'), "response-syntax"),
            (cli_frames('{"x":NaN}'), "response-syntax"),
            (cli_frames('{}\n{}'), "response-transport"),
            (cli_frames('```json\n{}\n```\nExtra'), "response-transport"),
            (cli_frames("[]"), "response-schema"),
            (b'{"verdict":"PASS"}', "response-transport"),
        ):
            with self.subTest(category=category, raw=raw[:12]), patch(
                "agent.subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout=raw)
            ):
                with self.assertRaisesRegex(Invalid, category):
                    invoke("planner", "scope", {})

    def test_failure_artifacts_keep_identity_and_category_without_raw_data(self):
        with tempfile.TemporaryDirectory() as output, patch.dict(
            sys.modules["agent"].os.environ, {"ECHO_MANIFESTS": output, "GITHUB_RUN_ID": "50", "GITHUB_RUN_ATTEMPT": "1"}
        ), patch("agent.subprocess.run") as runner:
            runner.side_effect = [
                subprocess.CompletedProcess([], 1, stdout=b"private prompt",
                                            stderr=b"HTTP 503 token=placeholder redaction@example.org"),
                subprocess.CompletedProcess([], 0, stdout=cli_frames('{"summary":"private email@example.org"}')),
            ]
            with self.assertRaisesRegex(Invalid, r"\[service\]"):
                invoke("planner", "private context", {"issue": "private task"})
            reply = invoke("planner", "private context", {"issue": "private task"})
            with self.assertRaises(Invalid) as rejected:
                plan(reply, SNAPSHOT, [], [], [], response=True)
            self.assertEqual(response_failure("planner", "planning", reply, rejected.exception).category, "response-schema")
            files = list((Path(output) / "diagnostics").glob("*.json"))
            self.assertEqual(len(files), 2)
            diagnostics = [json.loads(path.read_text(encoding="utf-8")) for path in files]
            self.assertEqual({item["category"] for item in diagnostics}, {"service", "response-schema"})
            self.assertEqual(len({item["task_sha256"] for item in diagnostics}), 1)
            self.assertEqual({item["run_attempt"] for item in diagnostics}, {"1"})
            self.assertNotRegex(json.dumps(diagnostics), r"private|placeholder|example.org")

    def test_transport_diagnostic_retains_only_bounded_event_structure(self):
        message = cli_frame("assistant.message", turnId="0", content="sensitive payload", toolRequests=[],
                            phase="sensitive phase", reasoningText="sensitive reasoning")
        raw = cli_frames('{"evidence":"sensitive answer"}', extra=(message,) * (CLI_DIAGNOSTIC_LIMIT + 1))
        raw = raw.replace(b'"turnId": "0"', b'"turnId": "sensitive turn"')
        result = subprocess.CompletedProcess([], 0, stdout=raw + b"sensitive unreadable record")
        with tempfile.TemporaryDirectory() as output, patch.dict(
            sys.modules["agent"].os.environ, {"ECHO_MANIFESTS": output}
        ), patch("agent.subprocess.run", return_value=result):
            with self.assertRaisesRegex(Invalid, "response-transport"):
                invoke("planner", "sensitive context", {})
            path, = (Path(output) / "diagnostics").glob("*.json")
            receipt = json.loads(path.read_text(encoding="utf-8"))
        self.assertNotIn("sensitive", json.dumps(receipt))
        stream = receipt["stream"]
        self.assertTrue(stream["truncated"])
        self.assertEqual(stream["unreadable"], 1)
        self.assertEqual(stream["counts"]["assistant.message"], CLI_DIAGNOSTIC_LIMIT + 2)
        self.assertEqual(len(stream["events"]), CLI_DIAGNOSTIC_LIMIT)
        self.assertEqual(stream["events"][0], {
            "type": "assistant.message", "turn": 0, "content": "nonblank", "phase": "other", "tools": 0,
        })
        self.assertEqual(stream["events"][-1], {"type": "result", "exit_code": 0})

    def test_native_empty_final_response_with_nonzero_exit_is_not_a_generic_cli_failure(self):
        error = {"type": "session.error", "id": "test", "parentId": None, "timestamp": "test",
                 "data": {"errorType": "query", "message": "No response was returned. Send your message again to retry."}}
        result = subprocess.CompletedProcess([], 1, stdout=cli_frames("", exit_code=1, ending=(error,)))
        with patch("agent.subprocess.run", return_value=result):
            with self.assertRaisesRegex(Invalid, "response-empty"):
                invoke("planner", "scope", {})

    def test_file_tester_timeout_budget_is_bounded_and_mode_specific(self):
        from agent import CLI_TIMEOUT, TESTER_FILE_TIMEOUT
        result = subprocess.CompletedProcess([], 0, stdout=cli_frames('{}'))
        for role, mode, budget in (("planner", "planning", CLI_TIMEOUT), ("reviewer", "review", CLI_TIMEOUT),
                                  ("triage", "triage", CLI_TIMEOUT), ("tester", "initial", TESTER_FILE_TIMEOUT),
                                  ("tester", "coverage", TESTER_FILE_TIMEOUT), ("tester", "repair", TESTER_FILE_TIMEOUT)):
            with self.subTest(role=role, mode=mode), patch("agent.subprocess.run", return_value=result) as runner:
                invoke(role, "scope", {"mode": mode, "allowed_files": [TEST]})
                self.assertEqual(runner.call_args.kwargs["timeout"], budget)
        self.assertEqual(CLI_TIMEOUT, 160)
        self.assertEqual(TESTER_FILE_TIMEOUT, 360)

    def test_large_audit_diff_is_preserved_in_read_only_companion(self):
        from agent import ROLE_TASK_LIMIT
        from model import canonical, response_contract
        material = {"mode": "audit", "candidate_changes": [
            {"filename": f"frontend/src/file{i}.tsx", "patch": "x" * 4000, "status": "modified"}
            for i in range(24)], "before_ci": {"test_executions": "b" * 24735},
            "current_replay": {"test_executions": "a" * 22480}, "oracle": {"oracles": ["frozen"]},
            "plan": {"scope": [SOURCE], "acceptance": ["unchanged"]}, "proposed_files": {TEST: "test source"}}
        full = {**material, "response_contract": response_contract("test-repair-auditor", material)}
        self.assertGreater(len(canonical(full)), ROLE_TASK_LIMIT)
        def inspect(command, **kwargs):
            root = Path(kwargs["cwd"])
            task = json.loads((root / "task.json").read_text(encoding="utf-8"))
            self.assertLessEqual(len(canonical(task)), ROLE_TASK_LIMIT)
            ref = task["candidate_changes"]
            self.assertEqual(ref["$evidence_file"], "evidence/candidate_changes.json")
            raw = (root / ref["$evidence_file"]).read_bytes()
            self.assertEqual(len(raw), ref["json_characters"])
            task["candidate_changes"] = json.loads(raw)
            self.assertEqual(digest(task["candidate_changes"]), ref["sha256"])
            self.assertEqual(canonical(task), canonical(full))
            self.assertTrue(any("dst=/task,readonly" in part for part in command))
            self.assertIn("complete original JSON value", command[-1])
            return subprocess.CompletedProcess([], 0, stdout=cli_frames('{}'))
        with patch("agent.subprocess.run", side_effect=inspect) as runner:
            invoke("test-repair-auditor", "specification", material)
            self.assertEqual(runner.call_count, 1)

    def test_transport_handles_large_review_and_multiple_evidence_fields(self):
        from agent import role_task_transport, ROLE_TASK_LIMIT
        from model import canonical
        for role, material in (("reviewer", {"changes": ["x" * 90000], "test_results": {"case": "y" * 80000}}),
                               ("test-repair-auditor", {"candidate_changes": ["x" * 90000],
                                "before_ci": {"cases": "y" * 80000}, "current_replay": {"cases": "z" * 80000}})):
            with self.subTest(role=role):
                original = {**material, "oracle": {"fixed": True}, "plan": {"fixed": True}}
                task, companions = role_task_transport(role, original)
                self.assertLessEqual(len(canonical(task)), ROLE_TASK_LIMIT)
                for field, value in list(task.items()):
                    if isinstance(value, dict) and "$evidence_file" in value:
                        restored = json.loads(companions[value["$evidence_file"]])
                        self.assertEqual(digest(restored), value["sha256"])
                        task[field] = restored
                self.assertEqual(task, original)

    def test_transport_preserves_small_tasks_and_rejects_unbounded_evidence(self):
        from agent import role_task_transport, ROLE_TASK_LIMIT, ROLE_EVIDENCE_JSON_LIMIT
        original = {"candidate_changes": [{"patch": "small"}], "oracle": {"fixed": True}}
        self.assertEqual(role_task_transport("test-repair-auditor", original), (original, {}))
        with self.assertRaisesRegex(Invalid, "External role evidence"):
            role_task_transport("test-repair-auditor", {"candidate_changes": ["x" * ROLE_EVIDENCE_JSON_LIMIT]})
        with self.assertRaisesRegex(Invalid, "Role context exceeds"):
            role_task_transport("test-repair-auditor", {"oracle": "x" * ROLE_TASK_LIMIT})
        with self.assertRaisesRegex(Invalid, "Role context exceeds"):
            role_task_transport("tester", {"mode": "oracle", "oracle_contract": "x" * ROLE_TASK_LIMIT})

    def test_timeout_does_not_consume_a_format_retry(self):
        with patch("agent.subprocess.run", side_effect=subprocess.TimeoutExpired("docker", 160)) as calls:
            with self.assertRaisesRegex(Invalid, "timed out"):
                invoke("planner", "scope", {})
        self.assertEqual(calls.call_count, 1)


if __name__ == "__main__":
    unittest.main()
