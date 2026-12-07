"""Reconcile trusted GitHub events against immutable plans and CI evidence."""

import argparse
import base64
import difflib
import hmac
import io
import json
import os
import re
import subprocess
import sys
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from itertools import chain
from pathlib import Path

from agent import AgentFailure, invoke, oracle_context_hash, oracle_plan, prepare_cli, save_manifest, validate_oracles, validated_response
from ci_evidence import QUALITY
from context import Baseline, ContextError, Snapshot, build_context
from formatting import formatter_kind, normalize
from github import APIError, GitHub, quoted
from model import (
    CHECK_EXIT_CLAIM, COVERAGE_ADDITION_LIMIT, DIGEST, SHA, TEST_DIFF_LIMIT, TEST_FILE_BYTES, TEST_FILE_LIMIT, VERDICTS,
    IndependentScopeViolation, Invalid, InvalidSchema, PLAN_READY_FIELDS, allowed_path, authorize_approval, candidate_key,
    canonical, coverage_additions, coverage_progress, decide, dependencies, digest, enforce_diff, extend_scope,
    browser_fixture, browser_fixture_path, guard_product_claims, incremental_checks, independent, issue_verification,
    media_test_path, missing_issue_obligations, object_json,
    path_authority, plan, repair_progress, replay_observation, require_fields, require_text, scope_keys, snapshot, validate_verdict,
)
from repair import quality_failures

ROOT = Path(__file__).resolve().parents[2]
MAIN = "main"
BOT_ID = 41898282
WORKFLOW = ".github/workflows/harness.yml"
STATUS_CONTEXT = "echo-harness"
GOVERNANCE_SUCCESS = "Authorized governance candidate and full CI verified"
PLAN_LABELS = {"stage:planning", "stage:triage", "stage:awaiting-approval", "stage:blocked",
               "stage:ready-to-implement"}
REPAIRS = {"stage:fix", "stage:fix-tests"}
ACTIVE = ["stage:planning", "stage:awaiting-approval", "stage:ready-to-implement", "stage:implementing"]
WORK_STAGES = {"stage:implementing", "stage:test", "stage:review"}
# Two independent publications leave room for a partial improvement and follow-up.
LIMITS = {"implementation": 2, "independent": 2}  # Automatic work only; signed human recovery is separate.
AGENT_ATTEMPT_LIMIT = 2
TRANSIENT_AGENT_FAILURES = {"service", "timeout", "runtime"}
CLOUD_TERMINAL = {"completed", "cancelled", "failed", "timed_out"}
PREVIEW_STEP = "Rerun candidate with test-only patch and no publisher credentials"
PREVIEW_UPLOAD_STEP = "Upload verified replay evidence"
CONFIRM_TRIAGE = re.compile(r"/echo confirm-triage ([a-f0-9]{64})")
RECOVER_TESTS = re.compile(r"/echo recover-tests ([a-f0-9]{64}) ([a-f0-9]{40}) ([1-9]\d{0,14}):([1-9]\d{0,3})")
RECOVER_CURRENT_TESTS = re.compile(r"/echo recover-tests ([a-f0-9]{64}) ([a-f0-9]{40}) current")
RESUME_IMPLEMENTATION = re.compile(r"/echo resume-implementation ([a-f0-9]{64}) ([a-f0-9]{40})")
AUDIT_REPLAY = re.compile(r"/echo audit-replay ([a-f0-9]{64}) ([a-f0-9]{40}) ([1-9]\d{0,14}):([1-9]\d{0,3})")
AUDIT_CONTRACT_REPLAY = re.compile(AUDIT_REPLAY.pattern + r" contract ([1-9]\d{0,14}) ([1-9]\d{0,14}):([1-9]\d{0,3})")
AUDIT_HUMAN_REPLAY = re.compile(AUDIT_REPLAY.pattern + r" human ([A-Za-z0-9][A-Za-z0-9-]{0,38})")
AUDIT_STEP = "Independently audit and publish verified test repairs"
VERIFY_INCREMENT = re.compile(AUDIT_REPLAY.pattern.replace("/echo audit-replay", "/echo verify-increment"))
AUDIT_CONTRACT_VERSION = 3


class ReconciliationWait(Invalid):
    """A fresh event or authenticated observation is needed before proceeding."""


class EvidenceUnavailable(Invalid):
    """Expected evidence is missing or has expired."""


class OperationBlocked(Invalid):
    """A verified failure or exhausted budget requires an operator decision."""
REFS = re.compile(r"\b(?:RF_[A-Z]+_\d+|RNF_[A-Z]+_\d+|TC_\d+\.\d+)\b")
CLOSES = re.compile(r"\b(?:closes|fixes|resolves)\s+#([1-9]\d*)\b", re.I)


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def rel_paths():
    rows = git("ls-tree", "-r", "HEAD").splitlines()
    protected = []
    for row in rows:
        _, path = row.split("\t", 1)
        if path.startswith(("docs/ground-truth/", "docs/sources/")):
            continue
        try:
            allowed_path(path, independent(path))
        except Invalid:
            protected.append(row)
    return digest(protected)


def issue_refs(issue):
    body = issue.get("body") or ""
    match = re.search(r"(?ms)^### Baseline references\s*\n(.*?)(?=^### |\Z)", body)
    refs = sorted(set(REFS.findall(match[1] if match else "")))
    if not match or not refs:
        raise Invalid("Issue needs explicit IDs in Baseline references")
    return refs


def linked(pull):
    ids = {int(number) for number in CLOSES.findall(pull.get("body") or "")}
    return next(iter(ids)) if len(ids) == 1 else None


def eligible(pull, repo):
    return (pull.get("state") == "open" and pull.get("base", {}).get("ref") == MAIN
            and (pull.get("head", {}).get("repo") or {}).get("full_name") == repo)


def pm_users(value):
    return {name.casefold() for name in map(str.strip, value.split(","))
            if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", name)}


def review_evidence_hash(ci):
    # The validated Git tree and parents identify what was reviewed.
    # A regenerated test merge commit changes only the transport identity.
    return digest({field: value for field, value in ci.items() if field not in {"id", "run_id", "attempt", "sha"}})


def replay_baseline_hash(ci):
    return digest([ci["sha"], review_evidence_hash(ci)])


def matches_ci(pull, ci):
    return (pull.get("current_candidate") and pull.get("candidate_tree") == ci["tree"]
            and pull["head"]["sha"] == ci["head"] and pull["base"]["sha"] == ci["base"])


def formatting_only(claims):
    kinds = {"check:java": "java", "check:format": "frontend"}
    return bool(claims) and all(
        claim["category"] == "FORMAT" and claim["id"] in kinds and claim["files"]
        and all(formatter_kind(path) == kinds[claim["id"]] for path in claim["files"]) for claim in claims
    )


def audit_evidence(ci):
    return {
        "revision": {"candidate": ci["sha"], "head": ci["head"], "base": ci["base"]},
        "run_id": int(ci.get("id") or ci["run_id"]), "attempt": int(ci["attempt"]),
        "green": ci["green"], "check_exit_codes": ci["checks"], "test_executions": ci["cases"],
        "check_failures": ci.get("check_failures", {}), "diagnostics": ci.get("technical", {}),
        "report_errors": ci.get("report_errors", {}),
    }


def audit_context(approved, proposal, material, before, after, resolved, technical, missing):
    previous = {"rejected_replays": []}
    if recovery := proposal.get("recovery"):
        previous["rejected_replays"].append({
            "run_id": recovery["prior_run"], "attempt": recovery["prior_attempt"],
            "proposal_sha256": recovery["prior_proposal"], "diagnostics": recovery["diagnostics"],
        })
    if human := proposal.get("human_recovery"):
        previous["human_recovery"] = human
    if extra := proposal.get("human_unexecuted_files"):
        previous["human_unexecuted_files"] = extra
    if feedback := proposal.get("replay_feedback"):
        previous["rejected_replays"].append(feedback)
    if revision := proposal.get("verification_revision"):
        previous["audit"] = {"verdict": "CHANGES_REQUESTED", **revision}
    if retry := proposal.get("audit_retry"):
        if correction := retry.get("contract_correction"):
            previous["audit"] = {"verdict": "CHANGES_REQUESTED", "proposal_sha256": retry["proposal"], **correction}
        if retry.get("human_reviewer"):
            previous["failed_audit"] = {"proposal_sha256": retry["proposal"], **retry["failed_audit"]}
    verification = issue_verification(approved["plan"])
    if not {"green", "checks", "cases"} <= after.keys():
        raise Invalid("Replay lacks complete check or execution evidence")
    current_replay = audit_evidence(after)
    if not before["checks"].keys() <= current_replay["check_exit_codes"].keys():
        raise Invalid("Replay is missing checks recorded for the original candidate")
    replay_observation(current_replay)
    return {
        "mode": "coverage" if proposal.get("kind") == "coverage" else "audit",
        "identity": {"plan_sha256": approved["hash"], "oracle_sha256": proposal["oracle"],
                     "proposal_sha256": digest(proposal)},
        "before_ci": audit_evidence(before), "current_replay": current_replay,
        "diagnosis": {"targets": proposal["targets"], "resolved": resolved, "technical_findings_before": technical or []},
        "history": previous,
        "coverage": {"verified_incremental_checks": [item["id"] for item in verification["incremental_checks"]
                                                     if item["id"] not in missing],
                     "verified_prescribed_cases": sorted(set(verification["prescribed_cases"]) - set(missing)),
                     "missing_approved_obligations": missing,
                     "product_requirements_open": verification["product_requirements_open"]},
        "oracle": material["oracle"], "candidate_changes": material["changes"], "proposed_files": proposal["files"],
    }


def workflow_output(name, value):
    if file := os.environ.get("GITHUB_OUTPUT"):
        with open(file, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")
    else:
        print(f"{name}={value}")


def agent_attempt_count(events, key, role):
    return sum(entry["kind"] == "agent-attempt" and entry["value"]["key"] == key
               and entry["value"]["role"] == role for _, entry in events)


def tester_attempt_key(number, head, mode, oracle):
    # A new CI run can verify the same input again. Only the revision or approved oracle changes the task.
    return digest([number, head, mode, oracle["sha256"]])


def require_complete_green_ci(ci):
    checks, cases = ci.get("checks"), ci.get("cases")
    if (not isinstance(checks, dict) or not (QUALITY | {"jest"}) <= checks.keys()
            or any(type(code) is not int or code != 0 for code in checks.values())
            or not isinstance(cases, dict) or not cases
            or any(not isinstance(item, dict) or item.get("status") != "pass" for item in cases.values())
            or any(ci.get(key) for key in ("check_failures", "report_errors", "error"))):
        raise Invalid("CI success requires complete passing quality and test evidence")


def human_technical_recovery_paths(ci, targets, plan, tree, changes, submitted):
    """Allow a maintainer to repair signed new Java tests hidden by testCompile.

    This is not a new automatic attribution: additional files are explicitly
    selected by the human, belong to the approved independent scope, and must
    have been published on this PR. No observed test can enter as an extra.
    """
    required = {path for claim in targets for path in claim["files"]}
    requested = set(submitted)
    extra = requested - required
    if not extra:
        return required
    suites = {"backend-unit", "backend-integration"}
    java = next((claim for claim in targets if claim["id"] == "check:java"), None)
    added = {change["filename"] for change in changes if change.get("status") == "added"}
    if (not required <= requested or ci.get("error") or not java
            or java["category"] != "COMPILATION" or java["kind"] != "TEST_DEFECT"
            or not java["files"] or not all(path.startswith("backend/src/test/java/") and independent(path)
                                           and path.endswith(".java") for path in java["files"])
            or ci.get("check_failures", {}).get("java") != "COMPILATION"
            or not ci.get("checks", {}).get("java")
            or ci.get("report_errors") != dict.fromkeys(suites, "NOT_EXECUTED")
            or any(key.startswith(("backend-unit::", "backend-integration::"))
                   or case.get("status") != "pass" or case.get("file") in extra
                   for key, case in ci["cases"].items())
            or not extra <= set(plan["independent_scope"]) & added
            or any(not independent(path) or not path.startswith("backend/src/test/java/")
                   or not path.endswith(".java") or tree.get(path, {}).get("mode") != "100644"
                   for path in extra)
            or any(claim["kind"] != "TEST_DEFECT" for claim in targets)):
        raise Invalid("Additional human repair files require signed, unexecuted Java tests blocked by test compilation")
    return requested


def combined_test_failures(ci, quality, owned):
    """Admit only well-attributed test-only technical + assertion failures to triage."""
    failures = [case for case in ci["cases"].values() if case["status"] != "pass"]
    java = next((item for item in quality if item["id"] == "check:java"
                 and item["category"] == "COMPILATION"), None)
    java_test_compilation = bool(java and java["kind"] == "TEST_DEFECT" and java.get("files")
                                 and all(path.startswith("backend/src/test/java/") and path.endswith(".java")
                                         and independent(path) for path in java["files"])
                                 and ci.get("check_failures", {}).get("java") == "COMPILATION"
                                 and ci.get("checks", {}).get("java", 0) != 0)
    reports = ci.get("report_errors", {})
    # testCompile can prevent both Maven reports from being produced. Never accept
    # missing/invalid evidence or an absent report unrelated to that compilation.
    if reports and not (java_test_compilation
                        and set(reports) <= {"backend-unit", "backend-integration"}
                        and all(status == "NOT_EXECUTED" for status in reports.values())
                        and not any(name.startswith(tuple(suite + "::" for suite in reports))
                                    for name in ci["cases"])):
        return False
    return bool(quality and failures and not ci.get("error")
                and all(item["kind"] == "TEST_DEFECT"
                        and (item["category"] in {"LINT", "TYPE_CHECK", "FORMAT"}
                             or item is java and java_test_compilation)
                        and item.get("files") and set(item["files"]) <= owned for item in quality)
                and all(case["status"] in {"failure", "error"} and case.get("file") in owned for case in failures))


def preserves_repair_executions(before, after):
    for name, old in before["cases"].items():
        expected = old if old["status"] == "pass" else {**old, "status": "pass", **({"details": ""} if "details" in old else {})}
        if after["cases"].get(name) != expected:
            return False
    return True


def combined_repair_progress(before, after, targets):
    require_complete_green_ci(after)
    if after.get("green") is not True or not before["cases"].keys() <= after["cases"].keys():
        raise Invalid("Combined repair requires complete passing replay and every prior execution")
    if not preserves_repair_executions(before, after):
        raise Invalid("Combined repair changed prior execution identity or verification evidence")
    if before.get("check_failures", {}).get("java") == "COMPILATION":
        loaded = {case.get("file") for case in after["cases"].values() if case["status"] == "pass"}
        required = set(before.get("technical", {}).get("java", {}).get("files", []))
        if not required <= loaded:
            raise Invalid("Combined repair must execute the formerly uncompilable independent tests")
        for suite in before.get("report_errors", {}):
            if not any(name.startswith(suite + "::") for name in after["cases"]):
                raise Invalid("Combined repair must execute the previously unavailable suite")
    return sorted(targets)


def replay_test_defects(before, after, changed):
    if (after.get("green") is not False or any(after.get(field) for field in ("report_errors", "error"))
            or before["checks"].keys() != after["checks"].keys() or not (QUALITY | {"jest"}) <= after["checks"].keys()
            or not after["cases"] or any(case.get("status") != "pass" for case in after["cases"].values())):
        return []
    remaining = quality_failures(after, set(changed))
    if (any(item["kind"] != "TEST_DEFECT" or item["category"] not in {"LINT", "TYPE_CHECK", "FORMAT"}
             or not item["files"] for item in remaining)
            or all(item["category"] == "FORMAT" for item in remaining)):
        # Pure formatting already ran in the trusted formatter.
        return []
    return remaining


def repair_retry_findings(before, after, targets, changed):
    """Continue only when a complete replay demonstrates strict progress and solely owned residual failures."""
    remaining = replay_test_defects(before, after, changed)
    if not remaining or not preserves_repair_executions(before, after):
        return []
    prior = {item["id"]: item for item in targets}
    if any(item["id"] not in prior or item["category"] != prior[item["id"]].get("category")
           or not set(item["files"]) <= set(prior[item["id"]]["files"]) for item in remaining):
        return []
    old_failures = {(item["id"], path) for item in targets for path in item["files"]}
    new_failures = {(item["id"], path) for item in remaining for path in item["files"]}
    return remaining if new_failures < old_failures else []


class AdmissionWait(Invalid):
    """A valid assignment or scope extension is waiting for a dependency."""


def planning_boundary(events):
    return max((comment_id for comment_id, event in events if event["kind"] == "plan"
                and event["value"].get("origin") in {"planning", "planning-amendment"}), default=0)


def current_approvals(events, snapshot):
    boundary = planning_boundary(events)
    return [event["value"] for _, event in events if event["kind"] == "approval"
            and event["value"]["plan"]["snapshot"] == snapshot
            and (not boundary or event["value"]["plan_comment"] >= boundary
                 and event["value"]["comment"] > boundary)]


class Controller:
    def __init__(self, api, event, event_name, status_api=None):
        self.api = api
        self.status_api = status_api or api
        self.status_issuer = os.environ.get("ECHO_STATUS_ISSUER")
        self.status_app_id = os.environ.get("ECHO_STATUS_APP_ID")
        self.event = event
        self.event_name = event_name
        self.control_revision = None
        self.pm = pm_users(os.environ.get("ECHO_PM_USERS", ""))
        self.run_id = int(os.environ.get("GITHUB_RUN_ID", "0"))
        self.run_cache = {}
        self.signing_key = os.environ.get("ECHO_LEDGER_KEY", "").encode("utf-8")

    def signature(self, payload):
        if len(self.signing_key) < 32:
            raise Invalid("Configure an environment ledger key of at least 32 bytes")
        return hmac.digest(self.signing_key, payload.encode("ascii"), "sha256").hex()

    def comments(self, number):
        return list(self.api.pages(f"issues/{number}/comments", limit=400))

    def can_operate(self, login):
        if not isinstance(login, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", login):
            return False
        try:
            permission = self.api.get(f"collaborators/{quoted(login)}/permission")["permission"]
        except APIError as error:
            if error.status == 404:
                return False
            raise
        return permission in {"write", "admin"}

    def trusted_run(self, number):
        if type(number) is not int or number < 1:
            return False
        if number not in self.run_cache:
            run = self.api.get(f"actions/runs/{number}")
            self.run_cache[number] = (
                run.get("path", "").split("@")[0] == WORKFLOW
                and run.get("head_branch") == MAIN
                and (run.get("head_repository") or {}).get("full_name") == self.api.repository
            )
        return self.run_cache[number]

    def records(self, number, comments):
        result = []
        for comment in comments:
            user = comment.get("user") or {}
            if user.get("login") != "github-actions[bot]" or user.get("id") != BOT_ID:
                continue
            match = re.search(r"(?m)^<!-- echo-ledger-v1 ([A-Za-z0-9+/=]+) ([a-f0-9]{64}) -->$",
                              comment.get("body") or "")
            if not match or len(match[1]) > 50_000:
                continue
            if not hmac.compare_digest(self.signature(match[1]), match[2]):
                continue
            try:
                receipt = object_json(base64.b64decode(match[1], validate=True).decode("utf-8"))
            except (Invalid, ValueError):
                continue
            if (receipt.get("schema") != 1 or receipt.get("issue") != number
                    or receipt.get("repo") != self.api.repository
                    or not self.trusted_run(receipt.get("run"))):
                continue
            result.append((comment["id"], receipt))
        return sorted(result, key=lambda entry: entry[0])

    def record(self, number, kind, value, human):
        receipt = {"schema": 1, "repo": self.api.repository, "issue": number,
                   "run": self.run_id, "kind": kind, "value": value}
        payload = base64.b64encode(canonical(receipt).encode("ascii")).decode("ascii")
        if len(payload) > 50_000 or len(human.encode("utf-8")) + len(payload) > 62_000:
            raise Invalid("Ledger entry exceeds GitHub's safe payload size")
        return self.api.post(f"issues/{number}/comments", {
            "body": f"{human}\n\n<!-- echo-ledger-v1 {payload} {self.signature(payload)} -->",
        })

    def discover(self):
        if self.event_name == "pull_request_target":
            source = self.closed_pull_event()
            return [linked(source)] if source else []
        if self.event_name == "workflow_dispatch":
            sender = self.event.get("sender") or {}
            if sender.get("type") != "User" or not self.can_operate(sender.get("login")):
                raise Invalid("Manual reconciliation requires repository write access")
            value = (self.event.get("inputs") or {}).get("issue")
            if not re.fullmatch(r"[1-9]\d*", str(value)):
                raise Invalid("Specify an Issue number")
            return [int(value)]
        if self.event_name in {"issues", "issue_comment"}:
            issue = self.event["issue"]
            if self.event_name == "issue_comment":
                comment = self.event["comment"]
                user = comment.get("user") or {}
                command = comment["body"]
                if self.event.get("action") in {"edited", "deleted"}:
                    old = ((self.event.get("changes") or {}).get("body") or {}).get("from", command)
                    if not issue.get("pull_request"):
                        return [issue["number"]] if old.startswith("/echo human-review ") else []
                    if not old.startswith("/echo governance "):
                        return []
                    pull = self.api.get(f'pulls/{issue["number"]}')
                    return [-pull["number"]] if eligible(pull, self.api.repository) and linked(pull) is None else []
                if user.get("type") != "User" or not command.startswith("/echo "):
                    return []
                if command.startswith("/echo governance "):
                    if user["login"].casefold() not in self.pm:
                        return []
                elif not self.can_operate(user.get("login")):
                    return []
            if issue.get("pull_request"):
                pull = self.api.get(f'pulls/{issue["number"]}')
                return [linked(pull) or -pull["number"]] if eligible(pull, self.api.repository) else []
            return [issue["number"]]
        if self.event_name == "workflow_run":
            run = self.event["workflow_run"]
            if (run.get("path", "").split("@")[0] != ".github/workflows/ci.yml"
                    or run.get("event") != "pull_request"
                    or (run.get("head_repository") or {}).get("full_name") != self.api.repository):
                return []
            results = set()
            for entry in self.api.pages("pulls?state=open&base=main"):
                if (eligible(entry, self.api.repository)
                        and (run["head_sha"] in (entry["head"]["sha"], entry.get("merge_commit_sha"))
                             or any(pr.get("number") == entry["number"]
                                    and pr.get("head", {}).get("sha") == entry["head"]["sha"]
                                    for pr in run.get("pull_requests", [])))):
                    results.add(linked(entry) or -entry["number"])
            return sorted(results)
        found = set()
        if self.event_name != "push":
            for label in ACTIVE:
                found.update(issue["number"] for issue in self.api.pages(f"issues?state=open&labels={quoted(label)}")
                             if not issue.get("pull_request"))
        for pull in self.api.pages("pulls?state=open&base=main"):
            if eligible(pull, self.api.repository):
                found.add(linked(pull) or -pull["number"])
        if len(found) > 256:
            raise Invalid("Reconciliation window exceeds a single workflow matrix")
        return sorted(found)

    def closed_pull_event(self):
        if self.event.get("action") != "closed":
            return None
        number = self.event.get("number")
        if type(number) is not int or number < 1:
            return None
        pull = self.api.get(f"pulls/{number}")
        if (pull.get("state") == "closed" and pull.get("base", {}).get("ref") == MAIN
                and (pull.get("head", {}).get("repo") or {}).get("full_name") == self.api.repository
                and linked(pull)):
            return pull
        return None

    def retrieve(self, role, refs):
        return build_context(Baseline(Snapshot(ROOT, "HEAD")), role, refs)

    def plan_context(self, issue):
        baseline = git("rev-parse", "HEAD:docs/ground-truth")
        return {**snapshot(issue, baseline, rel_paths()),
                "sources": git("rev-parse", "HEAD:docs/sources")}

    def approval(self, issue, events, comments, current):
        boundary = planning_boundary(events)
        plans = {entry["value"]["hash"]: entry["value"]["plan"] for comment_id, entry in events
                 if entry["kind"] == "plan" and comment_id >= boundary}
        plan_comments = {comment_id: entry["value"]["hash"] for comment_id, entry in events
                         if entry["kind"] == "plan" and comment_id >= boundary}
        approvals = [entry["value"] for _, entry in events if entry["kind"] == "approval"]
        processed = {entry["comment"] for entry in approvals}
        authorized = current_approvals(events, current)
        active = authorized[-1] if authorized and self.can_operate(authorized[-1]["actor"]) else None
        implementing = any(item["name"] in WORK_STAGES for item in issue["labels"])
        # Only a new, unedited maintainer comment is an authorization. Its
        # author, ID, digest and scope are recorded independently by the bot.
        for comment in sorted(comments, key=lambda entry: entry["id"]):
            user = comment.get("user") or {}
            command = comment.get("body", "")
            if not command.startswith("/echo approve ") or comment["id"] in processed or comment["id"] <= boundary:
                continue
            if active and comment["id"] <= active["comment"]:
                continue
            if user.get("type") != "User" or comment.get("created_at") != comment.get("updated_at"):
                continue
            try:
                key, frozen = authorize_approval(command, self.can_operate(user["login"]), plans, current)
            except Invalid:
                continue
            if active and implementing and key != active["hash"] and frozen.get("verification_amendment") != active["hash"]:
                continue  # Other active scope changes use the serialized admission lane.
            if frozen.get("resume_head"):
                pulls = self.linked_pulls(issue["number"])
                if (len(pulls) != 1 or pulls[0]["number"] != frozen["resume_pr"] or not pulls[0]["draft"]
                        or pulls[0]["head"]["sha"] != frozen["resume_head"]):
                    continue
            plan_comment = max(comment_id for comment_id, plan_key in plan_comments.items() if plan_key == key)
            active = {"hash": key, "plan": frozen, "comment": comment["id"], "actor": user["login"],
                      "plan_comment": plan_comment}
            self.record(issue["number"], "approval", active, f"Approved exact plan `{key}`.")
        return active, plans

    def propose(self, issue, current):
        refs = issue_refs(issue)
        manifest, text = self.retrieve("planner", refs)
        test_manifest, _ = self.retrieve("tester", refs)
        cases = sorted(test_manifest["verification"]["selected_cases"])
        additional = sorted(requirement for requirement, item in test_manifest["verification"]["requirements"].items()
                            if requirement.startswith("RNF_") or item["additional_verification_needed"])
        declared_dependencies = dependencies(issue.get("body") or "")
        tcs = ROOT / "docs/ground-truth/verification/tcs/test-cases"
        allowed_cases = sorted(path.stem for path in tcs.glob("TC_*.md"))
        material = {
            "issue": {"title": issue["title"], "body": issue.get("body", ""), "number": issue["number"]},
            "references": refs, "required_cases": cases, "allowed_cases": allowed_cases, "additional_verification": additional,
            "dependencies": declared_dependencies, "manifest": manifest["manifest_sha256"], "path_authority": path_authority(),
        }
        def validate(supplied):
            frozen = plan(supplied, current, declared_dependencies, cases, refs, response=True)
            if not set(frozen.get("cases", [])) <= set(allowed_cases):
                raise Invalid("cases contains an ID outside task.json.allowed_cases")
            frozen["additional_verification"] = additional
            if frozen["status"] == "READY_FOR_APPROVAL":
                frozen["incremental_checks"] = incremental_checks(frozen, frozen["incremental_checks"])
            return frozen

        for attempt in range(2):
            try:
                frozen = validated_response("planner", "planning", material,
                    lambda task: invoke("planner", text.decode("utf-8"), task, manifest=manifest), validate)
                break
            except AgentFailure as error:
                if not error.category.startswith("response-") or not error.retryable:
                    raise
                if attempt:
                    error.retryable = False
                    raise
                material = {**material, "correction": error.reason}
        frozen["context"] = manifest["manifest_sha256"]
        if frozen["status"] == "READY_FOR_APPROVAL":
            ids = sorted(set(frozen["references"] + frozen["cases"]))
            implementation, _ = self.retrieve("implementer", ids)
            frozen["implementation_context"] = {
                "revision": implementation["baseline"]["git_commit"],
                "ids": ids,
                "manifest_sha256": implementation["manifest_sha256"],
            }
        return frozen

    def planning(self, issue, current, events):
        number = issue["number"]
        labeled = [item for item in self.api.pages(f"issues/{number}/events", limit=400)
                   if item["event"] == "labeled" and (item.get("label") or {}).get("name") == "stage:planning"]
        if not labeled:
            raise Invalid("No authorized planning label event")
        enrollment = max(labeled, key=lambda item: item["id"])
        actor = enrollment.get("actor") or {}
        if actor.get("type") != "User" or not self.can_operate(actor.get("login")):
            raise Invalid("Planning requires repository write access")
        existing = next((event["value"] for _, event in reversed(events)
                         if event["kind"] == "plan" and event["value"]["request"] == enrollment["id"]
                         and event["value"]["plan"]["snapshot"] == current), None)
        if existing is None:
            try:
                frozen = self.propose(issue, current)
            except (Invalid, ContextError) as error:
                frozen = {"schema": 1, "status": "BLOCKED", "snapshot": current,
                          "summary": f"Planning stopped: {str(error)[:240]}. Resolve it and reapply stage:planning."}
            key = digest(frozen)
            action = (f"To authorize the plan below, post `/echo approve {key}`.\n\n"
                      if frozen["status"] == "READY_FOR_APPROVAL" else "")
            human = (f"### Planning status\n**{frozen['status']}**\n\nPlan digest `{key}`\n\n{action}"
                     f"````json\n{json.dumps(frozen, indent=2, ensure_ascii=True)}\n````")
            live = self.api.get(f"issues/{number}")
            if live["state"] != "open":
                self.finish_if_terminal(live)
                return
            if self.plan_context(live) != current:
                raise Invalid("Issue changed while planning")
            existing = {"hash": key, "plan": frozen, "request": enrollment["id"], "origin": "planning"}
            self.record(number, "plan", existing, human)
        status = existing["plan"]["status"]
        target = "stage:awaiting-approval" if status == "READY_FOR_APPROVAL" else "stage:blocked"
        self.api.labels(number, PLAN_LABELS, [target])

    def amend_unapproved_plan(self, issue, events, comments, current):
        """PM scope/implementation correction, never an implementation grant."""
        labels = {item["name"] for item in issue["labels"]}
        if (issue["state"] != "open" or (labels & (PLAN_LABELS | WORK_STAGES | REPAIRS))
                not in ({"stage:awaiting-approval"}, {"stage:blocked"})
                or any(entry["kind"] in {"approval", "assignment-intent"} for _, entry in events)
                or any((person.get("login") or "").casefold().startswith("copilot")
                       for person in issue["assignees"])):
            return False
        latest = next(((cid, entry["value"]) for cid, entry in reversed(events)
                       if entry["kind"] == "plan"), None)
        if latest is None:
            return False
        boundary, previous = latest
        old = previous["plan"]
        if (old["status"] != "READY_FOR_APPROVAL" or digest(old) != previous["hash"]
                or not (set(PLAN_READY_FIELDS) | {"snapshot", "dependencies", "additional_verification"}) <= old.keys()
                or {**old["snapshot"], "policy": current["policy"]} != current):
            return False
        for comment in reversed(comments):
            user = comment.get("user") or {}
            header, _, payload = (comment.get("body") or "").strip().partition("\n")
            match = re.fullmatch(r"/echo amend-plan ([a-f0-9]{64})", header.strip())
            if (not match or match[1] != previous["hash"] or comment["id"] <= boundary
                    or user.get("type") != "User" or (user.get("login") or "").casefold() not in self.pm
                    or not self.can_operate(user.get("login"))
                    or comment.get("created_at") != comment.get("updated_at")):
                continue
            if self.linked_pulls(issue["number"]):
                return False
            try:
                fenced = re.fullmatch(r"\s*```json\s*\n(.*?)\n```\s*", payload, re.S)
                if fenced is None or len(payload.encode("utf-8")) > 24_000:
                    raise Invalid("Plan amendment requires a bounded fenced JSON object")
                delta = object_json(fenced[1])
                require_fields(delta, ("summary", "scope", "implementation", "reason"), "Plan amendment")
                reason = require_text(delta["reason"], "reason", 2000)
                supplied = {key: old[key] for key in PLAN_READY_FIELDS}
                supplied.update({key: delta[key] for key in ("summary", "scope", "implementation")})
                supplied["incremental_checks"] = [{key: value for key, value in item.items() if key != "id"}
                                                  for item in old["incremental_checks"]]
                refs = issue_refs(issue)
                tests, _ = self.retrieve("tester", refs)
                verification = tests["verification"]
                additional = sorted(req for req, item in verification["requirements"].items()
                                    if req.startswith("RNF_") or item["additional_verification_needed"])
                declared = dependencies(issue.get("body") or "")
                if old["dependencies"] != declared or old["additional_verification"] != additional:
                    raise Invalid("The existing plan obligations changed; replan instead")
                frozen = plan(supplied, current, declared, sorted(verification["selected_cases"]), refs, response=True)
                allowed = {path.stem for path in (ROOT / "docs/ground-truth/verification/tcs/test-cases").glob("TC_*.md")}
                if not set(frozen["cases"]) <= allowed:
                    raise Invalid("Amendment refers to a case outside the current baseline")
                frozen["additional_verification"] = additional
                frozen["incremental_checks"] = incremental_checks(frozen, supplied["incremental_checks"])
                if frozen["incremental_checks"] != old["incremental_checks"]:
                    raise Invalid("Amendment cannot change independent verification obligations")
                manifest, _ = self.retrieve("planner", refs)
                ids = sorted(set(refs + frozen["cases"]))
                implementation, _ = self.retrieve("implementer", ids)
                frozen["context"] = manifest["manifest_sha256"]
                frozen["implementation_context"] = {"revision": implementation["baseline"]["git_commit"],
                    "ids": ids, "manifest_sha256": implementation["manifest_sha256"]}
                frozen["amended_from"] = previous["hash"]
                frozen["amendment_reason"] = reason
            except (Invalid, ContextError) as error:
                print(f"Rejected unapproved plan amendment: {str(error)[:240]}", file=sys.stderr)
                continue
            live = self.api.get(f"issues/{issue['number']}")
            if (live["state"] != "open" or self.plan_context(live) != current
                    or {item["name"] for item in live["labels"]} != labels
                    or live["assignees"] != issue["assignees"]
                    or self.linked_pulls(issue["number"])):
                raise Invalid("Issue changed while amending its unapproved plan")
            key = digest(frozen)
            self.record(issue["number"], "plan", {"hash": key, "plan": frozen, "request": comment["id"],
                                                  "origin": "planning-amendment", "actor": user["login"]},
                        f"### PM-amended planning status\n**READY_FOR_APPROVAL**\n\nPlan digest `{key}`\n\n"
                        f"Supersedes `{previous['hash']}`; no implementation is authorized. "
                        f"To authorize it, post `/echo approve {key}`.\n\n````json\n"
                        f"{json.dumps(frozen, indent=2, ensure_ascii=True)}\n````")
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:awaiting-approval"])
            return True
        return False

    def dependency_commit(self, number):
        # Never reuse an earlier closure after an Issue has been reopened.
        transitions = [event for event in self.api.pages(f"issues/{number}/events")
                       if event.get("event") in {"closed", "reopened"}]
        missing = f"Dependency #{number} lacks integrated Git evidence"
        if not transitions:
            raise AdmissionWait(missing)
        latest = max(transitions, key=lambda entry: entry["id"])
        if latest["event"] != "closed":
            raise AdmissionWait(missing)
        commit = latest.get("commit_id")
        if commit is None:
            # GitHub's REST ClosedEvent may omit commit_id for a merged PR.
            # GraphQL identifies the actual closer of the same closing event.
            closure = self.api.issue_closure(number)
            event = closure.get("event") or {}
            stamp = latest.get("created_at")
            if (closure.get("state") != "CLOSED" or closure.get("stateReason") != "COMPLETED"
                    or not stamp or event.get("createdAt") != stamp):
                raise AdmissionWait(missing)
            closer = event.get("closer") or {}
            if closer.get("__typename") == "PullRequest":
                if (closer.get("merged") is not True or closer.get("baseRefName") != MAIN
                        or ((closer.get("repository") or {}).get("nameWithOwner") or "").casefold()
                        != self.api.repository.casefold()):
                    raise AdmissionWait(missing)
                commit = (closer.get("mergeCommit") or {}).get("oid")
            elif closer.get("__typename") == "Commit":
                commit = closer.get("oid")
        if not isinstance(commit, str) or not SHA.fullmatch(commit):
            raise AdmissionWait(missing)
        return commit

    def check_dependencies(self, issue, approval):
        number = issue["number"]
        for dep in approval["plan"]["dependencies"]:
            if dep["issue"] == number:
                raise Invalid("An Issue cannot depend on itself")
            other = self.api.get(f'issues/{dep["issue"]}')
            if dep["kind"] == "scope":
                if other["state"] == "open" and any(item["name"] in WORK_STAGES
                                                   for item in other["labels"]):
                    raise AdmissionWait(f'Scope conflict with implementing Issue #{dep["issue"]}')
                continue
            if other.get("pull_request") or other.get("state") != "closed" or other.get("state_reason") != "completed":
                raise AdmissionWait(f'{dep["kind"]} dependency #{dep["issue"]} is not completed')
            commit = self.dependency_commit(dep["issue"])
            compared = self.api.get(f"compare/{commit}...{MAIN}")
            if (compared.get("status") not in {"ahead", "identical"}
                    or compared.get("behind_by") != 0
                    or (compared.get("merge_base_commit") or {}).get("sha") != commit):
                raise AdmissionWait(f'Dependency #{dep["issue"]} is not integrated into main')
        scope = scope_keys(approval["plan"])
        active = {}
        for label in sorted(WORK_STAGES | {"stage:ready-to-implement", "stage:blocked"}):
            for item in self.api.pages(f"issues?state=open&labels={quoted(label)}"):
                active[item["number"]] = item
        open_claims = {linked(pull) for pull in self.api.pages("pulls?state=open&base=main")
                       if eligible(pull, self.api.repository)} - {None, number}
        # A policy refresh can move the Issue to awaiting approval while the
        # same Draft still occupies its approved scope.
        for owner in sorted(open_claims - active.keys()):
            try:
                active[owner] = self.api.get(f"issues/{owner}")
            except APIError as error:
                if error.status != 404:
                    raise
        for other in active.values():
            if other["number"] == number or other.get("pull_request") or other["state"] != "open":
                continue
            events = self.records(other["number"], self.comments(other["number"]))
            if (other["number"] not in open_claims
                    and not any(item["name"] in WORK_STAGES for item in other["labels"])
                    and not any(entry["kind"] == "assignment-intent" for _, entry in events)):
                continue
            candidate = [entry["value"] for _, entry in events if entry["kind"] == "approval"]
            if candidate:
                if scope & scope_keys(candidate[-1]["plan"]):
                    raise AdmissionWait(f"Approved paths overlap implementing Issue #{other['number']}")

    def apply_scope_extension(self, issue, active, events, comments):
        for comment in sorted(comments, key=lambda entry: entry["id"]):
            user = comment.get("user") or {}
            command = comment.get("body") or ""
            if (comment["id"] <= active["comment"] or not command.startswith("/echo extend ")
                    or user.get("type") != "User" or not self.can_operate(user.get("login"))
                    or comment.get("created_at") != comment.get("updated_at")):
                continue
            try:
                amended = extend_scope(command, active)
            except Invalid:
                continue
            if any(not pull["draft"] for pull in self.linked_pulls(issue["number"])):
                raise Invalid("Return the PR to Draft before extending its scope")
            key = digest(amended)
            grant = {**active, "plan": amended, "hash": key, "actor": user["login"], "comment": comment["id"],
                     "extends": active["hash"], "added_paths": sorted(set(amended["scope"]) - set(active["plan"]["scope"]))}
            self.check_dependencies(issue, grant)
            self.check_approval_current(active)
            existing = next((comment_id for comment_id, entry in events if entry["kind"] == "plan"
                             and entry["value"]["hash"] == key and entry["value"]["request"] == comment["id"]), None)
            if existing is None:
                post = self.record(issue["number"], "plan", {"hash": key, "plan": amended, "request": comment["id"]},
                                   f"Extended plan `{key}`\n\n````json\n{json.dumps(amended, indent=2)}\n````")
                existing = post["id"]
            grant["plan_comment"] = existing
            self.record(issue["number"], "approval", grant, f"Approved exact scope extension `{key}`.")
            active = grant
        return active

    def assign(self, issue, approval):
        number = issue["number"]
        self.check_approval_current(approval)
        self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:ready-to-implement"])
        try:
            self.check_dependencies(issue, approval)
        except AdmissionWait as wait:
            print(f"Admission of #{number} waiting: {wait}", file=sys.stderr)
            return
        self.check_approval_current(approval)
        if not any(person["login"].startswith("copilot-swe-agent") for person in issue["assignees"]):
            key = approval["hash"]
            instructions = self.plan_instructions(number, approval)
            events = self.records(number, self.comments(number))
            if not any(entry["kind"] == "assignment-intent" and entry["value"]["plan"] == key
                       for _, entry in events):
                self.record(number, "assignment-intent", {"plan": key}, f"Reserved approved scope for `{key}`.")
            self.api.post(f"issues/{number}/assignees", {
                "assignees": ["copilot-swe-agent[bot]"],
                "agent_assignment": {
                    "target_repo": self.api.repository, "base_branch": MAIN, "custom_agent": "implementer",
                    "custom_instructions": (
                        f"{instructions}\nEdit only scope. independent_scope is Tester-only. Preserve protected paths. "
                        f"Create one Draft PR using Closes #{number}. Never merge."
                    ),
                },
            }, publish=True)
        self.api.labels(number, PLAN_LABELS, ["stage:implementing"])

    def plan_url(self, issue_number, approval):
        comment = approval["plan_comment"]
        if type(comment) is not int or comment < 1:
            raise Invalid("The exact approved plan comment is unavailable")
        return f"https://github.com/{self.api.repository}/issues/{issue_number}#issuecomment-{comment}"

    def plan_instructions(self, issue_number, approval):
        frozen = approval["plan"]
        locator = frozen.get("implementation_context")
        if not isinstance(locator, dict):
            raise Invalid("The approved plan has no retrievable Implementer context; replan")
        revision, ids, manifest = (locator.get(field) for field in ("revision", "ids", "manifest_sha256"))
        if (not isinstance(revision, str) or not SHA.fullmatch(revision)
                or not isinstance(manifest, str) or not DIGEST.fullmatch(manifest)
                or ids != sorted(set(frozen["references"] + frozen["cases"]))
                or not ids or any(not REFS.fullmatch(item) for item in ids)):
            raise Invalid("Invalid Implementer context locator")
        url = self.plan_url(issue_number, approval)
        return (
            f"Read the plan for Issue #{issue_number} with digest `{approval['hash']}` at {url}. "
            "From the repository root, run this Bash block to recover and verify its Implementer context. "
            "Read `context.md` and `manifest.json` from the directory printed below. Stop if any command fails.\n\n"
            "```bash\nset -e\n"
            f"git cat-file -e '{revision}^{{commit}}' || git fetch --no-tags --depth=1 origin {revision}\n"
            "context_dir=$(mktemp -d)\n"
            f'git show {revision}:tools/harness/context.py > "$context_dir/context.py"\n'
            f'python3 "$context_dir/context.py" --revision {revision} --role implementer '
            f'--ids {" ".join(ids)} --output "$context_dir"\n'
            f'python3 "$context_dir/context.py" --verify "$context_dir" --expected-manifest-sha256 {manifest}\n'
            'printf "%s\\n" "$context_dir"\n```\n'
        )

    def refresh_plan(self, issue, events, comments, current, active=None):
        old = {entry["value"]["hash"]: entry["value"]["plan"] for _, entry in events if entry["kind"] == "approval"}
        handled = {entry["value"]["request"] for _, entry in events if entry["kind"] == "plan"}
        for comment in reversed(comments):
            user = comment.get("user") or {}
            header, _, payload = (comment.get("body") or "").strip().partition("\n")
            match = re.fullmatch(r"/echo refresh-plan ([a-f0-9]{64}) ([a-f0-9]{40})", header.strip())
            if (not match or comment["id"] in handled or user.get("type") != "User"
                    or not self.can_operate(user.get("login"))
                    or comment.get("created_at") != comment.get("updated_at")):
                continue
            previous = old.get(match[1])
            if (not previous or digest(previous) != match[1]
                    or {**previous["snapshot"], "policy": current["policy"]} != current
                    or previous["snapshot"] == current and not payload.strip()):
                continue
            if active and (not payload.strip() or match[1] != active["hash"]):
                continue
            if payload.strip() and match[1] != next(reversed(old)):
                raise Invalid("A verification amendment must identify the latest approved plan")
            pulls = self.linked_pulls(issue["number"])
            if len(pulls) != 1:
                raise Invalid("Plan refresh requires one linked Draft PR")
            live = self.api.get(f'pulls/{pulls[0]["number"]}')
            if not eligible(live, self.api.repository) or linked(live) != issue["number"] or not live["draft"] or live["head"]["sha"] != match[2]:
                raise Invalid("Plan refresh requires the exact linked Draft PR head")
            refs = issue_refs(issue)
            tests, _ = self.retrieve("tester", refs)
            verification = tests["verification"]
            frozen = plan(previous, current, dependencies(issue.get("body") or ""),
                          sorted(verification["selected_cases"]), refs)
            frozen["additional_verification"] = sorted(req for req, item in verification["requirements"].items()
                                                       if req.startswith("RNF_") or item["additional_verification_needed"])
            prior_checks = previous.get("incremental_checks", [])
            checks = [{key: value for key, value in item.items() if key != "id"} for item in prior_checks]
            if payload.strip():
                fenced = re.fullmatch(r"\s*```json\s*\n(.*?)\n```\s*", payload, re.S)
                if fenced is None or len(payload.encode("utf-8")) > 24_000:
                    raise Invalid("A verification amendment requires a bounded fenced JSON object")
                delta = object_json(fenced[1])
                if isinstance(delta, dict) and "inherited_test_paths" in delta:
                    require_fields(delta, ("inherited_test_paths",), "Inherited independent scope amendment")
                    if user["login"].casefold() not in self.pm:
                        raise Invalid("Inherited independent scope amendment requires a configured PM")
                    paths = delta["inherited_test_paths"]
                    if (not isinstance(paths, list) or not 1 <= len(paths) <= 8
                            or any(not isinstance(path, str) for path in paths)
                            or len(set(paths)) != len(paths)
                            or set(paths) & set(frozen["independent_scope"])
                            or len(frozen["independent_scope"]) + len(paths) > 80):
                        raise Invalid("Inherited independent scope amendment requires new exact test paths")
                    _, head_tree = self.api.tree(live["head"]["sha"])
                    _, base_tree = self.api.tree(live["base"]["sha"])
                    for path in paths:
                        allowed_path(path, True)
                        if not path.endswith((".java", ".ts", ".tsx", ".js", ".jsx")) or browser_fixture_path(path):
                            raise Invalid("Inherited independent scope requires executable tests")
                        head_entry, base_entry = head_tree.get(path, {}), base_tree.get(path, {})
                        if (head_entry.get("mode") != "100644" or base_entry.get("mode") != "100644"
                                or head_entry.get("sha") != base_entry.get("sha")):
                            raise Invalid("Inherited independent tests must be unchanged regular files in base and head")
                    frozen["independent_scope"] = [*frozen["independent_scope"], *sorted(paths)]
                    self.check_dependencies(issue, {"plan": frozen})
                else:
                    require_fields(delta, ("incremental_checks",), "Verification amendment")
                    checks = delta["incremental_checks"]
                    if not isinstance(checks, list):
                        raise Invalid("incremental_checks must be an array")
                    extra = {entry["test"] for entry in checks if isinstance(entry, dict)
                             and isinstance(entry.get("test"), str) and browser_fixture_path(entry["test"])}
                    frozen["independent_scope"] = [*frozen["independent_scope"], *sorted(extra - set(frozen["independent_scope"]))]
                frozen["verification_amendment"] = match[1]
            frozen["incremental_checks"] = incremental_checks(frozen, checks)
            if (payload.strip() and frozen["incremental_checks"] == prior_checks
                    and frozen["independent_scope"] == previous["independent_scope"]):
                raise Invalid("A verification amendment must change the approved observations or independent scope")
            implementation, _ = self.retrieve("implementer", sorted(set(refs + frozen["cases"])))
            frozen["implementation_context"] = {"revision": implementation["baseline"]["git_commit"],
                "ids": sorted(set(refs + frozen["cases"])), "manifest_sha256": implementation["manifest_sha256"]}
            frozen["continued_from"] = match[1]
            frozen["resume_head"], frozen["resume_pr"] = match[2], live["number"]
            key = digest(frozen)
            self.record(issue["number"], "plan", {"hash": key, "plan": frozen, "request": comment["id"]},
                        f"Refreshed plan for the current harness policy. To authorize it, post `/echo approve {key}`."
                        f"\n\n````json\n{json.dumps(frozen, indent=2, ensure_ascii=True)}\n````")
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:awaiting-approval"])
            return True
        return False

    def load_artifact(self, run, name, member="evidence.json"):
        return self.load_artifact_members(run, name, (member,))[0]

    def load_artifact_members(self, run, name, expected):
        candidates = [item for item in self.api.pages(f"actions/runs/{run}/artifacts", "artifacts")
                      if item["name"] == name and not item["expired"]]
        if not candidates:
            raise EvidenceUnavailable(f"Run {run} evidence unavailable or expired; rerun verification for the current candidate")
        if len(candidates) != 1 or candidates[0]["size_in_bytes"] > 12_000_000:
            raise Invalid("Ambiguous or oversized run evidence")
        item = candidates[0]
        req = urllib.request.Request(f"{self.api.origin}/{self.api.repo}/actions/artifacts/{item['id']}/zip")
        # Never forward the installation token to an object-storage redirect.
        req.add_unredirected_header("Authorization", f"Bearer {self.api.token}")
        with urllib.request.urlopen(req, timeout=30) as response:
            content = response.read(12_000_001)
        if len(content) > 12_000_000:
            raise Invalid("Run evidence compressed size exceeded")
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if (len(members) != len(expected) or {item.filename for item in members} != set(expected)
                    or any(item.file_size > 2_000_000 for item in members)):
                raise Invalid("Unexpected run evidence archive")
            return tuple(object_json(archive.read(member).decode("utf-8")) for member in expected)

    def ci(self, pull):
        if "current_candidate" not in pull:
            pull = self.current_pull(pull["number"])
        if not pull["current_candidate"]:
            return None
        sha = pull["head"]["sha"]
        candidate = pull.get("merge_commit_sha")
        identities = dict.fromkeys(value for value in (sha, candidate) if value and SHA.fullmatch(value))
        runs = chain.from_iterable(self.api.pages(f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={value}",
                                                  "workflow_runs", limit=100) for value in identities)
        for run in sorted(runs, key=lambda item: (item.get("run_started_at") or item.get("created_at") or "",
                                                  item["id"]), reverse=True):
            if (run.get("event") != "pull_request" or run.get("path", "").split("@")[0] != ".github/workflows/ci.yml"
                    or (run.get("head_repository") or {}).get("full_name") != self.api.repository
                    or run.get("head_sha") not in (sha, candidate)
                    or not any(item.get("number") == pull["number"] and item.get("base", {}).get("ref") == MAIN
                               and item.get("head", {}).get("ref") == pull["head"]["ref"]
                               and item.get("head", {}).get("sha") == sha
                               for item in run.get("pull_requests", []))):
                continue
            if run["status"] != "completed":
                return None
            if run["conclusion"] not in {"success", "failure"}:
                # Never fall back to an older passing observation for the same candidate.
                raise ReconciliationWait(f"CI run {run['id']} did not complete verification; rerun candidate CI")
            base = pull["base"]["sha"]
            if evidence := self.load_candidate_ci(run, sha, base):
                tree = pull["candidate_tree"]
                if evidence["sha"] != candidate and self.candidate_tree(evidence["sha"], base, sha) != tree:
                    raise Invalid("CI evidence conflicts with the current candidate parents or tree")
                return {**evidence, "tree": tree}
        return None

    def load_candidate_ci(self, run, head, base, candidate=None):
        evidence = self.load_artifact(run["id"], f"echo-ci-{run['id']}-{run['run_attempt']}")
        if evidence.get("base") != base:
            return None
        if (evidence.get("schema") != 1 or evidence.get("head") != head
                or str(evidence.get("run_id")) != str(run["id"])
                or str(evidence.get("attempt")) != str(run["run_attempt"])
                or not SHA.fullmatch(evidence.get("sha") or "") or candidate is not None and evidence["sha"] != candidate
                or evidence.get("green") is not (run["conclusion"] == "success")):
            raise Invalid("CI evidence conflicts with its authenticated run or candidate")
        if evidence["green"]:
            require_complete_green_ci(evidence)
        return {**evidence, "id": run["id"], "attempt": run["run_attempt"]}

    def issued_status(self, sha):
        recent = self.api.get(f"commits/{sha}/statuses?per_page=30")
        return next((item for item in recent if item["context"] == STATUS_CONTEXT and
                     ((item.get("creator") or {}).get("login") == self.status_issuer if self.status_issuer
                      else (item.get("creator") or {}).get("id") == BOT_ID)), None)

    def branch_covers_base(self, pull):
        base, head = pull["base"]["sha"], pull["head"]["sha"]
        comparison = self.api.get(f"compare/{base}...{head}?per_page=1")
        return (comparison["status"] == "ahead" and comparison["behind_by"] == 0
                and comparison["merge_base_commit"]["sha"] == base)

    def verify_head_status(self, pull, ci, prior):
        live = self.current_pull(pull["number"])
        if (not matches_ci(live, ci) or live["draft"] or live.get("body") != pull.get("body")
                or live["head"]["ref"] != pull["head"]["ref"]):
            raise Invalid("PR or tested merge candidate changed before authorization")
        head, base = ci["head"], ci["base"]
        binding = ((prior or {}).get("target_url") or "").partition("#")[2]
        if binding.startswith("echo-pr-") and not binding.startswith(f'echo-pr-{live["number"]}-'):
            raise Invalid("This HEAD was already used by another PR; push a fresh revision")
        commit = self.api.get(f"git/commits/{head}")
        if ((commit.get("tree") or {}).get("sha") != ci["tree"] or commit.get("sha") != head
                or not self.branch_covers_base(live)):
            raise Invalid("The current base must be included in the tested HEAD tree")
        latest = self.ci(live)
        if latest is None:
            raise ReconciliationWait("Awaiting the latest CI before merge authorization")
        if not ci["green"] or review_evidence_hash(latest) != review_evidence_hash(ci):
            raise Invalid("Current full CI does not match the authorized evidence")
        require_complete_green_ci(ci)
        if not any(item["type"] == "required_status_checks"
                   and item["parameters"]["strict_required_status_checks_policy"]
                   and any(check["context"] == STATUS_CONTEXT and str(check.get("integration_id")) == self.status_app_id
                           for check in item["parameters"]["required_status_checks"])
                   and any(check["context"] == "echo-ci" and check.get("integration_id")
                           for check in item["parameters"]["required_status_checks"])
                   for item in self.api.pages(f"rules/branches/{MAIN}")):
            raise Invalid("HEAD authorization requires strict CI and the configured status App on main")
        claims = [entry["number"] for entry in self.api.pages("pulls?state=open&base=main")
                  if entry.get("state") == "open" and entry["head"]["sha"] == head]
        if claims != [live["number"]]:
            raise Invalid("Another open PR claims this HEAD")
        ref = "/".join(quoted(part) for part in live["head"]["ref"].split("/"))
        if (self.api.get(f"git/ref/heads/{ref}")["object"]["sha"] != head
                or self.api.get(f"git/ref/heads/{MAIN}")["object"]["sha"] != base):
            raise Invalid("HEAD or main moved before status publication")
        return live

    def status(self, pull, state, description, *, ci=None, authorization=None, revalidate=None):
        if not eligible(pull, self.api.repository):
            return
        number, head = pull["number"], pull["head"]["sha"]
        if not SHA.fullmatch(head):
            raise Invalid("Missing PR HEAD for the required status")
        prior = self.issued_status(head)
        binding = f"echo-pr-{number}-"
        marker = binding + state
        if state == "success":
            if ci is None or authorization is None:
                raise Invalid("HEAD success requires authenticated CI and exact authorization")
            pull = self.verify_head_status(pull, ci, prior)
            marker = binding + digest([authorization, review_evidence_hash(ci)])
        elif prior and (previous := (prior.get("target_url") or "").partition("#")[2]).startswith("echo-pr-"):
            marker = previous
        payload = {"state": state, "context": STATUS_CONTEXT, "description": description[:135],
                   "target_url": f"https://github.com/{self.api.repository}/actions/runs/{self.run_id}#{marker}"}
        live = self.api.get(f"pulls/{number}")
        # A terminal PR can report the integrated commit as merge_commit_sha.
        if (not eligible(live, self.api.repository) or live["head"]["sha"] != head
                or live["head"]["ref"] != pull["head"]["ref"]):
            return
        candidate = live.get("merge_commit_sha") or ""
        legacy = self.issued_status(candidate) if candidate != head and SHA.fullmatch(candidate) else None
        base = self.api.get(f"git/ref/heads/{MAIN}")["object"]["sha"]
        if self.control_revision and base != self.control_revision:
            raise ReconciliationWait("Main advanced; reconcile with the current controller before publishing a status")
        tree = self.candidate_tree(candidate, base, head) if state == "success" or legacy else None
        final = self.api.get(f"pulls/{number}")
        if (not eligible(final, self.api.repository) or final["head"]["sha"] != head
                or final["head"]["ref"] != pull["head"]["ref"] or head == base):
            return
        if state == "success" and (
                final["draft"] or final.get("body") != pull.get("body")
                or (base, tree) != (ci["base"], ci["tree"])
                or (final.get("merge_commit_sha") != candidate
                    and self.candidate_tree(final.get("merge_commit_sha") or "", base, head) != ci["tree"])
                or self.api.get(f"git/ref/heads/{MAIN}")["object"]["sha"] != base):
            raise Invalid("PR or main changed before status publication")
        if revalidate is not None:
            revalidate()
            live = self.api.get(f"pulls/{number}")
            if (not eligible(live, self.api.repository) or live["draft"] or live.get("body") != final.get("body")
                    or live["head"]["sha"] != head or live["head"]["ref"] != pull["head"]["ref"]
                    or self.api.get(f"git/ref/heads/{MAIN}")["object"]["sha"] != base
                    or (live.get("merge_commit_sha") != final.get("merge_commit_sha")
                        and self.candidate_tree(live.get("merge_commit_sha") or "", base, head) != ci["tree"])):
                raise ReconciliationWait("PR or main changed during authorization; await reconciliation")
        if legacy and legacy["state"] != state and tree and final.get("merge_commit_sha") == candidate:
            # Keep any status already present on the live test merge commit in sync.
            self.status_api.post(f"statuses/{candidate}", payload)
        if (not prior or prior["state"] != state or prior["description"] != payload["description"]
                or not (prior.get("target_url") or "").endswith(f"#{marker}")):
            self.status_api.post(f"statuses/{head}", payload)
        return True

    def check_approval_current(self, approval):
        issue = self.api.get(f'issues/{approval["plan"]["snapshot"]["issue"]}')
        if (issue["state"] != "open" or not self.can_operate(approval["actor"])
                or self.plan_context(issue) != approval["plan"]["snapshot"]):
            raise Invalid("The exact Issue, ground truth or harness snapshot changed")
        current = current_approvals(self.records(issue["number"], self.comments(issue["number"])),
                                    approval["plan"]["snapshot"])
        if not current or current[-1]["hash"] != approval["hash"]:
            raise Invalid("The approved plan was superseded")

    def linked_pulls(self, number):
        return [pull for pull in self.api.pages("pulls?state=open&base=main")
                if eligible(pull, self.api.repository) and linked(pull) == number]

    def finish_if_terminal(self, issue, events=(), pull=None):
        number = issue["number"]
        if issue["state"] != "open":
            self.api.labels(number, PLAN_LABELS | WORK_STAGES)
            for entry in self.linked_pulls(number):
                self.status(entry, "failure", "Linked Issue closed")
            return True
        # A merge may become visible before GitHub closes the linked Issue.
        published = dict.fromkeys(entry["value"]["pr"] for _, entry in events if entry["kind"] == "publication")
        candidates = (pull,) if pull is not None else (self.api.get(f"pulls/{pr}") for pr in published)
        if any(entry.get("merged") is True and entry["base"]["ref"] == MAIN and linked(entry) == number
               for entry in candidates):
            self.api.labels(number, PLAN_LABELS | WORK_STAGES)
            return True
        return False

    def current_pull(self, number):
        pull = self.api.get(f"pulls/{number}")
        pull["current_candidate"] = False
        if not eligible(pull, self.api.repository):
            return pull
        base = self.api.get(f"git/ref/heads/{MAIN}")["object"]["sha"]
        if not SHA.fullmatch(base):
            raise Invalid("Invalid current main revision")
        if self.control_revision and base != self.control_revision:
            raise ReconciliationWait("Main advanced during reconciliation; the next run will load the current policy")
        pull["base"] = {**pull["base"], "sha": base}
        tree = self.candidate_tree(pull.get("merge_commit_sha") or "", base, pull["head"]["sha"])
        pull.update(current_candidate=bool(tree), candidate_tree=tree)
        return pull

    def candidate_tree(self, candidate, base, head):
        if not SHA.fullmatch(candidate):
            return None
        try:
            commit = self.api.get(f"git/commits/{candidate}")
        except APIError as error:
            if error.status == 404:
                return None
            raise
        tree = (commit.get("tree") or {}).get("sha") or ""
        if (commit.get("sha") == candidate and SHA.fullmatch(tree) and
                [parent.get("sha") for parent in commit["parents"]] == [base, head]):
            return tree
        return None

    def fix_comment(self, number, key):
        actor = self.api.request("GET", "user", publish=True)["id"]
        marker = f"<!-- echo-fix-v1 {key} -->"
        comments = [item for item in self.comments(number) if (item.get("user") or {}).get("id") == actor
                    and (item.get("body") or "").endswith("\n" + marker)]
        if len(comments) > 1 or any(item["created_at"] != item["updated_at"] for item in comments):
            raise Invalid("Implementation repair request was duplicated or edited")
        return comments[0] if comments else None

    def fix_request_time(self, number, key, events):
        sent = [entry["value"]["created_at"] for _, entry in events if entry["kind"] == "fix-dispatched"
                and entry["value"]["pr"] == number and entry["value"]["key"] == key]
        if sent:
            return datetime.fromisoformat(sent[-1])
        comment = self.fix_comment(number, key)
        return datetime.fromisoformat(comment["created_at"]) if comment else None

    def human_implementation(self, pull, events):
        entry = next((entry["value"] for _, entry in reversed(events)
                      if entry["kind"] == "human-implementation" and entry["value"]["pr"] == pull["number"]), None)
        if not entry:
            return None
        if not self.can_operate(entry["actor"]):
            raise OperationBlocked("Human implementation owner is no longer authorized; record a fresh takeover")
        head = pull["head"]["sha"]
        if head != entry["head"]:
            comparison = self.api.get(f"compare/{entry['head']}...{head}")
            if comparison["status"] != "ahead" or comparison["merge_base_commit"]["sha"] != entry["head"]:
                raise OperationBlocked("Human implementation branch history changed; record a fresh takeover")
        return entry

    def authorize_human_implementation(self, issue, pull, approved, events):
        if not pull["draft"]:
            return events
        consumed = {entry["value"]["comment"] for _, entry in events if entry["kind"] == "human-implementation"}
        for comment in reversed(self.comments(issue["number"])):
            match = RESUME_IMPLEMENTATION.fullmatch((comment.get("body") or "").strip())
            actor = comment.get("user") or {}
            if (not match or match.groups() != (approved["hash"], pull["head"]["sha"])
                    or comment["id"] <= approved["comment"] or comment["id"] in consumed
                    or actor.get("type") != "User" or comment.get("created_at") != comment.get("updated_at")
                    or not self.can_operate(actor.get("login"))):
                continue
            # The operator takes ownership of the existing Draft, never the independent files.
            self.check_approval_current(approved)
            live = self.current_pull(pull["number"])
            if (not eligible(live, self.api.repository) or not live["draft"] or linked(live) != issue["number"]
                    or live["head"]["sha"] != pull["head"]["sha"] or live["base"]["sha"] != pull["base"]["sha"]):
                raise Invalid("Human implementation authorization became stale")
            since = min(issue.get("created_at", live["created_at"]), live["created_at"])
            sessions = self.api.cloud_sessions(live, since)
            if any(item["state"] not in CLOUD_TERMINAL or item["task_state"] not in CLOUD_TERMINAL for item in sessions):
                raise ReconciliationWait("Wait for the active Cloud Agent before taking ownership")
            if not self.human_replay_idle(pull, events):
                raise ReconciliationWait("Wait for the active independent replay before taking ownership")
            # Normal scoped_files validation still applies to every subsequent candidate.
            self.scoped_files(live, approved, events, empty_draft=True)
            value = {"pr": pull["number"], "head": live["head"]["sha"], "base": live["base"]["sha"],
                     "plan": approved["hash"], "actor": actor["login"], "comment": comment["id"]}
            self.record(issue["number"], "human-implementation", value,
                        f"Human implementation ownership recorded for `{value['head']}`; automatic repair is paused.")
            return self.records(issue["number"], self.comments(issue["number"]))
        return events

    def cloud_ready(self, issue, pull, events, allow_terminal=False):
        since = min(issue.get("created_at", pull["created_at"]), pull["created_at"])
        sessions = self.api.cloud_sessions(pull, since)
        if any(item["state"] not in CLOUD_TERMINAL or item["task_state"] not in CLOUD_TERMINAL for item in sessions):
            return None
        if self.human_implementation(pull, events):
            return sorted({item["id"] for item in sessions})
        repairs = [entry["value"] for _, entry in events if entry["kind"] == "fix"
                   and entry["value"]["pr"] == pull["number"]]
        completed = sessions
        if repairs:
            requested_at = self.fix_request_time(pull["number"], repairs[-1]["key"], events)
            if requested_at:
                known = set(repairs[-1].get("sessions", []))
                completed = [item for item in sessions if item["id"] not in known
                             and datetime.fromisoformat(item["created_at"]) >= requested_at]
                if not completed and datetime.now(timezone.utc) - requested_at > timedelta(minutes=75):
                    raise Invalid("GitHub has no completed Cloud Agent session for the repair request")
        if not completed:
            return None
        latest = max(completed, key=lambda item: (datetime.fromisoformat(item["created_at"]), item["id"]))
        successful = (latest["state"] == latest["task_state"] == "completed" and latest.get("completed_at"))
        if not successful and not allow_terminal:
            raise OperationBlocked("Cloud Agent did not complete; inspect the session before requesting repair")
        return sorted({item["id"] for item in sessions})

    def require_cloud_idle(self, issue, pull, events, allow_terminal=False, *, reviewed_ci=None):
        live = self.current_pull(pull["number"])
        candidate_changed = (not matches_ci(live, reviewed_ci) if reviewed_ci is not None else
                             pull.get("current_candidate") and (not live["current_candidate"] or
                                 live.get("merge_commit_sha") != pull.get("merge_commit_sha")))
        if (not eligible(live, self.api.repository) or linked(live) != issue["number"]
                or live["head"]["sha"] != pull["head"]["sha"] or live["base"]["sha"] != pull["base"]["sha"]
                or candidate_changed):
            raise Invalid("Branch changed or Cloud Agent is still working")
        sessions = self.cloud_ready(issue, live, events, allow_terminal)
        if sessions is None:
            raise Invalid("Branch changed or Cloud Agent is still working")
        return sessions

    def base_refresh_attempts(self, pull, events):
        pair = [pull["head"]["sha"], pull["base"]["sha"]]
        return [entry for _, entry in events if entry["kind"] in {"update-base-attempt", "update-base", "update-base-blocked"}
                and entry["value"]["pr"] == pull["number"] and entry["value"]["pair"] == pair]

    def refreshing_base(self, issue, pull, events):
        attempts = self.base_refresh_attempts(pull, events)
        if not attempts or attempts[-1]["kind"] == "update-base-attempt":
            return False
        latest = attempts[-1]
        if (latest["kind"] == "update-base" and
                datetime.now(timezone.utc) - datetime.fromisoformat(latest["value"]["started_at"]) <= timedelta(minutes=45)):
            self.status(pull, "pending", "Awaiting the requested base refresh")
        else:
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
            self.status(pull, "failure", "Update the PR branch to main or resolve its merge conflicts")
        return True

    def update_base(self, issue, pull, approved, events):
        pair = [pull["head"]["sha"], pull["base"]["sha"]]
        previous = self.base_refresh_attempts(pull, events)
        if self.refreshing_base(issue, pull, events):
            return
        comparison = self.api.get(f"compare/{pair[1]}...{pair[0]}")
        if comparison["status"] not in {"behind", "diverged"}:
            return
        self.check_approval_current(approved)
        live = self.current_pull(pull["number"])
        if ([live["head"]["sha"], live["base"]["sha"]] != pair or not live["draft"]
                or not eligible(live, self.api.repository) or linked(live) != issue["number"]):
            return
        self.require_cloud_idle(issue, live, events)
        number = issue["number"]
        details = {"pr": live["number"], "pair": pair, "started_at": datetime.now(timezone.utc).isoformat()}
        if len(previous) >= 2:
            self.record(number, "update-base-blocked", details,
                        "Base refresh reached its two automatic attempts. Update the branch manually.")
        else:
            self.record(number, "update-base-attempt", details, f"Requesting a base refresh for `{pair[0]}`.")
            try:
                self.api.request("PUT", f'{self.api.repo}/pulls/{live["number"]}/update-branch',
                                 {"expected_head_sha": pair[0]}, publish=True)
            except APIError as error:
                if error.status not in {409, 422}:
                    raise
                current = self.current_pull(live["number"])
                if (not eligible(current, self.api.repository) or linked(current) != number
                        or [current["head"]["sha"], current["base"]["sha"]] != pair):
                    return
                self.record(number, "update-base-blocked", {**details, "http_status": error.status},
                            "GitHub declined the base refresh. Update the branch or resolve merge conflicts.")
            else:
                self.record(number, "update-base", details,
                            f"GitHub accepted the base refresh for `{pair[0]}` against `{pair[1]}`.")
                return
        self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
        self.status(live, "failure", "Update the PR branch to main or resolve its merge conflicts")

    def scoped_files(self, pull, approved, events, empty_draft=False):
        tree_sha, tree = self.api.tree(pull["head"]["sha"])
        changes = list(self.api.pages(f'pulls/{pull["number"]}/files', limit=300))
        operations = [entry["value"] for _, entry in events if entry["kind"] in {"publication", "implementation-format"}
                      and entry["value"]["pr"] == pull["number"]]
        lineage = {}
        unreachable = set()
        for operation in operations:
            if operation.get("path") == "implementation-format":
                continue
            compared = self.api.get(f'compare/{operation["commit"]}...{pull["head"]["sha"]}')
            if compared["status"] in {"ahead", "identical"}:
                lineage.update(operation["files"])
            else:
                unreachable.update(operation["files"])
        published = dict(lineage)
        for path, expected in list(lineage.items()):
            actual = tree.get(path)
            if (path not in approved["plan"]["independent_scope"] or actual is None
                    or actual.get("mode") != "100644" or actual.get("sha") != expected):
                del lineage[path]
        for entry in changes:
            path = entry["filename"]
            if entry["status"] != "removed" and (tree.get(path) or {}).get("mode") != "100644":
                raise Invalid("Candidate contains nonregular files")
        if changes or not empty_draft:
            try:
                enforce_diff(changes, approved["plan"]["scope"], lineage)
            except IndependentScopeViolation as error:
                if unreachable.intersection(error.paths):
                    raise Invalid("Independent publication history changed; scope recovery requires a maintainer") from None
                error.published = published
                error.changes = {entry["filename"]: entry["status"] for entry in changes}
                error.tree_sha = tree_sha
                error.tree = tree
                raise
        return tree_sha, tree, changes, lineage, operations

    def recover_independent_scope(self, issue, pull, approved, events, failure):
        number = pull["number"]
        head, base = pull["head"]["sha"], pull["base"]["sha"]
        key = digest([number, head, base, approved["hash"], failure.paths])
        repairs = [entry["value"] for _, entry in events if entry["kind"] == "scope-recovery"
                   and entry["value"]["pr"] == number]
        if not pull["draft"] or len(failure.paths) > 6 or (repairs and repairs[-1]["key"] != key):
            raise failure
        self.check_approval_current(approved)
        self.require_cloud_idle(issue, pull, events)
        if repairs:
            commit = repairs[-1]["commit"]
        else:
            implementation = sum(entry["kind"] == "fix" and entry["value"]["pr"] == number for _, entry in events)
            if implementation >= LIMITS["implementation"]:
                raise OperationBlocked("Implementation repair budget exhausted before scope recovery")
            comparison = self.api.get(f"compare/{base}...{head}")
            ancestor = (comparison.get("merge_base_commit") or {}).get("sha", "")
            if not SHA.fullmatch(ancestor):
                raise Invalid("No verified merge base for independent scope recovery")
            _, original = self.api.tree(ancestor)
            changes = {}
            for path in failure.paths:
                if path in failure.published:
                    changes[path] = failure.published[path]
                elif path in original and original[path].get("mode") == "100644":
                    changes[path] = original[path]["sha"]
                elif path not in original and failure.changes[path] == "added" and path in failure.tree:
                    changes[path] = None
                else:
                    raise Invalid("Independent scope recovery requires a regular original blob or an exact addition")
            commit = self.api.restore_independent_commit(number, changes, head, failure.tree_sha)
            _, restored = self.api.tree(commit)
            expected = {path: (item["mode"], item["sha"]) for path, item in failure.tree.items() if item["mode"] != "040000"}
            after = {path: (item["mode"], item["sha"]) for path, item in restored.items() if item["mode"] != "040000"}
            for path, oid in changes.items():
                if oid is None:
                    expected.pop(path, None)
                else:
                    expected[path] = ("100644", oid)
            if after != expected:
                raise Invalid("Recovery commit does not contain the exact independent restores")
            self.record(issue["number"], "scope-recovery", {"pr": number, "key": key, "commit": commit,
                        "head": head, "base": base, "plan": approved["hash"], "paths": changes},
                        f"Restored independent scope on `{head}` for {len(changes)} path(s). Fresh CI is required.")
        self.check_approval_current(approved)
        self.require_cloud_idle(issue, pull, events)
        self.status(pull, "failure", "Unauthorized independent changes; fresh CI required after restore")
        self.api.advance(pull, head, base, commit)

    def task_context(self, role, approved, material):
        plan = approved["plan"]
        manifest, text = self.retrieve(role, sorted(set(plan["references"] + plan["cases"])))
        verification = issue_verification(plan) if role in {"tester", "triage", "test-repair-auditor", "reviewer"} else {}
        data = {**material, "verification_scope": verification, "plan": approved["plan"], "approved_plan_sha256": approved["hash"],
                "context_manifest": manifest["manifest_sha256"],
                "citations": sorted({item["path"] for item in manifest["selection"]})}
        return data, manifest, text

    def context_task(self, role, approved, material, tree, paths, *, repair_files=None):
        data, manifest, text = self.task_context(role, approved, material)
        source = {path: self.api.file(tree, path) for path in sorted(set(paths))}
        files = {path: body for path, body in source.items() if body is not None}
        if repair_files is not None:
            files.update(repair_files)
        return invoke(role, text.decode("utf-8"), data, files, manifest=manifest), data

    def verdict_task(self, issue, events, key, role, approved, material, tree, paths):
        mode = material.get("mode", "review" if role == "reviewer" else "audit")
        return self.validated_task(issue, events, key, role, approved, material, tree, paths, mode,
                                   lambda reply, data: validate_verdict(reply, VERDICTS, data["citations"], data.get("current_replay")))

    def audit_verdict(self, issue, approved, events, tree, before, after, proposal, material, resolved, technical, missing):
        context = audit_context(approved, proposal, material, before, after, resolved, technical, missing)
        confirmation = None
        if proposal.get("kind", "repair") == "repair" and not proposal.get("technical"):
            diagnosis = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "triage"
                              and entry["value"]["key"] == proposal["key"] and entry["value"]["route"] == "TEST_REPAIR"), {})
            confirmation = diagnosis.get("confirmation")
            if confirmation and not self.can_operate(confirmation["actor"]):
                raise Invalid("Triage confirmation is no longer authorized")
            targets = set(proposal["targets"])
            context["diagnosis"]["triage_findings_before"] = [
                claim for claim in diagnosis.get("failures", []) if claim["kind"] == "TEST_DEFECT" and claim["id"] in targets
            ]
        proposal_hash = context["identity"]["proposal_sha256"]
        replay = {"run": after["run_id"], "attempt": after["attempt"], "candidate": after["sha"],
                  "evidence_sha256": digest(after)}
        previous = [item["value"] for _, item in events if item["kind"] == "audit"
                    and item["value"]["proposal"] == proposal_hash]
        human = None
        if proposal.get("audit_retry", {}).get("human_reviewer"):
            data, manifest, _ = self.task_context("test-repair-auditor", approved, context)
            reviewed = self.human_audit_verdict(issue, events, data, manifest, proposal, after)
            if reviewed is None:
                return None
            verdict, reply, human = reviewed
        else:
            if previous:
                proof = {"key": proposal["key"], "plan": approved["hash"], "oracle": proposal["oracle"],
                         "replay": replay, "resolved": resolved, "missing_verification": missing,
                         "audit_contract_version": AUDIT_CONTRACT_VERSION}
                if (len(previous) != 1 or previous[0].get("verdict") not in VERDICTS
                        or any(previous[0].get(field) != value for field, value in proof.items())):
                    raise Invalid("Recorded audit does not match the authenticated replay")
                return previous[0]["verdict"]
            try:
                verdict, reply, data = self.verdict_task(issue, events, proposal_hash, "test-repair-auditor", approved, context,
                                                        tree, proposal["files"])
            except AgentFailure as failure:
                waiting = {"proposal": proposal_hash, "replay": replay}
                if (failure.retryable and failure.category in TRANSIENT_AGENT_FAILURES
                        and not any(entry["kind"] == "audit-wait" and entry["value"] == waiting for _, entry in events)):
                    self.record(issue["number"], "audit-wait", waiting,
                                f"Independent audit pending after a {failure.category} error.")
                raise
        entry = {
            "key": proposal["key"], "verdict": verdict, "resolved": resolved,
            "proposal": proposal_hash, "plan": approved["hash"], "oracle": proposal["oracle"],
            "replay": replay,
            "audit_contract_version": AUDIT_CONTRACT_VERSION, "observed_replay": replay_observation(context["current_replay"]),
            "previous_audit": context["history"].get("audit"),
            "verification_revision": proposal.get("verification_revision"), "missing_verification": missing,
            "verified_incremental_checks": context["coverage"]["verified_incremental_checks"],
            "product_requirements_open": context["coverage"]["product_requirements_open"],
            "context": data["context_manifest"], "references": reply["references"],
        }
        if human:
            entry["human_audit"] = human
        if human and previous and previous != [entry]:
            raise Invalid("The human audit of this exact proposal was already recorded")
        if confirmation and not self.can_operate(confirmation["actor"]):
            raise Invalid("Triage confirmation is no longer authorized")
        if not human or not previous:
            title = "Human test repair audit" if human else "Coverage audit" if context["mode"] == "coverage" else "Test repair audit"
            message = f"{title} — **{verdict}**\n\n{reply['evidence']}"
            if verdict != "PASS" and proposal.get("kind", "repair") == "repair" and not proposal.get("technical"):
                message += (f"\n\nA maintainer can request an isolated replay of a revised patch with "
                            f"`/echo recover-tests {approved['hash']} {proposal['head']} {replay['run']}:{replay['attempt']}` "
                            "and a fenced JSON object with the authorized files. Explicit human recovery does not consume automatic replay slots.")
            self.record(issue["number"], "audit", entry, message)
        return verdict

    def validated_task(self, issue, events, key, role, approved, material, tree, paths, mode, validate):
        data = None

        def request(task):
            nonlocal data
            reply, data = self.context_task(role, approved, task, tree, paths)
            return reply

        def check(reply):
            return validate(reply, data), reply, data

        while True:
            attempt = self.begin_agent_attempt(issue, events, key, role)
            try:
                return validated_response(role, mode, material, request, check)
            except AgentFailure as error:
                if attempt >= AGENT_ATTEMPT_LIMIT:
                    error.retryable = False
                if not error.category.startswith("response-") or not error.retryable:
                    raise
                material = {**material, "correction": error.reason}
                events = self.records(issue["number"], self.comments(issue["number"]))

    def frozen_oracle(self, issue, approved, events, *, existing_only=False):
        plan = approved["plan"]
        manifest, text = self.retrieve("tester", sorted(set(plan["references"] + plan["cases"])))
        context = oracle_context_hash(manifest)
        history = {entry["value"]["hash"]: entry["value"] for _, entry in events if entry["kind"] == "approval"}
        oracles = {entry["value"]["plan"]: entry["value"] for _, entry in events if entry["kind"] == "test-oracles"}
        prior = approved
        while prior and prior["hash"] not in oracles:
            prior = history.pop(prior.get("extends") or prior["plan"].get("continued_from"), None)
        if prior:
            receipt = oracles[prior["hash"]]
            frozen = receipt["oracle"]
            response = {"oracles": frozen["oracles"]}
            if receipt["context"] != context or validate_oracles(response, prior, manifest) != frozen:
                raise Invalid("Frozen test oracle is invalid or stale")
            if prior["hash"] == approved["hash"]:
                return frozen
            frozen = validate_oracles(response, approved, manifest)
        elif existing_only:
            return None
        else:
            key = digest([approved["hash"], context])
            last = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "oracle-rejection"
                         and entry["value"]["key"] == key), None)
            if last and not last["retryable"]:
                raise AgentFailure("tester", "oracle", "blocked", last["reason"])
            attempt = self.begin_agent_attempt(issue, events, key, "test-oracles")
            try:
                frozen = oracle_plan(approved, manifest, text.decode("utf-8"), invoker=invoke,
                                     correction=last["reason"] if last else None)
            except AgentFailure as error:
                error.retryable = error.retryable and attempt < AGENT_ATTEMPT_LIMIT
                reason = error.reason[:750]
                self.record(issue["number"], "oracle-rejection", {"key": key, "reason": reason,
                            "retryable": error.retryable}, f"{str(error)[:850]}")
                raise
        self.record(issue["number"], "test-oracles", {"plan": approved["hash"], "context": context, "oracle": frozen},
                    f"Frozen specification oracles `{frozen['sha256']}` for plan `{approved['hash']}`.")
        return frozen

    def confirm_triage(self, issue, pull, approved, events, ci, previous_id, decision, targets, material):
        if decision is not None and (not decision["failures"] or any(item["kind"] != "INCONCLUSIVE" for item in decision["failures"])):
            return decision
        key = decision["key"] if decision is not None else candidate_key(pull, approved["hash"], approved["plan"]["snapshot"]["policy"], ci)
        number = issue["number"]
        for comment in reversed(self.comments(number)):
            header, _, payload = (comment.get("body") or "").partition("\n")
            user = comment.get("user") or {}
            match = CONFIRM_TRIAGE.fullmatch(header.strip())
            if (not match or match[1] != key or comment["id"] <= max(previous_id, approved["comment"])
                    or user.get("type") != "User" or comment.get("created_at") != comment.get("updated_at")
                    or not self.can_operate(user.get("login"))):
                continue
            if len(payload.encode("utf-8")) > 24_000:
                raise Invalid("Triage confirmation payload exceeds 24000 bytes")
            fenced = re.fullmatch(r"\s*```json\s*\n(.*?)\n```\s*", payload, re.S)
            if fenced is None:
                raise Invalid("Triage confirmation requires a fenced JSON object")
            context, _, _ = self.task_context("triage", approved, material)
            route, claims = decide(ci["cases"], object_json(fenced[1]), targets, context["citations"])
            if route not in {"TEST_REPAIR", "IMPLEMENTATION_REPAIR"}:
                raise Invalid("Triage confirmation requires a supported defect diagnosis")
            self.check_repair_candidate(issue, pull, approved, ci, events)
            live = self.current_pull(pull["number"])
            latest = self.ci(live)
            if latest is None or candidate_key(live, approved["hash"], approved["plan"]["snapshot"]["policy"], latest) != key:
                raise ReconciliationWait("CI changed before triage confirmation; evaluate the current candidate")
            confirmation = {"prior": previous_id, "comment": comment["id"], "actor": user["login"]}
            confirmed = {"key": key, "route": route, "failures": claims, "confirmation": confirmation}
            self.record(number, "triage", confirmed, f"Maintainer triage confirmation — **{route}** for `{ci['head']}`.")
            return confirmed
        return decision

    def begin_agent_attempt(self, issue, events, key, role):
        attempts = agent_attempt_count(events, key, role)
        if attempts >= AGENT_ATTEMPT_LIMIT:
            raise OperationBlocked(f"{role} retry limit reached for this candidate")
        prepare_cli(role)
        self.record(issue["number"], "agent-attempt", {"key": key, "role": role,
                    "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT")},
                    f"Attempt {attempts + 1} of {AGENT_ATTEMPT_LIMIT} for {role} on this verified candidate.")
        return attempts + 1

    @staticmethod
    def test_files(files, allowed):
        if not isinstance(files, dict):
            raise InvalidSchema("files must be a JSON object mapping paths to complete file text")
        if not files:
            raise InvalidSchema("files must contain at least one authorized path")
        if len(files) > TEST_FILE_LIMIT:
            raise InvalidSchema(f"files exceeds {TEST_FILE_LIMIT} paths (received {len(files)})")
        if not set(files) <= set(allowed):
            raise Invalid("files contains a path outside the exact authorized file scope in task.json.allowed_files")
        for index, (path, body) in enumerate(files.items()):
            allowed_path(path, True)
            field = f"files value {index + 1}"
            require_text(body, field, TEST_FILE_BYTES)
            size = len(body.encode("utf-8"))
            if size > TEST_FILE_BYTES:
                raise InvalidSchema(f"{field} exceeds {TEST_FILE_BYTES} UTF-8 bytes (received {size})")
            if not body.endswith("\n") or "\r" in body or "\0" in body:
                raise InvalidSchema(f"{field} must end with LF and contain no CR or NUL")
            if re.search(r"\b(?:test|it|describe)\.(?:skip|todo|only)\b|@Disabled\b", body):
                raise Invalid("Independent evidence may not disable tests")
        return files

    def generate_tests(self, approval, tree, allowed, material, *, repair_files=None):
        fixtures = {item["test"]: canonical(browser_fixture(item)) + "\n"
                    for item in issue_verification(approval["plan"])["incremental_checks"]
                    if "browser" in item and item["test"] in allowed and item["test"] not in tree}
        writable = set(allowed) - {path for path in allowed if browser_fixture_path(path)}
        if fixtures and not writable:
            return self.test_files(fixtures, allowed)
        if not writable:
            raise Invalid("Browser fixture settings require a newly approved plan")
        task = {**material, "allowed_files": sorted(writable)}

        def validate(out):
            # The pinned CLI can return the file map itself instead of its
            # envelope. Only that unambiguous representation is equivalent.
            # Never drop extra fields, infer paths, or repair source contents.
            bare = (isinstance(out, dict) and bool(out) and set(out) <= writable
                    and all(isinstance(value, str) for value in out.values()))
            canonical_reply = {"files": out} if bare else out
            require_fields(canonical_reply, ("files",), "Tester response")
            validated = self.test_files({**self.test_files(canonical_reply["files"], writable), **fixtures}, allowed)
            if bare:
                print(f"tester/{material['mode']}: normalized exact authorized bare file map ({len(out)} files)",
                      file=sys.stderr)
            if repair_files and any(item.get("category") == "TYPE_CHECK" for item in material.get("targets", [])):
                unchecked_cast = re.compile(r"\bas\s+(?:unknown|any)\s+as\b")
                for path, body in validated.items():
                    if path.endswith((".ts", ".tsx")) and len(unchecked_cast.findall(body)) > len(
                        unchecked_cast.findall(repair_files.get(path, ""))
                    ):
                        raise Invalid("The type repair introduced an unchecked double assertion. Use a typed mock or spy.")
            return validated

        if repair_files is not None:
            if material["mode"] != "repair":
                raise Invalid("Previous proposal files require repair mode")
            repair_files = self.test_files(repair_files, writable)
        return validated_response("tester", material["mode"], task,
            lambda data: self.context_task("tester", approval, data, tree,
                                           [*approval["plan"]["scope"], *allowed], repair_files=repair_files)[0], validate)

    def request_tests(self, issue, approved, tree, allowed, material, events, key, *, repair_files=None):
        if allowed and all(browser_fixture_path(path) for path in allowed):
            return self.generate_tests(approved, tree, allowed, material)
        role = material["mode"] + "-tester"
        rejection = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "tester-rejection"
                          and entry["value"]["key"] == key and entry["value"]["role"] == role), None)
        if rejection and not rejection["retryable"]:
            raise AgentFailure("tester", material["mode"], "blocked", rejection["reason"])
        attempt = self.begin_agent_attempt(issue, events, key, role)
        try:
            generated = self.generate_tests(approved, tree, allowed,
                                            {**material, "correction": rejection["reason"] if rejection else None},
                                            repair_files=repair_files)
        except AgentFailure as error:
            error.retryable = error.retryable and attempt < AGENT_ATTEMPT_LIMIT
            self.record(issue["number"], "tester-rejection", {"key": key, "role": role, "reason": error.reason,
                        "retryable": error.retryable}, str(error))
            raise
        return self.format_tests(generated, allowed)

    def format_tests(self, files, allowed):
        files = self.test_files(files, allowed)
        return self.test_files(normalize(ROOT, files, allowed, independent=True), allowed)

    def publish(self, issue, pull, files, parent_tree, kind, events, key, approval, oracle):
        application = kind == "implementation-format"
        event_kind = kind if application else "publication"
        scope = approval["plan"]["scope" if application else "independent_scope"]
        if not files.keys() <= set(scope):
            raise Invalid("Publication exceeds the exact approved file scope")
        self.check_approval_current(approval)
        if linked(self.api.get(f'pulls/{pull["number"]}')) != issue["number"]:
            raise Invalid("The PR's linked Issue changed")
        parent = pull["head"]["sha"]
        if application:
            self.require_cloud_idle(issue, pull, events)
        existing = [entry["value"] for _, entry in events if entry["kind"] == event_kind
                    and entry["value"]["pr"] == pull["number"] and entry["value"]["key"] == key]
        if existing:
            if existing[-1].get("oracle", oracle) != oracle:
                raise Invalid("Publication does not identify the frozen oracle")
            commit = existing[-1]["commit"]
        else:
            commit = self.api.candidate_commit(pull["number"], files, parent, parent_tree, independent=not application)
            _, new_tree = self.api.tree(commit)
            blob_ids = {path: new_tree[path]["sha"] for path in files}
            entry = {"pr": pull["number"], "parent": parent, "base": pull["base"]["sha"],
                    "candidate": pull.get("merge_commit_sha"), "commit": commit, "files": blob_ids,
                    "path": kind, "key": key, "plan": approval["hash"], "oracle": oracle}
            # Record the exact unpublished commit before moving the ref. A
            # crash after the ref update cannot erase its authorization.
            description = "application format" if application else f"{kind} test"
            self.record(issue["number"], event_kind, entry,
                        f"Authorized {description} publication `{commit}` from `{parent}`.")
        self.require_cloud_idle(issue, pull, events)
        self.api.advance(pull, parent, pull["base"]["sha"], commit)
        self.api.labels(pull["number"], REPAIRS, ["stage:test"])

    def reconcile_publication(self, issue, pull, approval, operations, events=()):
        for entry in reversed(operations):
            if (entry["parent"] == pull["head"]["sha"] and entry["base"] == pull["base"]["sha"]
                    and entry["plan"] == approval["hash"]
                    and self.same_merge_candidate(pull, entry.get("candidate"))):
                self.check_approval_current(approval)
                if linked(self.api.get(f'pulls/{pull["number"]}')) != issue["number"]:
                    raise Invalid("The PR's linked Issue changed")
                self.require_cloud_idle(issue, pull, events)
                self.api.advance(pull, entry["parent"], entry["base"], entry["commit"])
                self.api.labels(pull["number"], REPAIRS, ["stage:test"])
                return True
        return False

    def same_merge_candidate(self, pull, candidate):
        return (pull.get("current_candidate") and isinstance(candidate, str)
                and (candidate == pull["merge_commit_sha"] or self.candidate_tree(
                    candidate, pull["base"]["sha"], pull["head"]["sha"]
                ) == pull["candidate_tree"]))

    def repair_implementation(self, issue, pull, approval, key, claims, events, ci_run=None):
        self.check_approval_current(approval)
        number = pull["number"]
        head = pull["head"]["sha"]
        resume = ci_run is None
        if self.human_implementation(pull, events):
            raise OperationBlocked("Human implementation recovery active; correct the approved scope and rerun CI")
        attempts = [entry["value"] for _, entry in events if entry["kind"] == "fix"
                    and entry["value"]["pr"] == number]
        current = next((item for item in reversed(attempts) if item["head"] == head and
                        item.get("plan", approval.get("extends") or approval["hash"]) == approval["hash"]), None)
        if current:
            key = current["key"]
        elif len(attempts) + sum(entry["kind"] == "scope-recovery" and entry["value"]["pr"] == number
                                for _, entry in events) >= LIMITS["implementation"]:
            raise OperationBlocked("Implementation repair budget exhausted; maintainer diagnosis required")
        live = self.current_pull(number)
        if (not eligible(live, self.api.repository) or not live["draft"] or linked(live) != issue["number"]
                or live["head"]["sha"] != head or live["base"]["sha"] != pull["base"]["sha"]):
            raise Invalid("Repair authorization became stale")
        marker = f"<!-- echo-fix-v1 {key} -->"
        if self.fix_request_time(number, key, events):
            self.status(pull, "failure", "Cloud Agent completed the repair without changing this head")
            return
        sessions = self.require_cloud_idle(issue, live, events, allow_terminal=resume)
        instructions = self.plan_instructions(issue["number"], approval)
        if resume:
            paths = ", ".join(f"`{path}`" for path in approval["added_paths"])
            request = f"Resume work on this existing Draft PR using the amended scope. Newly authorized paths: {paths}."
        else:
            selected = [item for item in claims if item["kind"] == "IMPLEMENTATION_DEFECT"]
            ci_url = f"https://github.com/{self.api.repository}/actions/runs/{ci_run}"
            request = (f"Repair this existing Draft PR using the failing CI run at {ci_url}. Verify these findings:\n"
                       f"````json\n{json.dumps(selected, ensure_ascii=True)}\n````")
        if current is None:
            self.record(issue["number"], "fix", {"pr": number, "key": key, "head": head, "plan": approval["hash"],
                                                 "sessions": sessions},
                        f"Authorized implementation work on `{head}` for plan `{approval['hash']}`.")
        sent = self.api.post(f"issues/{number}/comments", {"body": (
            f"@copilot {request}\n\n{instructions}\nWork from `{head}`. Edit only scope. "
            f"Preserve independent tests and fixtures. independent_scope is Tester-only.\n{marker}"
        )}, publish=True)
        self.record(issue["number"], "fix-dispatched", {"pr": number, "key": key, "comment": sent["id"],
                                                        "created_at": sent["created_at"]},
                    f"Cloud Agent repair requested in PR #{number}.")
        self.api.labels(number, REPAIRS, ["stage:fix"])
        self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:implementing"])

    def governance_authorization(self, pull):
        number = pull["number"]
        head = pull["head"]["sha"]
        if linked(pull) is not None:
            raise Invalid("Linked PRs must use application authorization")
        changes = list(self.api.pages(f"pulls/{number}/files", limit=300))
        for entry in changes:
            for path in {entry["filename"], entry.get("previous_filename", entry["filename"])}:
                if path.startswith(("docs/ground-truth/", "docs/sources/")):
                    raise Invalid("Baseline changes require a separate baseline process")
                try:
                    allowed_path(path, independent(path))
                except Invalid:
                    continue
                raise Invalid("Application changes require a linked, approved Issue")
        if not changes or pull["draft"]:
            return None
        return next((item["id"] for item in reversed(self.comments(number))
                     if item.get("created_at") == item.get("updated_at")
                     and (item.get("user") or {}).get("type") == "User"
                     and (item.get("user") or {}).get("login", "").casefold() in self.pm
                     and item.get("body", "").strip() == f"/echo governance {head}"), None)

    def governance(self, number):
        pull = self.current_pull(number)
        if not eligible(pull, self.api.repository):
            return
        authorized = self.governance_authorization(pull)
        ci = self.ci(pull) if authorized else None
        if ci and ci["green"] and self.branch_covers_base(pull):
            def revalidate():
                if self.governance_authorization(self.api.get(f"pulls/{number}")) != authorized:
                    raise ReconciliationWait("The exact governance authorization changed")

            self.status(pull, "success", GOVERNANCE_SUCCESS, ci=ci, authorization=authorized, revalidate=revalidate)
        else:
            self.status(pull, "pending", "Awaiting exact governance authorization and full candidate CI")

    def bootstrap_governance_status(self, number, head, base, *, publish=False):
        # A reviewed local checkout can migrate a legacy governance success once.
        # It never executes candidate code or grants a new governance authorization.
        pull = self.current_pull(number)
        if not eligible(pull, self.api.repository) or (pull["head"]["sha"], pull["base"]["sha"]) != (head, base):
            raise Invalid("Bootstrap requires the exact open governance PR, HEAD and main")
        authorization = self.governance_authorization(pull)
        ci = self.ci(pull) if authorization else None
        if not ci or not ci["green"]:
            raise Invalid("Bootstrap requires exact governance authorization and current full CI")
        legacy = self.issued_status(ci["sha"]) or {}
        prefix = f"https://github.com/{self.api.repository}/actions/runs/"
        source = re.fullmatch(re.escape(prefix) + r"([1-9]\d*)", legacy.get("target_url") or "")
        if legacy.get("state") != "success" or legacy.get("description") != GOVERNANCE_SUCCESS or not source:
            raise Invalid("Bootstrap requires the status App's prior governance success on the tested commit")
        self.run_id = int(source[1])
        run = self.api.get(f"actions/runs/{self.run_id}")
        if not self.trusted_run(self.run_id) or run.get("head_sha") != base or run.get("conclusion") != "success":
            raise Invalid("Legacy success must originate from a successful controller run on current main")
        if publish:
            if not self.status(pull, "success", GOVERNANCE_SUCCESS, ci=ci, authorization=authorization):
                raise Invalid("PR changed before bootstrap publication")
        else:
            self.verify_head_status(pull, ci, self.issued_status(head))
        return ci

    def dispatch(self, number):
        if number < 1 or self.event_name == "pull_request_target":
            return
        issue = self.api.get(f"issues/{number}")
        if issue.get("pull_request") or issue["state"] != "open":
            return
        labels = {item["name"] for item in issue["labels"]}
        if not labels.intersection(WORK_STAGES | {"stage:ready-to-implement", "stage:blocked"}):
            return
        current = self.plan_context(issue)
        comments = self.comments(number)
        events = self.records(number, comments)
        approvals = current_approvals(events, current)
        if approvals and self.can_operate(approvals[-1]["actor"]):
            approved = self.apply_scope_extension(issue, approvals[-1], events, comments)
            if ("stage:ready-to-implement" in labels and not self.linked_pulls(number)
                    and not self.finish_if_terminal(issue, events)):
                self.assign(issue, approved)

    def reconcile(self, number, preview=None, result=None, defer_assignment=False):
        if number < 0:
            try:
                self.governance(-number)
            except (ReconciliationWait, EvidenceUnavailable) as error:
                self.status(self.api.get(f"pulls/{-number}"), "pending", str(error))
                print(f"E.C.H.O. governance #{-number} waiting: {error}")
            except Invalid:
                self.status(self.api.get(f"pulls/{-number}"), "failure", "Governance or linked Issue required")
                raise
            return
        issue = self.api.get(f"issues/{number}")
        if issue.get("pull_request"):
            return
        if self.event_name == "pull_request_target":
            source = self.closed_pull_event()
            if source and linked(source) == number and not self.finish_if_terminal(issue, pull=source):
                if not self.linked_pulls(number):
                    self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                    print(f"E.C.H.O. Issue #{number} blocked: PR #{source['number']} closed without merging; reopen it to continue")
            return
        if issue["state"] != "open":
            self.finish_if_terminal(issue)
            return
        labels = {item["name"] for item in issue["labels"]}
        current = self.plan_context(issue)
        comments = self.comments(number)
        events = self.records(number, comments)
        if self.finish_if_terminal(issue, events):
            return
        if "stage:planning" in labels:
            if labels & WORK_STAGES:
                raise Invalid("Finalize the current implementation before replanning")
            for pull in self.linked_pulls(number):
                self.status(pull, "pending", "Awaiting an exact plan approval")
            self.planning(issue, current, events)
            return
        if self.amend_unapproved_plan(issue, events, comments, current):
            return
        approved, plans = self.approval(issue, events, comments, current)
        if self.refresh_plan(issue, events, comments, current, approved):
            for pull in self.linked_pulls(number):
                self.status(pull, "pending", "Awaiting exact refreshed plan approval")
            return
        if approved and any(item.get("verification_amendment") == approved["hash"] and item["snapshot"] == current
                            for item in plans.values()):
            self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:awaiting-approval"])
            for pull in self.linked_pulls(number):
                self.status(self.api.get(f'pulls/{pull["number"]}'), "pending", "Awaiting exact verification amendment approval")
            return
        if approved is None:
            current_plan = next((item for item in reversed(list(plans.values())) if item["snapshot"] == current), None)
            if plans:
                stage = "stage:awaiting-approval" if current_plan and current_plan["status"] == "READY_FOR_APPROVAL" else "stage:blocked"
                self.api.labels(number, PLAN_LABELS | WORK_STAGES, [stage])
            for pull in self.linked_pulls(number):
                if current_plan and current_plan["status"] == "READY_FOR_APPROVAL":
                    self.status(pull, "pending", "Awaiting exact plan approval")
                else:
                    self.status(pull, "failure", "Missing or stale plan; refresh or replan before approval")
            return
        pulls = self.linked_pulls(number)
        if not pulls and "stage:implementing" not in labels:
            if defer_assignment:
                # The separate admission lane serializes overlapping scopes
                # across Issues. Reviews and CI remain parallel.
                self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:ready-to-implement"])
                return
            self.assign(issue, approved)
        if not pulls:
            return
        if len(pulls) != 1:
            for entry in pulls:
                self.status(self.api.get(f'pulls/{entry["number"]}'), "failure", "Multiple PRs claim this Issue")
            raise Invalid("More than one open PR claims the approved Issue")
        pull = self.current_pull(pulls[0]["number"])
        if not eligible(pull, self.api.repository):
            self.finish_if_terminal(self.api.get(f"issues/{number}"), pull=pull)
            return
        try:
            self.process_pull(issue, pull, approved, events, preview, result)
        except ReconciliationWait as error:
            self.status(pull, "pending", str(error))
            print(f"E.C.H.O. Issue #{number} waiting: {error}")
        except EvidenceUnavailable as error:
            self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
            self.status(pull, "failure", str(error))
            print(f"E.C.H.O. Issue #{number} blocked: {error}")
        except Invalid as error:
            live = self.api.get(f'pulls/{pull["number"]}')
            if self.finish_if_terminal(self.api.get(f"issues/{number}"), pull=live) or not eligible(live, self.api.repository):
                return
            recoverable = isinstance(error, AgentFailure) and error.retryable
            self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:test" if recoverable else "stage:blocked"])
            reason = str(error) if isinstance(error, (AgentFailure, OperationBlocked)) else "Harness authorization or evidence rejected"
            self.status(pull, "pending" if recoverable else "failure", reason)
            if recoverable and error.category in TRANSIENT_AGENT_FAILURES:
                print(f"E.C.H.O. Issue #{number} waiting: {error}")
                return
            raise

    def human_review_requested(self, issue, approved, events):
        # Request routing, not merge authorization. It may precede exact plan approval.
        previous = next((entry["value"]["request"] for _, entry in events
                         if entry["kind"] == "human-review-ready" and entry["value"]["plan"] == approved["hash"]), None)
        if previous is not None:
            return previous
        for comment in self.comments(issue["number"]):
            user = comment.get("user") or {}
            if (comment["id"] > approved["plan_comment"] and user.get("type") == "User"
                    and comment.get("created_at") == comment.get("updated_at")
                    and (comment.get("body") or "").strip() == f"/echo request-human-review {approved['hash']}"
                    and self.can_operate(user.get("login"))):
                return comment["id"]
        return None

    def human_review_contributors(self, pull, events, comments):
        contributors = {(pull.get("user") or {}).get("login", "").casefold()}
        commits = list(self.api.pages(f'pulls/{pull["number"]}/commits', limit=300))
        if len(commits) >= 250 or (type(pull.get("commits")) is int and len(commits) != pull["commits"]):
            raise Invalid("Cannot establish the complete PR contributor list")
        for commit in commits:
            for field in ("author", "committer"):
                contributors.add((commit.get(field) or {}).get("login", "").casefold())
        owners = {item["id"]: (item.get("user") or {}).get("login", "").casefold() for item in comments}
        for _, entry in events:
            value = entry["value"]
            if value.get("pr") != pull["number"]:
                continue
            if entry["kind"] == "human-implementation":
                contributors.add(value["actor"].casefold())
            if entry["kind"] == "preview" and value.get("human_recovery_comment"):
                actor = owners.get(value["human_recovery_comment"])
                if not actor:
                    raise Invalid("Cannot identify a recorded human test contributor")
                contributors.add(actor)
        return contributors - {""}

    def human_review_reply(self, issue, pull, events, ready_id, packet, citations):
        comments = self.comments(issue["number"])
        previous = next((entry["value"] for _, entry in reversed(events)
                         if entry["kind"] == "human-specialist-review" and entry["value"]["key"] == packet["key"]), None)
        header = f"/echo human-review {packet['key']}"
        candidates = []
        for comment in reversed(comments):
            command, _, payload = (comment.get("body") or "").partition("\n")
            user = comment.get("user") or {}
            if (command.strip() == header and comment["id"] > ready_id and user.get("type") == "User"
                    and comment.get("created_at") == comment.get("updated_at") and self.can_operate(user.get("login"))):
                candidates.append((comment, payload, user["login"].casefold()))
        if not candidates or previous and candidates[0][0]["id"] < previous["comment"]:
            return None
        comment, payload, reviewer = candidates[0]
        if reviewer in self.human_review_contributors(pull, events, comments):
            raise Invalid("Human specialist review requires a reviewer independent of the PR contributors")
        fenced = re.fullmatch(r"\s*```json[ \t]*\r?\n(.*?)\r?\n```\s*", payload, re.S)
        if not fenced or len(payload.encode("utf-8")) > 24_000:
            raise Invalid("Human specialist review requires one bounded fenced JSON verdict")
        reply = object_json(fenced[1])
        require_fields(reply, ("verdict", "references", "evidence", "independent"), "Human specialist review")
        if reply["independent"] is not True:
            raise Invalid("The reviewer must attest they did not author the candidate changes")
        verdict = validate_verdict({k: reply[k] for k in ("verdict", "references", "evidence")}, VERDICTS, citations)
        decision = {**packet, "verdict": verdict, "reviewer": reviewer, "comment": comment["id"],
                    "ready_comment": ready_id, "references": reply["references"], "evidence": reply["evidence"],
                    "verdict_sha256": digest(reply)}
        if previous and previous["comment"] == comment["id"] and previous != decision:
            raise Invalid("Recorded human specialist review changed")
        return decision

    def human_specialist_review(self, issue, pull, approved, events, ci, material, review_key, request):
        # All ordinary scope, independent publication, coverage and green-CI gates
        # have already passed. Only the specialist judgement is substituted.
        if not ci["green"]:
            raise Invalid("Human specialist review requires green candidate CI")
        require_complete_green_ci(ci)
        data, _, _ = self.task_context("reviewer", approved, material)
        verification = data["verification_scope"]
        # Prior negative judgements are advisory history, not reused authorizations.
        # Include them even when a verification amendment preceded a policy refresh.
        history = [comment_id for comment_id, entry in events if entry["kind"] == "review"
                   and entry["value"].get("verdict") != "PASS"]
        # The candidate SHA is a transport identity; equivalent regenerated merge
        # commits share the same validated tree, parents and review evidence hash.
        packet = {"key": review_key, "pr": pull["number"], "plan": approved["hash"], "request": request,
                  "head": ci["head"], "base": ci["base"], "tree": ci["tree"],
                  "oracle": material["oracle"]["sha256"], "ci_evidence_sha256": review_evidence_hash(ci),
                  "context": data["context_manifest"], "ai_review_comments": history,
                  "verified_incremental_checks": [item["id"] for item in verification["incremental_checks"]],
                  "product_requirements_open": verification["product_requirements_open"]}
        existing = [(comment_id, entry["value"]) for comment_id, entry in events if entry["kind"] == "human-review-ready"
                    and entry["value"]["key"] == review_key]
        if not existing:
            packet["ci_observation"] = {"candidate": ci["sha"], "run": ci["id"], "attempt": ci["attempt"]}
            manifest_dir = os.environ.get("ECHO_MANIFESTS")
            if manifest_dir:
                folder = Path(manifest_dir)
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"human-review-{review_key}.json").write_text(canonical(data), encoding="utf-8")
            observations = ", ".join(f"#{item}" for item in history) or "none recorded"
            self.record(issue["number"], "human-review-ready", packet,
                        f"Human specialist review requested for `{review_key}`.\n\n"
                        f"Plan `{approved['hash']}`; HEAD `{ci['head']}`; base `{ci['base']}`; "
                        f"candidate `{ci['sha']}`; CI `{ci['id']}:{ci['attempt']}`; tree `{ci['tree']}`.\n\n"
                        f"Prior AI negative review comment IDs: {observations}. Review those findings against the "
                        f"current candidate, ground truth, CI and supplementary evidence. Context: run `{self.run_id}`. "
                        "Do not claim unexecuted product/platform verification.\n\n"
                        f"An independent write/admin collaborator must post `/echo human-review {review_key}` followed "
                        "by fenced JSON with verdict, references, evidence (reasoned assessment, including any residual "
                        "obligations), and independent: true. PASS, CHANGES_REQUESTED or INCONCLUSIVE. "
                        "References must be retrieved baseline paths. No author may review their own changes.")
            return None
        ready_id, stored = existing[-1]
        packet["ci_observation"] = stored["ci_observation"]
        if len(existing) != 1 or stored != packet:
            raise Invalid("Human specialist review request no longer matches authenticated evidence")
        decision = self.human_review_reply(issue, pull, events, ready_id, packet, data["citations"])
        if decision is not None and not any(entry["kind"] == "human-specialist-review" and entry["value"] == decision
                                            for _, entry in events):
            self.record(issue["number"], "human-specialist-review", decision,
                        f"Human specialist review — **{decision['verdict']}** for `{review_key}` "
                        f"by @{decision['reviewer']}.\n\n{decision['evidence']}")
        return decision

    def revalidate_human_review(self, issue, pull, approved, decision, material):
        self.check_approval_current(approved)
        events = self.records(issue["number"], self.comments(issue["number"]))
        packet = next((entry["value"] for comment_id, entry in events
                       if entry["kind"] == "human-review-ready" and comment_id == decision["ready_comment"]), None)
        if packet is None:
            raise ReconciliationWait("Human specialist review request is no longer available")
        data, _, _ = self.task_context("reviewer", approved, material)
        if self.human_review_reply(issue, pull, events, decision["ready_comment"], packet, data["citations"]) != decision:
            raise ReconciliationWait("Human specialist review decision changed or is no longer authorized")

    def process_pull(self, issue, pull, approved, events, preview, result):
        if self.refreshing_base(issue, pull, events):
            return
        if result is None:
            events = self.authorize_human_implementation(issue, pull, approved, events)
        human_implementation = self.human_implementation(pull, events)
        resume_key = digest(["scope-resume", pull["number"], approved["hash"]])
        resume = (not human_implementation and "extends" in approved and not any(
            entry["kind"] == "fix" and entry["value"]["key"] == resume_key
            and self.fix_request_time(pull["number"], resume_key, events)
            for _, entry in events
        ))
        sessions = self.cloud_ready(issue, pull, events, allow_terminal=resume)
        if sessions is None:
            self.status(pull, "pending", "Awaiting completion of Cloud Agent on this branch")
            return
        if any(label["name"] == "stage:implementing" for label in issue["labels"]):
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:test"])
        try:
            tree_sha, tree, changes, lineage, operations = self.scoped_files(pull, approved, events,
                                                                          empty_draft=(resume or bool(human_implementation)) and pull["draft"])
        except IndependentScopeViolation as error:
            if human_implementation:
                raise OperationBlocked("Restore independent tests to their signed blobs; submit changes through /echo recover-tests") from error
            self.recover_independent_scope(issue, pull, approved, events, error)
            return
        if human_implementation and not changes:
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:implementing"])
            self.status(pull, "pending", "Awaiting human implementation in the approved Draft")
            return
        if resume:
            self.repair_implementation(issue, pull, approved, resume_key, [], events)
            self.status(pull, "pending", "Awaiting implementation under the amended scope")
            return
        if pull["draft"] and pull["current_candidate"] and self.reconcile_publication(issue, pull, approved, operations, events):
            return
        ci = self.ci(pull)
        if ci is None:
            if pull.get("mergeable") is False and pull.get("mergeable_state") == "dirty":
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "failure", "Resolve PR merge conflicts before candidate CI")
                return
            self.status(pull, "pending", "Awaiting CI for current base and head")
            if pull["draft"]:
                self.update_base(issue, pull, approved, events)
            return
        key = candidate_key(pull, approved["hash"], approved["plan"]["snapshot"]["policy"], ci)
        verification = issue_verification(approved["plan"])
        expected = approved["plan"]["independent_scope"]
        for check in verification["incremental_checks"]:
            if "browser" in check and check["test"] in tree:
                fixture = self.api.file(tree, check["test"])
                if not fixture or object_json(fixture) != browser_fixture(check):
                    raise Invalid("Published browser fixture does not match the approved incremental check")
        paths = [entry["filename"] for entry in changes]
        technical = ci.get("technical", {})
        if not isinstance(technical, dict) or any(not isinstance(detail, dict) or not isinstance(detail.get("files"), list)
                or any(not isinstance(path, str) for path in detail["files"]) for detail in technical.values()):
            raise Invalid("Invalid technical diagnostic evidence")
        reported = {path for detail in technical.values() for path in detail["files"]}
        independent_targets = set(lineage)
        inherited = (set(expected) & reported & tree.keys()) - independent_targets
        if inherited:
            _, baseline = self.api.tree(ci["base"])
            independent_targets.update(path for path in inherited if tree[path].get("mode") == "100644"
                                       and tree[path]["sha"] == baseline.get(path, {}).get("sha"))
        scope = set(approved["plan"]["scope"])
        quality = quality_failures(ci, independent_targets if independent_targets else set(expected) & tree.keys(),
                                   implementation_paths={path for path in scope if tree.get(path, {}).get("mode") == "100644"})
        material = {"head": ci["head"], "base": ci["base"], "merge_candidate": ci["sha"],
                    "changes": changes, "check_exit_codes": ci["checks"], "test_results": ci["cases"]}
        if quality:
            material["technical_diagnostics"] = technical
        combined = quality if pull["draft"] and combined_test_failures(ci, quality, independent_targets) else []
        if quality and ci["green"]:
            raise Invalid("A successful CI run reports failed checks")
        if quality and not combined:
            if (pull["draft"] and all(item["kind"] == "TEST_DEFECT" and set(item["files"]) <= independent_targets for item in quality)
                    and all(case["status"] == "pass" for case in ci["cases"].values())):
                if result is not None:
                    material["oracle"] = self.frozen_oracle(issue, approved, events)
                    self.finish_repair(issue, pull, approved, events, tree, tree_sha, material, ci, key, result, quality)
                elif preview is not None:
                    if self.verify_amended_increment(issue, pull, approved, events, tree, ci, key, preview, quality):
                        return
                    if (not self.propose_test_repair(issue, pull, approved, events, tree, material, ci, key, preview, quality,
                                                     technical=True, recovery_only=True)
                            and not self.resume_test_audit(issue, pull, approved, events, tree, tree_sha, material, ci, key, preview, quality)
                            and not self.resume_ready_preview(issue, pull, approved, events, tree, tree_sha, material, ci, key,
                                                              technical=quality, preview=preview)):
                        self.propose_test_repair(issue, pull, approved, events, tree, material, ci, key, preview, quality, technical=True)
                else:
                    self.status(pull, "failure", "Technical test repair requires isolated replay")
                return
            if pull["draft"] and all(item["kind"] == "IMPLEMENTATION_DEFECT" for item in quality):
                if human_implementation:
                    raise OperationBlocked("Human implementation recovery active; correct the approved scope and rerun CI")
                if formatting_only(quality):
                    paths = {path for claim in quality for path in claim["files"]}
                    source = {path: self.api.file(tree, path) for path in paths}
                    files = normalize(ROOT, source, scope, independent=False)
                    if any(files[path] == source[path] for path in paths):
                        raise Invalid("Formatter did not address every attributed application file")
                    format_key = digest(["implementation-format", key, files])
                    self.publish(issue, pull, files, tree_sha, "implementation-format", events, format_key, approved, None)
                elif all(item["category"] == "FORMAT" for item in quality):
                    raise Invalid("No deterministic formatter for the attributed files")
                else:
                    self.repair_implementation(issue, pull, approved, key, quality, events, ci["id"])
            else:
                categories = ", ".join(sorted({item["category"] for item in quality}))
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "failure", f"CI requires action: {categories}")
            return
        if not ci["cases"]:
            raise Invalid("Candidate exposed no usable test evidence")
        new_test_paths = set(expected) - tree.keys()
        if not lineage and ci["green"] and new_test_paths:
            if not pull["draft"]:
                raise Invalid("Independent verification must be generated on an open Draft")
            absent = missing_issue_obligations(ci["cases"], verification["prescribed_cases"], verification["incremental_checks"])
            if absent and (self.current_preview(pull, approved, events, ci, key, {"coverage"})
                           or (preview is not None and self.human_test_payload(issue, approved, events, pull, ci))):
                return self.recover_coverage(issue, pull, approved, events, tree, tree_sha, lineage,
                                             material, ci, key, absent, preview, result)
            material["oracle"] = self.frozen_oracle(issue, approved, events)
            attempt = tester_attempt_key(pull["number"], ci["head"], "initial", material["oracle"])
            files = self.request_tests(issue, approved, tree, new_test_paths, {
                "mode": "initial", "oracle": material["oracle"], "head": ci["head"], "base": ci["base"],
                "merge_candidate": ci["sha"],
            }, events, attempt)
            if any(path in tree for path in files):
                raise Invalid("Initial generation may only create new independent files")
            self.publish(issue, pull, files, tree_sha, "initial", events, key, approved, material["oracle"]["sha256"])
            return
        if not ci["green"]:
            if not pull["draft"]:
                self.status(pull, "failure", "Return the PR to Draft for independent repair")
                return
            failures = {name: case for name, case in ci["cases"].items() if case["status"] != "pass"}
            material.pop("test_results")
            material["failed_executions"] = failures
            if combined:
                material["technical_findings"] = combined
            if result is not None:
                material["oracle"] = self.frozen_oracle(issue, approved, events)
                self.finish_repair(issue, pull, approved, events, tree, tree_sha, material, ci, key, result)
                return
            current_preview = self.current_preview(pull, approved, events, ci, key, {"repair"})
            diagnosis_key = current_preview["key"] if current_preview else key
            previous_id, decision = next(((comment_id, entry["value"]) for comment_id, entry in reversed(events)
                                          if entry["kind"] == "triage" and entry["value"]["key"] == diagnosis_key), (None, None))
            diagnosis_paths = set(lineage)
            inherited = {case["file"] for case in failures.values()
                         if case.get("file") in expected and case["file"] not in diagnosis_paths}
            if inherited:
                _, base_tree = self.api.tree(pull["base"]["sha"])
                diagnosis_paths.update(path for path in inherited if path in tree and
                                       tree[path]["sha"] == base_tree.get(path, {}).get("sha"))
            if decision is None:
                decision = self.confirm_triage(issue, pull, approved, events, ci, approved["comment"], None,
                                               diagnosis_paths, material)
            if decision is None:
                material["oracle"] = self.frozen_oracle(issue, approved, events, existing_only=True)
                print(f"For human triage on this candidate: /echo confirm-triage {key}")
                (route, claims), _, _ = self.validated_task(
                    issue, events, key, "triage", approved, {**material, "targets": sorted(diagnosis_paths)},
                    tree, [*paths, *diagnosis_paths], "triage",
                    lambda reply, data: decide(ci["cases"], reply, diagnosis_paths, data["citations"]),
                )
                decision = {"key": key, "route": route, "failures": claims}
                message = f"Defect triage — **{route}** for `{ci['head']}`."
                if route == "HUMAN_REVIEW" and all(item["kind"] == "INCONCLUSIVE" for item in claims):
                    message += (f"\n\nA maintainer can post `/echo confirm-triage {key}` followed by a fenced JSON object "
                                "with the evidenced Triage diagnoses for these exact failed executions.")
                self.record(issue["number"], "triage", decision, message)
            elif decision["route"] == "HUMAN_REVIEW":
                decision = self.confirm_triage(issue, pull, approved, events, ci, previous_id, decision,
                                               diagnosis_paths, material)
            if decision.get("confirmation") and not self.can_operate(decision["confirmation"]["actor"]):
                raise Invalid("Triage confirmation is no longer authorized")
            if combined and (decision["route"] != "TEST_REPAIR" or any(
                    claim["kind"] != "TEST_DEFECT" for claim in decision["failures"])):
                self.api.labels(pull["number"], REPAIRS)
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "failure", "Combined quality and assertion failures require confirmed test-only diagnosis")
                return
            if decision["route"] == "IMPLEMENTATION_REPAIR":
                self.repair_implementation(issue, pull, approved, key, decision["failures"], events, ci["id"])
                return
            if decision["route"] != "TEST_REPAIR":
                self.api.labels(pull["number"], REPAIRS)
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "failure", "Triage requires human review")
                return
            if preview is None:
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:test"])
                self.status(pull, "pending", "Awaiting an isolated replay for the independent repair")
                return
            targets = [claim for claim in decision["failures"] if claim["kind"] == "TEST_DEFECT"] + combined
            material["oracle"] = material.get("oracle") or self.frozen_oracle(issue, approved, events)
            if self.propose_test_repair(issue, pull, approved, events, tree, material, ci, key, preview, targets,
                                        recovery_only=True):
                return
            if (not self.resume_test_audit(issue, pull, approved, events, tree, tree_sha, material, ci, key, preview, targets,
                                           technical=False)
                    and not self.resume_ready_preview(issue, pull, approved, events, tree, tree_sha, material, ci, key, preview=preview)):
                self.propose_test_repair(issue, pull, approved, events, tree, material, ci, key, preview, targets)
            return
        guard_product_claims(ci["cases"], approved["plan"])
        absent = missing_issue_obligations(ci["cases"], verification["prescribed_cases"], verification["incremental_checks"])
        if absent:
            return self.recover_coverage(issue, pull, approved, events, tree, tree_sha, lineage,
                                         material, ci, key, absent, preview, result)
        if not lineage:
            raise Invalid("Initial independent verification requires an approved test publication")
        if not self.branch_covers_base(pull):
            self.status(pull, "pending", "Update the PR branch to the current main before merge authorization")
            if pull["draft"]:
                self.update_base(issue, pull, approved, events)
            return
        self.check_approval_current(approved)
        self.require_cloud_idle(issue, pull, events, reviewed_ci=ci)
        material["oracle"] = self.frozen_oracle(issue, approved, events)
        evidence_hash = review_evidence_hash(ci)
        review_key = digest(["review", pull["number"], approved["hash"], approved["plan"]["snapshot"]["policy"],
                             material["oracle"]["sha256"], evidence_hash])
        prior = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "review"
                      and entry["value"].get("plan") == approved["hash"]
                      and all(entry["value"].get(key) == ci[key] for key in ("head", "base", "tree"))), None)
        human_request = self.human_review_requested(issue, approved, events)
        human_decision = None
        new_review = human_request is None and (prior is None or prior["key"] != review_key)
        if human_request is not None:
            if not self.human_replay_idle(pull, events):
                raise ReconciliationWait("Awaiting completion of independent replay before human specialist review")
            human_decision = self.human_specialist_review(issue, pull, approved, events, ci, material, review_key, human_request)
            if human_decision is None:
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "pending", "Awaiting independent human specialist review")
                return
            prior = human_decision
        elif new_review:
            self.status(pull, "pending", "Specialist review required for current CI evidence")
            verdict, reply, data = self.verdict_task(issue, events, review_key, "reviewer", approved, material, tree,
                                                      [*paths, *(item["test"] for item in verification["incremental_checks"])])
            prior = {"key": review_key, "verdict": verdict, "head": ci["head"], "base": ci["base"],
                     "candidate": ci["sha"], "tree": ci["tree"], "ci": ci["id"], "plan": approved["hash"],
                     "ci_attempt": ci["attempt"], "ci_evidence_sha256": evidence_hash,
                     "context": data["context_manifest"], "references": reply["references"],
                     "verified_incremental_checks": [item["id"] for item in verification["incremental_checks"]],
                     "product_requirements_open": verification["product_requirements_open"]}
        live = self.current_pull(pull["number"])
        self.check_approval_current(approved)
        if not matches_ci(live, ci) or linked(live) != issue["number"]:
            raise Invalid("Merge candidate changed during review")
        self.require_cloud_idle(issue, live, events, reviewed_ci=ci)
        if new_review:
            self.record(issue["number"], "review", prior,
                        f"Specialist review — **{verdict}** for `{ci['sha']}`\n\n{reply['evidence']}")
        latest = self.ci(live)
        if latest is None or review_evidence_hash(latest) != evidence_hash:
            self.status(live, "pending", "Awaiting review of current CI evidence")
            return
        if prior["verdict"] != "PASS":
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
            self.status(live, "failure", "Specialist review requires action")
            return
        if live["draft"]:
            self.api.ready(live)
            live = self.current_pull(pull["number"])
            if (not eligible(live, self.api.repository) or linked(live) != issue["number"]
                    or live["head"]["sha"] != ci["head"] or live["base"]["sha"] != ci["base"]):
                raise Invalid("Merge candidate changed while marking the PR ready")
            if not live["current_candidate"] or live["draft"]:
                self.status(live, "pending", "Awaiting GitHub to mark the pull request ready for review")
                return
            if not matches_ci(live, ci):
                raise Invalid("Merge candidate changed while marking the PR ready")
        self.api.labels(live["number"], REPAIRS, ["stage:test", "stage:review"])
        self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:review"])
        if human_decision is not None:
            self.status(live, "success", "Current merge candidate CI, traceability and human specialist review verified",
                        ci=ci, authorization=digest([review_key, human_decision["comment"], human_decision["verdict_sha256"]]),
                        revalidate=lambda: self.revalidate_human_review(issue, live, approved, human_decision, material))
        else:
            self.status(live, "success", "Current merge candidate CI, traceability and specialist review verified",
                        ci=ci, authorization=review_key, revalidate=lambda: self.check_approval_current(approved))

    def recover_coverage(self, issue, pull, approved, events, tree, tree_sha, lineage, material, ci, key,
                         absent, preview, result):
        missing = ", ".join(absent)
        if not pull["draft"] or preview is None and result is None:
            self.status(pull, "failure", "Missing required verification; recovery requires a Draft and isolated CI")
            raise Invalid("Missing passing test IDs: " + missing)
        self.require_cloud_idle(issue, pull, events)
        if result is not None:
            self.finish_coverage(issue, pull, approved, events, tree, tree_sha, material, ci, key, absent, result)
            return
        human = self.human_test_payload(issue, approved, events, pull, ci)
        if not human and self.resume_ready_preview(issue, pull, approved, events, tree, tree_sha, material, ci, key,
                                                   absent=absent, preview=preview):
            return
        attempts = [entry["value"]["head"] for _, entry in events if self.charges_test_preview(entry, pull["number"])]
        head = pull["head"]["sha"]
        receipt = self.current_preview(pull, approved, events, ci, key, {"coverage"})
        if not human and (len(attempts) >= LIMITS["independent"] or (head in attempts and receipt is None)
                          or (receipt and receipt.get("human_recovery_comment"))):
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
            self.status(pull, "failure", "Coverage replay requires a current proposal and an available slot")
            return
        scoped_tests = {path for path in approved["plan"]["independent_scope"]
                        if path.endswith((".java", ".ts", ".tsx", ".js", ".jsx")) or browser_fixture_path(path) or media_test_path(path)}
        allowed = {path for path in scoped_tests if path in lineage or path not in tree}
        if inherited := scoped_tests - allowed:
            _, base_files = self.api.tree(pull["base"]["sha"])
            allowed.update(path for path in inherited if tree[path].get("mode") == "100644"
                           and base_files.get(path, {}).get("mode") == "100644"
                           and tree[path]["sha"] == base_files[path]["sha"])
        if not allowed:
            raise Invalid("Missing passing test IDs: " + missing + "; no approved independent test path can be extended")
        oracle = self.frozen_oracle(issue, approved, events)
        task = {"mode": "coverage", "oracle": oracle, "missing": absent, "head": head,
                "base": ci["base"], "merge_candidate": ci["sha"], "targets": sorted(allowed)}
        feedback = None
        if human:
            data, authorization = human
            files = self.format_tests(data["files"], allowed)
        elif receipt is None:
            attempt = tester_attempt_key(pull["number"], head, "coverage", oracle)
            files = self.request_tests(issue, approved, tree, allowed, task, events, attempt)
        else:
            if self.replay_outcome(issue["number"], receipt) != "failure":
                raise OperationBlocked("Coverage replay needs a verified result before continuation")
            self.check_repair_candidate(issue, pull, approved, ci, events)
            previous, after = self.previous_replay(issue, receipt)
            self.check_repair_evidence(receipt, approved, ci, oracle["sha256"], receipt["key"], previous, after,
                                       False, receipt["run"], receipt["attempt"])
            files = self.test_files(previous["files"], allowed)
            remaining = replay_test_defects(ci, after, files)
            if (not remaining or previous["targets"] != absent or previous.get("replay_feedback")
                    or self.coverage_results(approved, ci, after, previous, absent)[1]):
                raise OperationBlocked("Coverage replay did not provide complete passing obligations and owned diagnostics")
            files, feedback = self.repair_replay_files(issue, approved, events, tree, task, receipt, after, files, remaining)
        if sum(coverage_additions(self.api.file(tree, path) or "", body) for path, body in files.items()) > COVERAGE_ADDITION_LIMIT:
            raise Invalid(f"Coverage additions exceed {COVERAGE_ADDITION_LIMIT} lines")
        proposal = {"kind": "coverage", "key": key, "files": files, "tested": ci["sha"], "base": ci["base"], "head": ci["head"],
                    "targets": absent, "new_files": sorted(set(files) - tree.keys()), "oracle": oracle["sha256"]}
        if feedback:
            proposal["replay_feedback"] = feedback
        if human:
            proposal["human_recovery"] = authorization
        self.check_repair_candidate(issue, pull, approved, ci, events, recheck_ci=True)
        self.submit_test_preview(issue, pull, approved, ci, preview, proposal)

    def finish_coverage(self, issue, pull, approved, events, tree, tree_sha, material, ci, key, absent, result):
        proposal = object_json((result / "proposal.json").read_text(encoding="utf-8"))
        after = object_json((result / "evidence.json").read_text(encoding="utf-8"))
        self.audit_coverage(issue, pull, approved, events, tree, tree_sha, material, ci, key, absent,
                            proposal, after, self.run_id, os.environ.get("GITHUB_RUN_ATTEMPT"))

    def audit_coverage(self, issue, pull, approved, events, tree, tree_sha, material, ci, key, absent, proposal, after,
                       run, attempt):
        receipt = next((entry["value"] for _, entry in events if entry["kind"] == "preview"
                        and entry["value"].get("kind") == "coverage" and entry["value"]["pr"] == pull["number"]
                        and entry["value"]["run"] == run and entry["value"]["attempt"] == attempt
                        and self.matches_preview(entry["value"], pull, approved, ci, key)), None)
        oracle = self.frozen_oracle(issue, approved, events)
        self.check_repair_evidence(receipt, approved, ci, oracle["sha256"], receipt["key"] if receipt else key,
                                   proposal, after, False, run, attempt)
        if proposal["targets"] != absent:
            raise Invalid("Coverage replay differs from the missing obligations")
        changed = proposal["files"]
        outcome = self.replay_outcome(issue["number"], receipt)
        if outcome == "failure":
            attempts = sum(self.charges_test_preview(entry, pull["number"]) for _, entry in events)
            if (not receipt.get("human_recovery_comment") and attempts < LIMITS["independent"] and not proposal.get("replay_feedback")
                    and replay_test_defects(ci, after, changed)
                    and not self.coverage_results(approved, ci, after, proposal, absent)[1]):
                self.replay_pending(issue, pull)
                return
            raise OperationBlocked("Coverage replay failed the required checks")
        if outcome != "success" or after.get("green") is not True or quality_failures(after):
            raise Invalid("Coverage replay is stale, unauthenticated or not fully green")
        resolved, missing = self.coverage_results(approved, ci, after, proposal, absent)
        verdict = self.audit_verdict(issue, approved, events, tree, ci, after, proposal, {**material, "oracle": oracle},
                                     resolved, None, missing)
        if verdict != "PASS":
            self.api.labels(pull["number"], REPAIRS)
            raise OperationBlocked("Coverage additions did not preserve the approved oracle")
        self.check_preview_ci_current(pull, receipt)
        self.publish(issue, pull, changed, tree_sha, "coverage", events, receipt["key"], approved, oracle["sha256"])

    @staticmethod
    def coverage_results(approved, ci, after, proposal, absent):
        verification = issue_verification(approved["plan"])
        guard_product_claims(after["cases"], approved["plan"])
        resolved = coverage_progress(ci["cases"], after["cases"], absent, proposal["files"], verification["incremental_checks"])
        missing = missing_issue_obligations(after["cases"], verification["prescribed_cases"], verification["incremental_checks"])
        return resolved, missing

    @staticmethod
    def matches_preview(receipt, pull, approved, ci, key):
        if receipt.get("pr") != pull["number"] or receipt.get("head") != ci["head"]:
            return False
        if "baseline_evidence_sha256" not in receipt:
            return receipt["key"] == key
        return (receipt["plan"] == approved["hash"]
                and receipt["baseline_evidence_sha256"] == replay_baseline_hash(ci))

    def current_preview(self, pull, approved, events, ci, key, kinds):
        return next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "preview"
                     and entry["value"].get("kind", "repair") in kinds
                     and self.matches_preview(entry["value"], pull, approved, ci, key)), None)

    def check_preview_ci_current(self, pull, receipt):
        expected = receipt.get("baseline_evidence_sha256")
        if expected is not None:
            latest = self.ci(self.current_pull(pull["number"]))
            if latest is None or replay_baseline_hash(latest) != expected:
                raise ReconciliationWait("Candidate CI changed during the independent audit; evaluate current evidence")

    def replay_outcome(self, number, receipt):
        return self.replay_job_outcome(number, receipt, "preview", PREVIEW_STEP)

    def resume_ready_preview(self, issue, pull, approved, events, tree, tree_sha, material, ci, key, *,
                             technical=None, absent=None, receipt=None, preview=None):
        kinds = {"coverage"} if absent is not None else {"repair", "verification"}
        if receipt is None:
            receipt = self.current_preview(pull, approved, events, ci, key, kinds)
        if not receipt or not self.matches_preview(receipt, pull, approved, ci, key):
            return False
        run, attempt = receipt["run"], receipt["attempt"]
        if not self.trusted_run(run) or not re.fullmatch(r"[1-9]\d{0,3}", str(attempt)):
            raise Invalid("Untrusted replay run")
        previous = self.api.get(f"actions/runs/{run}/attempts/{attempt}")
        if previous.get("id") != run or str(previous.get("run_attempt")) != str(attempt):
            raise Invalid("Replay workflow attempt could not be authenticated")
        if previous["status"] != "completed":
            self.status(pull, "pending", f"Awaiting isolated replay or audit ({run}:{attempt})")
            return True
        number = issue["number"]
        outcome = self.replay_outcome(number, receipt)
        if preview is not None and outcome in {None, "skipped", "failure"}:
            if self.restart_interrupted_preview(issue, pull, approved, events, ci, preview, receipt):
                return True
        if outcome != "success":
            return False
        audits = [entry["value"] for _, entry in events if entry["kind"] == "audit"
                  and entry["value"].get("proposal") == receipt["proposal"]]
        if any(audit["verdict"] != "PASS" for audit in audits):
            self.api.labels(number, PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
            self.status(pull, "failure", "Independent audit requires changes")
            return True
        paused = None
        if not audits and not receipt.get("human_reviewer"):
            audit_outcome = self.replay_job_outcome(number, receipt, "publish", AUDIT_STEP)
            if audit_outcome == "success":
                # The publish step can succeed while the controller waits for a transient failure.
                paused = next((entry["value"]["replay"] for _, entry in reversed(events)
                               if entry["kind"] == "audit-wait" and entry["value"]["proposal"] == receipt["proposal"]
                               and (str(entry["value"]["replay"]["run"]), str(entry["value"]["replay"]["attempt"]))
                               == (str(run), str(attempt))), None)
            if audit_outcome not in {None, "cancelled"} and paused is None:
                return False
            attempts = agent_attempt_count(events, receipt["proposal"], "test-repair-auditor")
            if attempts >= AGENT_ATTEMPT_LIMIT:
                raise OperationBlocked("Independent audit retry limit reached for this verified replay")
        self.check_repair_candidate(issue, pull, approved, ci, events)
        proposal, after = self.load_artifact_members(run, f"echo-result-{number}-{attempt}",
                                                     ("proposal.json", "evidence.json"))
        if paused is not None and digest(after) != paused["evidence_sha256"]:
            raise Invalid("Replay evidence changed while the independent audit was pending")
        if absent is not None:
            self.audit_coverage(issue, pull, approved, events, tree, tree_sha, material, ci, key, absent,
                                proposal, after, run, attempt)
        else:
            oracle = self.frozen_oracle(issue, approved, events)
            self.audit_repair(issue, pull, approved, events, tree, tree_sha, {**material, "oracle": oracle},
                              ci, key, proposal, after, technical, run, attempt)
        return True

    def restart_interrupted_preview(self, issue, pull, approved, events, ci, preview, receipt):
        # Only a skipped replay or a confirmed loss during upload qualifies for a transport restart.
        number, run, attempt = issue["number"], receipt["run"], receipt["attempt"]
        restart_of = {"run": run, "attempt": attempt}
        restarted = receipt.get("restart_of") or any(entry["kind"] == "preview"
                and entry["value"].get("pr") == receipt["pr"] and entry["value"].get("restart_of") == restart_of
                for _, entry in events)
        jobs = [job for job in self.api.pages(f"actions/runs/{run}/attempts/{attempt}/jobs", "jobs", limit=1000)
                if job["name"] == f"preview ({number})"]
        upload_failed = False
        if jobs:
            if len(jobs) != 1:
                return False
            job = jobs[0]
            executed = [step["conclusion"] for step in job["steps"] if step["name"] == PREVIEW_STEP]
            if executed != ["skipped"]:
                uploaded = [step["conclusion"] for step in job["steps"] if step["name"] == PREVIEW_UPLOAD_STEP]
                upload_failed = (job["conclusion"] == "failure" and executed in (["success"], ["failure"])
                                 and uploaded == ["failure"])
                if not upload_failed:
                    return False
                if any(item["name"] == f"echo-result-{number}-{attempt}"
                       for item in self.api.pages(f"actions/runs/{run}/artifacts", "artifacts")):
                    raise Invalid("Replay upload failed despite a recorded result artifact; verify its provenance")
        if restarted:
            if upload_failed:
                raise OperationBlocked("Replay evidence upload failed after the one permitted transport restart")
            return False
        proposal = self.load_artifact(run, f"echo-proposal-{number}-{attempt}", "proposal.json")
        if (digest(proposal) != receipt["proposal"] or proposal["key"] != receipt["key"]
                or proposal["oracle"] != receipt["oracle"]
                or (proposal["tested"], proposal["head"], proposal["base"]) != (ci["sha"], ci["head"], ci["base"])
                or receipt.get("plan", approved["hash"]) != approved["hash"]):
            raise Invalid("Interrupted replay proposal no longer matches the approved candidate")
        self.test_files(proposal["files"], approved["plan"]["independent_scope"])
        self.check_repair_candidate(issue, pull, approved, ci, events)
        self.submit_test_preview(issue, pull, approved, ci, preview, proposal, restart_of=restart_of)
        return True

    def replay_job_outcome(self, number, receipt, job_name, step_name):
        run, attempt = receipt["run"], receipt["attempt"]
        if not self.trusted_run(run) or not re.fullmatch(r"[1-9]\d{0,3}", str(attempt)):
            raise Invalid("Untrusted replay run")
        jobs = [job for job in self.api.pages(f"actions/runs/{run}/attempts/{attempt}/jobs", "jobs", limit=1000)
                if job["name"] == f"{job_name} ({number})"]
        if len(jobs) == 1:
            steps = [step for step in jobs[0]["steps"] if step["name"] == step_name]
            if len(steps) == 1 and steps[0]["conclusion"] == jobs[0]["conclusion"]:
                return steps[0]["conclusion"]
        return None

    def human_replay_idle(self, pull, events):
        # Control and publish jobs are serialized, but the unprivileged preview job is not.
        receipts = [entry["value"] for _, entry in reversed(events)
                    if entry["kind"] == "preview" and entry["value"]["pr"] == pull["number"]]
        settled = {entry["value"]["proposal"] for _, entry in events
                   if entry["kind"] in {"replay-rejection", "audit"}}
        for index, receipt in enumerate(receipts):
            # Older signed rejections/verdicts were serialized in the publish lane.
            # Do not require archived workflow jobs forever once a later replay exists.
            if index and receipt["proposal"] in settled:
                continue
            run, attempt = receipt["run"], receipt["attempt"]
            if not self.trusted_run(run) or not re.fullmatch(r"[1-9]\d{0,3}", str(attempt)):
                raise Invalid("Untrusted independent replay")
            previous = self.api.get(f"actions/runs/{run}/attempts/{attempt}")
            if previous.get("id") != run or str(previous.get("run_attempt")) != str(attempt):
                raise Invalid("Replay workflow attempt could not be authenticated")
            if previous["status"] != "completed":
                return False
        return True

    def human_test_payload(self, issue, approved, events, pull, ci, receipt=None):
        # The newest signed preview is the recovery boundary; an old comment cannot
        # authorize a new replay, even after a refresh or an interrupted run.
        latest_id = max((comment_id for comment_id, entry in events if entry["kind"] == "preview"
                         and entry["value"]["pr"] == pull["number"]), default=0)
        consumed = {entry["value"].get("human_recovery_comment") for _, entry in events
                    if entry["kind"] == "preview" and entry["value"]["pr"] == pull["number"]}
        for comment in sorted(self.comments(issue["number"]), key=lambda item: item["id"], reverse=True):
            body = comment.get("body") or ""
            user = comment.get("user") or {}
            header, _, payload = body.partition("\n")
            match = (RECOVER_TESTS if receipt else RECOVER_CURRENT_TESTS).fullmatch(header.strip())
            expected = (approved["hash"], ci["head"], str(receipt["run"]), str(receipt["attempt"])) if receipt else (approved["hash"], ci["head"])
            if (not match or match.groups() != expected
                    or comment["id"] <= max(approved["comment"], latest_id) or comment["id"] in consumed
                    or not self.can_operate(user.get("login"))
                    or user.get("type") != "User" or comment.get("created_at") != comment.get("updated_at")):
                continue
            if len(payload.encode("utf-8")) > 62_000:
                raise Invalid("Test recovery payload exceeds the comment limit")
            payload = re.fullmatch(r"\s*```json\s*\n(.*?)\n```\s*", payload, re.S)
            if not payload:
                raise Invalid("Test recovery requires a fenced JSON payload")
            data = object_json(payload[1])
            if set(data) not in (({"files"}, {"files", "previous_proposal"}) if receipt else ({"files"},)):
                raise Invalid("Test recovery requires files and may include the exact previous_proposal only for a prior replay")
            if not self.human_replay_idle(pull, events):
                raise ReconciliationWait("Wait for the active independent replay before submitting a human repair")
            return data, {"comment": comment["id"], "actor": user["login"]}
        return None

    def recover_test_files(self, issue, approved, events, pull, receipt, ci, tree, allowed, oracle, *, semantic_targets=None):
        request = self.human_test_payload(issue, approved, events, pull, ci, receipt)
        if request is None:
            return None
        data, actor = request
        outcome = self.replay_outcome(issue["number"], receipt)
        rejected = None
        if outcome == "success":
            rejected = next((item["value"] for _, item in reversed(events) if item["kind"] == "audit"
                             and item["value"]["proposal"] == receipt["proposal"]
                             and item["value"]["verdict"] in {"CHANGES_REQUESTED", "INCONCLUSIVE"}), None)
        if outcome != "failure" and rejected is None:
            if semantic_targets is not None:
                return None
            raise Invalid("Test recovery requires a failed isolated replay of the exact prior proposal")
        previous = data.get("previous_proposal")
        if "previous_proposal" not in data:
            previous = self.load_artifact(receipt["run"], f"echo-proposal-{issue['number']}-{receipt['attempt']}",
                                          "proposal.json")
        self.check_previous_test_patch(previous, receipt, ci, tree, allowed, oracle, events,
                                       technical=semantic_targets is None)
        if semantic_targets is not None and previous["targets"] != semantic_targets:
            raise Invalid("Recovery targets differ from the current attributed failures")
        if rejected is not None:
            replay = rejected.get("replay", {})
            if (rejected.get("plan") != receipt.get("plan") or rejected.get("oracle") != receipt["oracle"]
                    or (str(replay.get("run")), str(replay.get("attempt")), replay.get("candidate"))
                    != (str(receipt["run"]), str(receipt["attempt"]), previous["tested"])):
                raise Invalid("Rejected audit does not match the signed repair and replay")

        files = self.format_tests(data["files"], allowed)
        if files == previous["files"]:
            raise Invalid("Recovery must change the rejected patch")
        rejection = next((entry["value"]["diagnostics"] for _, entry in reversed(events)
                          if entry["kind"] == "replay-rejection" and entry["value"]["proposal"] == receipt["proposal"]), [])
        if rejected is not None:
            rejection = [f"Earlier independent audit: {rejected['verdict']}"]
        authorization = {**actor, "prior_run": receipt["run"],
                         "prior_attempt": receipt["attempt"], "prior_proposal": receipt["proposal"],
                         "diagnostics": rejection}
        return files, authorization

    def check_previous_test_patch(self, previous, receipt, ci, tree, allowed, oracle, events, *, technical=True):
        if (not isinstance(previous, dict) or digest(previous) != receipt["proposal"]
                or previous.get("key") != receipt["key"] or previous.get("head") != receipt["head"]
                or previous.get("technical") is not technical or not isinstance(previous.get("files"), dict)
                or not previous["files"] or not set(previous["files"]) <= allowed
                or technical and set(previous["files"]) != allowed):
            kind = "technical" if technical else "semantic"
            raise Invalid(f"Previous proposal does not match the signed {kind} repair and its attributed files")
        if previous["oracle"] != oracle["sha256"] and not any(
                entry["kind"] == "test-oracles" and entry["value"]["oracle"] ==
                {"sha256": previous["oracle"], "oracles": oracle["oracles"]}
                for _, entry in events):
            raise Invalid("Recovery would change the frozen oracle")
        if receipt["head"] != ci["head"]:
            comparison = self.api.get(f"compare/{receipt['head']}...{ci['head']}")
            if comparison["status"] != "ahead" or comparison["merge_base_commit"]["sha"] != receipt["head"]:
                raise Invalid("Recovery head does not descend from the rejected replay head")
            _, old_tree = self.api.tree(receipt["head"])
            if any(old_tree.get(path, {}).get("sha") != tree[path]["sha"] for path in allowed):
                raise Invalid("A test to recover changed after the rejected replay")

    @staticmethod
    def charges_test_preview(entry, number):
        return (entry["kind"] == "preview" and entry["value"]["pr"] == number
                and not entry["value"].get("audit_retry_of") and not entry["value"].get("restart_of")
                and not entry["value"].get("human_recovery_comment")
                and entry["value"].get("kind") != "verification")

    def verify_amended_increment(self, issue, pull, approved, events, tree, ci, key, preview, targets):
        plan = approved["plan"]
        previous_plan = plan.get("verification_amendment")
        if not previous_plan:
            return False
        number = issue["number"]
        latest = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "preview"
                       and entry["value"]["pr"] == pull["number"]), None)
        if not latest or latest.get("kind", "repair") != "repair" or latest.get("plan") != previous_plan:
            return False
        for comment in reversed(self.comments(number)):
            match = VERIFY_INCREMENT.fullmatch((comment.get("body") or "").strip())
            actor = comment.get("user") or {}
            if (match and match.groups() == (approved["hash"], ci["head"], str(latest["run"]), str(latest["attempt"]))
                    and comment["id"] > approved["comment"] and comment.get("created_at") == comment.get("updated_at")
                    and actor.get("type") == "User" and self.can_operate(actor.get("login"))):
                break
        else:
            return False
        if not any(record["kind"] == "audit" and record["value"].get("proposal") == latest["proposal"]
                   and record["value"]["verdict"] == "CHANGES_REQUESTED" for _, record in events):
            raise Invalid("Amended verification requires the recorded negative audit of the earlier proposal")
        if self.replay_outcome(number, latest) != "success":
            raise Invalid("Amended verification requires a previously executed passing replay")
        previous, after = self.load_artifact_members(latest["run"], f"echo-result-{number}-{latest['attempt']}",
                                                     ("proposal.json", "evidence.json"))
        if (after.get("schema") != 1 or after.get("green") is not True or quality_failures(after)
                or (after.get("sha"), after.get("head"), after.get("base")) != (previous["tested"], previous["head"], previous["base"])
                or (str(after.get("run_id")), str(after.get("attempt"))) != (str(latest["run"]), latest["attempt"])):
            raise Invalid("Earlier verification artifact does not match the signed replay")
        oracle = self.frozen_oracle(issue, approved, events)
        attributed = {path for target in targets for path in target["files"]}
        self.check_previous_test_patch(previous, latest, ci, tree, attributed, oracle, events)
        prior = next(entry["value"]["plan"] for _, entry in events if entry["kind"] == "approval"
                     and entry["value"]["hash"] == previous_plan)
        fixtures = {item["test"]: canonical(browser_fixture(item)) + "\n" for item in plan["incremental_checks"]
                    if "browser" in item and item["test"] not in tree and item["test"] not in prior["independent_scope"]}
        if not fixtures:
            raise Invalid("Amended verification requires new approved browser measurements")
        files = self.test_files({**previous["files"], **fixtures}, set(plan["independent_scope"]))
        self.check_dependencies(issue, approved)
        self.check_repair_candidate(issue, pull, approved, ci, events)
        proposal = {"kind": "verification", "key": key, "head": ci["head"], "base": ci["base"], "tested": ci["sha"],
                    "files": files, "new_files": sorted(fixtures), "oracle": oracle["sha256"], "technical": True,
                    "targets": sorted(item["id"] for item in targets),
                    "verification_revision": {"prior_proposal": latest["proposal"], "actor": actor["login"], "comment": comment["id"]}}
        self.submit_test_preview(issue, pull, approved, ci, preview, proposal)
        return True

    def resume_test_audit(self, issue, pull, approved, events, tree, tree_sha, material, ci, key, preview, targets,
                          *, technical=True):
        latest_id, latest = next(((comment_id, entry["value"]) for comment_id, entry in reversed(events)
                                  if entry["kind"] == "preview" and entry["value"]["pr"] == pull["number"]), (None, None))
        if latest is None or latest.get("kind", "repair") != "repair":
            return False
        if latest.get("human_reviewer"):
            self.resume_human_audit(issue, pull, approved, events, tree, tree_sha, material, ci, key, targets, latest, preview,
                                    technical=technical)
            return True
        number = issue["number"]
        comments = self.comments(number)
        for comment in reversed(comments):
            command = (comment.get("body") or "").strip()
            human = AUDIT_HUMAN_REPLAY.fullmatch(command)
            correction = AUDIT_CONTRACT_REPLAY.fullmatch(command)
            match = human or correction or AUDIT_REPLAY.fullmatch(command)
            user = comment.get("user") or {}
            if (match and match.groups()[:4] == (approved["hash"], ci["head"], str(latest["run"]), str(latest["attempt"]))
                    and comment["id"] > approved["comment"] and comment.get("created_at") == comment.get("updated_at")
                    and user.get("type") == "User" and self.can_operate(user.get("login"))):
                break
        else:
            return False
        if correction and not technical:
            raise Invalid("Legacy contract recovery requires attributed technical checks")
        if not self.human_replay_idle(pull, events):
            raise ReconciliationWait("Wait for the current replay and audit to finish")
        legacy_retry = bool(latest.get("audit_retry_of"))
        if legacy_retry and not human and (correction or not self.can_resume_legacy_audit(latest, approved, events)):
            raise Invalid("The audit retry is exhausted for this repair and response contract")
        audits = [(comment_id, entry) for comment_id, entry in events if entry["kind"] == "audit"
                  and entry["value"].get("proposal") == latest["proposal"]]
        if (audits and not correction) or any(
               (not human and entry["kind"] == "audit-retry" and entry["value"]["proposal"] == latest["proposal"])
               or (entry["kind"] == "preview" and entry["value"].get("audit_retry_of") == latest["proposal"])
               or (entry["kind"] == "publication" and entry["value"]["key"] == latest["key"]
                   and entry["value"]["pr"] == pull["number"])
               for _, entry in events):
            raise Invalid("The signed replay already has an audit, publication or audit retry")
        if (self.replay_outcome(number, latest) != "success"
                or self.replay_job_outcome(number, latest, "publish", AUDIT_STEP) != "failure"):
            raise Invalid("Audit retry requires a successful replay and a failed audit job of that exact attempt")
        proposal, after = self.load_artifact_members(latest["run"], f"echo-result-{number}-{latest['attempt']}",
                                                     ("proposal.json", "evidence.json"))
        if (after.get("schema") != 1 or after.get("green") is not True or quality_failures(after)
                or (after.get("sha"), after.get("head"), after.get("base")) != (proposal["tested"], proposal["head"], proposal["base"])
                or (str(after.get("run_id")), str(after.get("attempt"))) != (str(latest["run"]), latest["attempt"])):
            raise Invalid("Prior audit retry evidence is not a green replay of the signed proposal")
        oracle = self.frozen_oracle(issue, approved, events)
        allowed = {path for target in targets for path in target["files"]}
        self.check_previous_test_patch(proposal, latest, ci, tree, allowed, oracle, events, technical=technical)
        if proposal["targets"] != sorted(item["id"] for item in targets):
            raise Invalid("Audit recovery requires the same attributed failures")
        self.test_files(proposal["files"], allowed)
        self.check_repair_candidate(issue, pull, approved, ci, events)
        authorization = {"comment": comment["id"], "actor": user["login"], "proposal": latest["proposal"]}
        if human:
            if audits or proposal["targets"] != sorted(item["id"] for item in targets):
                raise Invalid("Human escalation requires a missing audit and the same attributed failures")
            authorization.update(self.authorize_human_audit(pull, approved, events, latest_id, latest, proposal,
                                                            user["login"], human[5]))
        elif correction:
            audit_id, original_run, original_attempt = map(int, correction.groups()[4:])
            if proposal["targets"] != sorted(item["id"] for item in targets):
                raise Invalid("Contract recovery requires the same attributed technical checks")
            authorization["contract_correction"] = self.verify_legacy_audit_contradiction(
                comments=comments, events=events, audits=audits, receipt=latest, approved=approved, proposal=proposal,
                after=after, audit_id=audit_id, original_run=original_run, original_attempt=original_attempt)
        if legacy_retry or correction or human:
            authorization["contract_version"] = AUDIT_CONTRACT_VERSION
        if (not (legacy_retry or correction or human) and latest["key"] == key and (proposal["tested"], proposal["base"], proposal["head"]) == (ci["sha"], ci["base"], ci["head"])
                and proposal["oracle"] == oracle["sha256"]):
            self.record(number, "audit-retry", authorization, f"Retrying the audit of signed replay `{latest['proposal']}`.")
            self.audit_repair(issue, pull, approved, events, tree, tree_sha, {**material, "oracle": oracle},
                              ci, key, proposal, after, targets if technical else None, latest["run"], latest["attempt"])
        else:
            proposal = {**proposal, "key": key, "tested": ci["sha"], "base": ci["base"], "head": ci["head"],
                        "oracle": oracle["sha256"], "targets": sorted(item["id"] for item in targets), "audit_retry": authorization}
            self.submit_test_preview(issue, pull, approved, ci, preview, proposal)
        return True

    def authorize_human_audit(self, pull, approved, events, latest_id, receipt, proposal, actor, reviewer):
        if any(entry["kind"] == "preview" and entry["value"]["pr"] == pull["number"]
               and entry["value"].get("human_reviewer") and entry["value"].get("audit_retry_of") == receipt["proposal"]
               for _, entry in events):
            raise Invalid("The human audit escalation for this replay was already used")
        previous = proposal.get("audit_retry", {})
        recovery = proposal.get("human_recovery") or proposal.get("recovery", {})
        contributors = {actor.casefold(), (pull.get("user") or {}).get("login", "").casefold(),
                        previous.get("actor", "").casefold(), recovery.get("actor", "").casefold()} - {""}
        contributors.update(entry["value"]["actor"].casefold() for _, entry in events
                            if entry["kind"] == "human-implementation" and entry["value"]["pr"] == pull["number"])
        reviewer = reviewer.casefold()
        if reviewer in contributors or not self.can_operate(reviewer):
            raise Invalid("Human audit requires an independent repository maintainer")
        attempts = [comment_id for comment_id, item in events if comment_id > latest_id
                    and item["kind"] == "agent-attempt" and item["run"] == receipt["run"]
                    and item["value"]["key"] == receipt["proposal"] and item["value"]["role"] == "test-repair-auditor"
                    and str(item["value"].get("run_attempt") or 1) == str(receipt["attempt"])]
        if len(attempts) != 2:
            raise Invalid("Human escalation requires two signed attempts and no verdict for the exact replay")
        if not self.policy_refresh_chain(approved, events, receipt["plan"]):
            raise Invalid("Human escalation requires the same plan or signed policy-only refreshes")
        return {"human_reviewer": reviewer, "pr": pull["number"], "contributors": sorted(contributors),
                "failed_audit": {"run": receipt["run"], "attempt": receipt["attempt"], "attempts": attempts}}

    def resume_human_audit(self, issue, pull, approved, events, tree, tree_sha, material, ci, key, targets, receipt, preview,
                           *, technical=True):
        ready = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "human-audit-ready"
                      and entry["value"]["proposal"] == receipt["proposal"]), None)
        if not ready:
            if not self.resume_ready_preview(issue, pull, approved, events, tree, tree_sha, material, ci, key,
                                             technical=targets if technical else None, receipt=receipt, preview=preview):
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "failure", "Authorized human replay is stale or did not complete")
            return
        if (receipt["key"] != key or receipt["plan"] != approved["hash"]
                or ready["replay"]["candidate"] != ci["sha"] or ready["head"] != ci["head"]):
            raise Invalid("Human audit request is stale for the current plan or tested revision")
        header = self.human_audit_header(ready)
        if not any((item.get("body") or "").partition("\n")[0].strip() == header
                   and (item.get("user") or {}).get("login", "").casefold() == receipt["human_reviewer"]
                   for item in self.comments(issue["number"])):
            self.status(pull, "pending", "Awaiting independent human audit of verified replay")
            return
        self.check_repair_candidate(issue, pull, approved, ci, events)
        number = issue["number"]
        proposal, after = self.load_artifact_members(receipt["run"], f"echo-result-{number}-{receipt['attempt']}",
                                                     ("proposal.json", "evidence.json"))
        if digest(after) != ready["replay"]["evidence_sha256"]:
            raise Invalid("Human audit evidence does not match the signed replay")
        oracle = self.frozen_oracle(issue, approved, events)
        self.audit_repair(issue, pull, approved, events, tree, tree_sha, {**material, "oracle": oracle},
                          ci, key, proposal, after, targets if technical else None, receipt["run"], receipt["attempt"])

    @staticmethod
    def human_audit_header(request):
        replay = request["replay"]
        return (f"/echo audit-verdict {request['plan']} {request['head']} {replay['run']}:{replay['attempt']} "
                f"{request['proposal']} {replay['evidence_sha256']}")

    def human_audit_verdict(self, issue, events, data, manifest, proposal, after):
        authorization = proposal["audit_retry"]
        reviewer = authorization["human_reviewer"]
        pull = self.api.get(f"pulls/{authorization['pr']}")
        author = (pull.get("user") or {}).get("login", "").casefold()
        if reviewer in {*authorization["contributors"], author} or not self.can_operate(reviewer):
            raise Invalid("The designated human auditor is no longer independent or authorized")
        number = issue["number"]
        observed = data["current_replay"]
        request = {"proposal": digest(proposal), "plan": data["approved_plan_sha256"], "head": proposal["head"],
                   "oracle": proposal["oracle"], "reviewer": reviewer, "authorization": authorization["comment"],
                   "context": data["context_manifest"],
                   "before_ci": {"run": data["before_ci"]["run_id"], "attempt": data["before_ci"]["attempt"]},
                   "replay": {"run": observed["run_id"], "attempt": observed["attempt"],
                              "candidate": observed["revision"]["candidate"], "evidence_sha256": digest(after)}}
        run, attempt = observed["run_id"], observed["attempt"]
        header = self.human_audit_header(request)
        existing = [(comment_id, entry["value"]) for comment_id, entry in events if entry["kind"] == "human-audit-ready"
                    and entry["value"]["proposal"] == request["proposal"]]
        if not existing:
            save_manifest("test-repair-auditor", manifest)
            if evidence_dir := os.environ.get("ECHO_MANIFESTS"):
                packet = {"request": request, "oracle": data["oracle"], "verification_scope": data["verification_scope"],
                          "citations": data["citations"]}
                folder = Path(evidence_dir)
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"human-audit-{request['proposal']}.json").write_text(canonical(packet), encoding="utf-8")
            ci = request["before_ci"]
            self.record(number, "human-audit-ready", request, (
                f"Independent audit requested from @{reviewer}. Review the test diff against the frozen oracle and the "
                f"retrieved specifications, including whether every required assertion and prior execution is preserved.\n\n"
                f"Use CI `{ci['run']}:{ci['attempt']}`, replay `{run}:{attempt}` and the audit context in run `{self.run_id}`. "
                f"The exact plan is `{request['plan']}` and the frozen oracle is `{request['oracle']}`.\n\n"
                f"Post `{header}` on the Issue, followed by one fenced JSON object with `verdict`, `references` and "
                "`evidence`. Allowed verdicts are PASS, CHANGES_REQUESTED and INCONCLUSIVE. Cite retrieved paths "
                "and provide specific evidence about the assertions and observations."
            ))
            return None
        request_id, previous = existing[-1]
        if len(existing) != 1 or previous != request:
            raise Invalid("Human audit request no longer matches the authenticated evidence")
        recorded = next((entry["value"].get("human_audit") for _, entry in events
                         if entry["kind"] == "audit" and entry["value"]["proposal"] == request["proposal"]), None)
        for comment in reversed(self.comments(number)):
            body = comment.get("body") or ""
            command, _, payload = body.partition("\n")
            user = comment.get("user") or {}
            if (command.strip() != header or comment["id"] <= request_id or user.get("type") != "User"
                    or user.get("login", "").casefold() != reviewer or comment["created_at"] != comment["updated_at"]
                    or recorded and comment["id"] != recorded["comment"]):
                continue
            fenced = re.fullmatch(r"\s*```json[ \t]*\r?\n(.*?)\r?\n```\s*", payload, re.S)
            if len(payload.encode("utf-8")) > 24_000 or not fenced:
                raise Invalid("Human audit requires one bounded fenced JSON verdict")
            reply = object_json(fenced[1])
            verdict = validate_verdict(reply, VERDICTS, data["citations"], observed)
            proof = {"reviewer": reviewer, "comment": comment["id"], "request": request_id,
                     "authorized_by": authorization["actor"], "authorization": authorization["comment"],
                     "verdict_sha256": digest(reply)}
            return verdict, reply, proof
        return None

    @staticmethod
    def policy_only_refresh(approved, events, prior_hash):
        prior = next((entry["value"]["plan"] for _, entry in events if entry["kind"] == "approval"
                      and entry["value"]["hash"] == prior_hash), None)
        current = approved["plan"]
        refresh_fields = {"snapshot", "context", "implementation_context", "continued_from", "resume_head", "resume_pr"}
        return (prior and digest(prior) == prior_hash and current.get("continued_from") == prior_hash
                and prior["snapshot"] != current["snapshot"]
                and {**prior["snapshot"], "policy": current["snapshot"]["policy"]} == current["snapshot"]
                and not current.get("verification_amendment")
                and {k: v for k, v in prior.items() if k not in refresh_fields}
                == {k: v for k, v in current.items() if k not in refresh_fields})

    def policy_refresh_chain(self, approved, events, ancestor):
        history = {event["value"]["hash"]: event["value"] for _, event in events if event["kind"] == "approval"}
        while approved["hash"] != ancestor:
            previous = approved["plan"].get("continued_from")
            prior = history.pop(previous, None)
            if prior is None or not self.policy_only_refresh(approved, events, previous):
                return False
            approved = prior
        return True

    def verify_legacy_audit_contradiction(self, *, comments, events, audits, receipt, approved, proposal, after,
                                          audit_id, original_run, original_attempt):
        if receipt.get("audit_contract_version") != 1 or len(audits) != 1 or audits[0][0] != audit_id:
            raise Invalid("Contract recovery requires one exact audit from contract version 1")
        audit = audits[0][1]
        if (audit["run"] != receipt["run"] or audit["value"]["verdict"] != "CHANGES_REQUESTED"
                or audit["value"]["key"] != receipt["key"] or audit["value"]["oracle"] != receipt["oracle"]):
            raise Invalid("Contract recovery requires the recorded negative audit of that replay")
        if not self.policy_only_refresh(approved, events, receipt["plan"]):
            raise Invalid("Contract recovery requires direct reapproval after a policy-only refresh")
        original_plan = next(entry["value"]["plan"] for _, entry in events if entry["kind"] == "approval"
                             and entry["value"]["hash"] == receipt["plan"])
        audit_comment = next((item for item in comments if item["id"] == audit_id), None)
        if not audit_comment or audit_comment["created_at"] != audit_comment["updated_at"]:
            raise Invalid("The historical audit comment must still be unedited")
        prose = audit_comment["body"].split("<!-- echo-ledger-v1 ", 1)[0]
        claims = CHECK_EXIT_CLAIM.findall(prose)
        if len(claims) != 1:
            raise Invalid("The legacy audit has no unambiguous CI exit-code claim")
        check, code = claims[0][0].lower(), int(claims[0][1])
        run = self.api.get(f"actions/runs/{original_run}/attempts/{original_attempt}")
        if (run.get("id") != original_run or run.get("run_attempt") != original_attempt
                or run.get("status") != "completed" or run.get("conclusion") != "failure"
                or run.get("event") != "pull_request" or run.get("path", "").split("@")[0] != ".github/workflows/ci.yml"
                or (run.get("head_repository") or {}).get("full_name") != self.api.repository
                or run.get("head_sha") not in {proposal["head"], proposal["tested"]}):
            raise Invalid("The historical CI attempt is not authenticated for the prior proposal")
        original_ci = self.load_candidate_ci(run, proposal["head"], proposal["base"], proposal["tested"])
        original_pull = {"number": receipt["pr"], "head": {"sha": proposal["head"]}, "base": {"sha": proposal["base"]}}
        if (not original_ci or candidate_key(original_pull, receipt["plan"], original_plan["snapshot"]["policy"], original_ci)
                != receipt["key"] or f"check:{check}" not in proposal["targets"]
                or original_ci["checks"].get(check) != code or after["checks"].get(check) != 0):
            raise Invalid("The original CI and replay do not establish the reported historical exit-code mix-up")
        replay_observation(audit_evidence(after))
        if (not original_ci["checks"].keys() <= after["checks"].keys()
                or any(after["cases"].get(name) != case for name, case in original_ci["cases"].items())):
            raise Invalid("The historical replay did not preserve the technical evidence")
        return {"comment": audit_id, "legacy_contract_version": 1, "check": check,
                "original_ci": {"run": original_run, "attempt": original_attempt, "exit_code": code},
                "prior_replay": {"run": receipt["run"], "attempt": receipt["attempt"], "exit_code": 0,
                                 "evidence_sha256": digest(after)}}

    @staticmethod
    def can_resume_legacy_audit(receipt, approved, events):
        # Only a consumed recovery from before the response contract revision qualifies.
        # Reapproval after a policy-only refresh invalidates the old candidate and its audit attempts.
        if "audit_contract_version" in receipt or approved["plan"].get("continued_from") != receipt.get("plan"):
            return False
        prior = next((entry["value"]["plan"]["snapshot"] for _, entry in events if entry["kind"] == "approval"
                      and entry["value"]["hash"] == receipt["plan"]), None)
        current = approved["plan"]["snapshot"]
        if not prior or prior == current or {**prior, "policy": current["policy"]} != current:
            return False
        attempts = [item for _, item in events if item["kind"] == "agent-attempt" and item["run"] == receipt["run"]
                    and item["value"]["key"] == receipt["proposal"] and item["value"]["role"] == "test-repair-auditor"
                    and str(item["value"].get("run_attempt") or 1) == str(receipt["attempt"])]
        return len(attempts) == 2

    def check_repair_candidate(self, issue, pull, approved, ci, events, *, recheck_ci=False):
        self.check_approval_current(approved)
        live = self.current_pull(pull["number"])
        if (not live["draft"] or linked(live) != issue["number"]
                or (live["head"]["sha"], live["base"]["sha"]) != (ci["head"], ci["base"])
                or not self.same_merge_candidate(live, ci["sha"])):
            raise Invalid("The exact candidate changed before test recovery could start")
        self.require_cloud_idle(issue, live, events)
        if recheck_ci:
            latest = self.ci(live)
            if latest is None or replay_baseline_hash(latest) != replay_baseline_hash(ci):
                raise ReconciliationWait("Candidate CI changed while preparing a replay; evaluate current evidence")

    def propose_test_repair(self, issue, pull, approved, events, tree, material, ci, key, preview, targets, technical=False,
                            *, recovery_only=False):
        head = ci["head"]
        attempts = [entry["value"] for _, entry in events if self.charges_test_preview(entry, pull["number"])]
        allowed = {path for claim in targets for path in claim["files"]}
        target_ids = sorted(claim["id"] for claim in targets)
        recovery = None
        feedback = None
        latest = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "preview"
                       and entry["value"]["pr"] == pull["number"]), None)
        eligible_recovery = latest and latest.get("kind", "repair") == "repair" and not any(
                entry["kind"] == "publication" and entry["value"]["key"] == latest["key"]
                and entry["value"]["pr"] == pull["number"] for _, entry in events)
        oracle = material.get("oracle") or self.frozen_oracle(issue, approved, events)
        authorized = None
        direct = None
        if eligible_recovery:
            authorized = self.recover_test_files(issue, approved, events, pull, latest, ci, tree, allowed, oracle,
                                                 semantic_targets=None if technical else target_ids)
        if not authorized:
            direct = self.human_test_payload(issue, approved, events, pull, ci)
        if authorized:
            files, recovery = authorized
            self.check_repair_candidate(issue, pull, approved, ci, events)
        elif direct:
            data, human = direct
            if technical and isinstance(data["files"], dict):
                allowed = human_technical_recovery_paths(ci, targets, approved["plan"], tree,
                                                         material["changes"], data["files"])
            files = self.format_tests(data["files"], allowed)
            self.check_repair_candidate(issue, pull, approved, ci, events)
        elif recovery_only:
            return False
        elif len(attempts) >= LIMITS["independent"] or (eligible_recovery and latest.get("human_recovery_comment") and latest["head"] == head):
            reason = ("Independent automatic replay budget exhausted; submit /echo recover-tests" if len(attempts) >= LIMITS["independent"]
                      else "Independent human recovery requires a fresh /echo recover-tests request")
            self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
            self.status(pull, "failure", reason)
            return
        elif eligible_recovery and self.matches_preview(latest, pull, approved, ci, key):
            continuation = self.continue_test_repair(issue, pull, approved, events, tree,
                                                    {**material, "oracle": oracle}, ci, latest, targets, technical)
            if continuation is None:
                if self.replay_outcome(issue["number"], latest) == "failure":
                    self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                    self.status(pull, "failure", "Independent replay failed; Maintainer authorization required for recovery")
                else:
                    self.status(pull, "pending", "Awaiting isolated replay or authorized test publication")
                return
            files, feedback = continuation
        else:
            if any(head == entry["head"] for entry in attempts):
                self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:blocked"])
                self.status(pull, "failure", "An independent replay on this head requires maintainer recovery")
                return
            if technical and all(claim["category"] == "FORMAT" for claim in targets):
                if not formatting_only(targets):
                    raise Invalid("No deterministic formatter for the attributed tests")
                files = self.format_tests({path: self.api.file(tree, path) for path in allowed}, allowed)
            else:
                attempt = tester_attempt_key(pull["number"], head, "repair", oracle)
                files = self.request_tests(issue, approved, tree, allowed, {**material, "mode": "repair", "oracle": oracle,
                                           "targets": targets}, events, attempt)
        if (technical or any(claim["id"].startswith("check:") for claim in targets)) and set(files) != allowed:
            raise Invalid("Technical test repair must address every attributed file")
        changed_lines = 0
        for path, replacement in files.items():
            previous = self.api.file(tree, path)
            if previous is None or previous == replacement:
                raise Invalid("Repair must change an existing file")
            changed_lines += sum(i2 - i1 + j2 - j1 for operation, i1, i2, j1, j2 in
                                 difflib.SequenceMatcher(None, previous.splitlines(), replacement.splitlines()
                                                         ).get_opcodes() if operation != "equal")
        if changed_lines > TEST_DIFF_LIMIT:
            raise Invalid(f"Independent repair exceeds {TEST_DIFF_LIMIT} changed lines")
        proposal = {"key": key, "files": files, "tested": ci["sha"], "base": ci["base"], "head": head,
                    "targets": target_ids, "oracle": oracle["sha256"], "technical": technical}
        if recovery:
            proposal["recovery"] = recovery
        if direct:
            proposal["human_recovery"] = human
            if technical:
                extra = set(files) - {path for claim in targets for path in claim["files"]}
                if extra:
                    proposal["human_unexecuted_files"] = sorted(extra)
        if feedback:
            proposal["replay_feedback"] = feedback
        self.check_repair_candidate(issue, pull, approved, ci, events, recheck_ci=True)
        self.submit_test_preview(issue, pull, approved, ci, preview, proposal)
        return True

    def continue_test_repair(self, issue, pull, approved, events, tree, material, ci, receipt, targets, technical):
        number = issue["number"]
        if self.replay_outcome(number, receipt) != "failure" or any(
            entry["kind"] == "audit" and entry["value"].get("proposal") == receipt["proposal"] for _, entry in events
        ):
            return None
        self.check_repair_candidate(issue, pull, approved, ci, events)
        run, attempt = receipt["run"], receipt["attempt"]
        previous, after = self.previous_replay(issue, receipt)
        self.check_repair_evidence(receipt, approved, ci, material["oracle"]["sha256"], receipt["key"],
                                   previous, after, technical, run, attempt)
        rejection = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "replay-rejection"
                          and entry["value"]["proposal"] == receipt["proposal"]), None)
        if rejection and rejection.get("evidence_sha256", digest(after)) != digest(after):
            raise Invalid("Replay evidence changed after rejection")
        if previous["targets"] != sorted(item["id"] for item in targets):
            raise Invalid("Previous repair targets differ from the current diagnosis")
        allowed = {path for item in targets for path in item["files"]}
        files = self.test_files(previous["files"], allowed)
        remaining = repair_retry_findings(ci, after, targets, files)
        if not remaining:
            return None
        return self.repair_replay_files(issue, approved, events, tree, material, receipt, after, files, remaining)

    def previous_replay(self, issue, receipt):
        return self.load_artifact_members(receipt["run"], f"echo-result-{issue['number']}-{receipt['attempt']}",
                                          ("proposal.json", "evidence.json"))

    def repair_replay_files(self, issue, approved, events, tree, material, receipt, after, files, remaining):
        unresolved = {path for item in remaining for path in item["files"]}
        failed_checks = {item["id"] for item in remaining}
        task = {**material, "mode": "repair", "targets": remaining,
                "failed_executions": {}, "test_results": after["cases"], "check_exit_codes": after["checks"],
                "technical_diagnostics": {check: detail for check, detail in after["technical"].items()
                                          if f"check:{check}" in failed_checks},
                "replay_feedback": {"proposal_sha256": receipt["proposal"], "run": receipt["run"], "attempt": receipt["attempt"],
                                    "evidence_sha256": digest(after)}}
        task.pop("technical_findings", None)
        repair = self.request_tests(issue, approved, tree, unresolved, task, events,
                                    digest(["repair-continuation", receipt["proposal"], digest(after)]),
                                    repair_files={path: files[path] for path in unresolved})
        if set(repair) != unresolved or any(repair[path] == files[path] for path in unresolved):
            raise OperationBlocked("Replay follow-up must change every file with a residual diagnostic")
        return {**files, **repair}, task["replay_feedback"]

    def submit_test_preview(self, issue, pull, approved, ci, preview, proposal, *, restart_of=None):
        receipt = {"pr": pull["number"], "key": proposal["key"], "proposal": digest(proposal), "head": proposal["head"],
                   "run": self.run_id, "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
                   "plan": approved["hash"], "oracle": proposal["oracle"], "audit_contract_version": AUDIT_CONTRACT_VERSION,
                   "kind": proposal.get("kind", "repair"), "baseline_evidence_sha256": replay_baseline_hash(ci)}
        if retry := proposal.get("audit_retry"):
            receipt["audit_retry_of"] = retry["proposal"]
            if retry.get("human_reviewer"):
                receipt["human_reviewer"] = retry["human_reviewer"]
        if human := proposal.get("human_recovery") or proposal.get("recovery"):
            receipt["human_recovery_comment"] = human["comment"]
        if restart_of:
            receipt["restart_of"] = restart_of
        self.record(issue["number"], "preview", receipt, f"Isolated test repair preview for `{proposal['head']}`.")
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_text(canonical(proposal), encoding="utf-8")
        self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:test"])
        self.api.labels(pull["number"], REPAIRS, ["stage:fix-tests"])
        self.status(pull, "pending", "Replaying an independent test repair")
        workflow_output("preview", "true")

    def finish_repair(self, issue, pull, approved, events, tree, base_tree, material, ci, key, result, technical=None):
        proposal = object_json((result / "proposal.json").read_text(encoding="utf-8"))
        after = object_json((result / "evidence.json").read_text(encoding="utf-8"))
        self.audit_repair(issue, pull, approved, events, tree, base_tree, material, ci, key, proposal, after, technical,
                          self.run_id, os.environ.get("GITHUB_RUN_ATTEMPT"))

    def audit_repair(self, issue, pull, approved, events, tree, base_tree, material, ci, key, proposal, after, technical, run, attempt):
        receipt = next((entry["value"] for _, entry in events if entry["kind"] == "preview"
                        and entry["value"].get("kind", "repair") in {"repair", "verification"}
                        and entry["value"]["run"] == run and entry["value"]["attempt"] == attempt
                        and self.matches_preview(entry["value"], pull, approved, ci, key)), None)
        oracle = material["oracle"]["sha256"]
        self.check_repair_evidence(receipt, approved, ci, oracle, receipt["key"] if receipt else key,
                                   proposal, after, technical, run, attempt)
        outcome = self.replay_outcome(issue["number"], receipt)
        failures = quality_failures(after)
        changed = proposal["files"]
        combined = [] if technical else quality_failures(ci, set(changed) & set(approved["plan"]["independent_scope"]))
        targets = technical or []
        if combined:
            diagnosis = next((entry["value"] for _, entry in reversed(events) if entry["kind"] == "triage"
                              and entry["value"]["key"] == receipt["key"]), None)
            failed_ids = {name for name, case in ci["cases"].items() if case["status"] != "pass"}
            if (not combined_test_failures(ci, combined, set(changed)) or not diagnosis
                    or diagnosis["route"] != "TEST_REPAIR"
                    or {claim["id"] for claim in diagnosis["failures"]} != failed_ids
                    or any(claim["kind"] != "TEST_DEFECT" for claim in diagnosis["failures"])):
                raise Invalid("Combined repair lacks exact test-only diagnosis")
            targets = [*combined, *diagnosis["failures"]]
            if (proposal["targets"] != sorted(claim["id"] for claim in targets)
                    or set(changed) != {path for claim in targets for path in claim["files"]}
                    or not set(changed) <= set(approved["plan"]["independent_scope"])):
                raise Invalid("Combined repair differs from the attributed diagnosis")
        if outcome == "failure":
            diagnostics = [claim["id"] for claim in failures]
            type_details = after.get("technical", {}).get("types", {})
            if ("check:types" in diagnostics and isinstance(type_details, dict)
                    and set(type_details.get("files", [])) <= changed.keys()):
                codes = type_details.get("codes", [])
                if isinstance(codes, list):
                    diagnostics.extend(code for code in codes[:16] if isinstance(code, str) and re.fullmatch(r"TS\d{1,5}", code))
            failed_tests = sum(case.get("status") in {"failure", "error"} for case in after["cases"].values()
                               if case.get("file") in changed)
            if failed_tests:
                diagnostics.append(f"Jest: {failed_tests} failing executions in the proposed tests")
            if not any(item["kind"] == "replay-rejection" and item["value"]["proposal"] == receipt["proposal"]
                       for _, item in events):
                diagnostics.sort()
                summary = ", ".join(diagnostics) or "check details unavailable"
                self.record(issue["number"], "replay-rejection", {"proposal": receipt["proposal"], "diagnostics": diagnostics,
                            "evidence_sha256": digest(after)}, f"Isolated test repair failed ({summary}).")
            attempts = sum(self.charges_test_preview(entry, pull["number"]) for _, entry in events)
            if (receipt.get("kind", "repair") == "repair" and not receipt.get("human_recovery_comment")
                    and attempts < LIMITS["independent"]
                    and repair_retry_findings(ci, after, targets, changed)):
                self.replay_pending(issue, pull)
                return
            raise OperationBlocked(("Technical test" if technical else "Independent test") + " repair failed the isolated replay")
        if outcome != "success" or failures:
            raise Invalid("Repair preview was invalidated or lacks full quality evidence")
        if technical:
            attributed = {path for claim in technical for path in claim["files"]}
            extra = set(changed) - attributed
            if proposal.get("human_unexecuted_files") or (extra and proposal.get("kind", "repair") == "repair"):
                if (proposal.get("kind", "repair") != "repair" or not proposal.get("human_recovery") or proposal.get("recovery")
                        or proposal.get("human_unexecuted_files") != sorted(extra)
                        or not extra or human_technical_recovery_paths(ci, technical, approved["plan"], tree,
                                                                        material["changes"], changed) != set(changed)
                        or proposal["targets"] != sorted(claim["id"] for claim in technical)):
                    raise Invalid("Additional files lack exact human technical recovery authorization")
                require_complete_green_ci(after)
                if (not ci["checks"].keys() <= after["checks"].keys()
                        or not set(changed) <= {case.get("file") for case in after["cases"].values() if case["status"] == "pass"}
                        or not all(any(name.startswith(suite + "::") for name in after["cases"])
                                   for suite in ci["report_errors"])):
                    raise Invalid("Human recovery must execute every repaired file and previously unavailable Java suite")
            if after.get("green") is not True or any(after["cases"].get(name) != case for name, case in ci["cases"].items()):
                raise Invalid("Technical repair must preserve every prior execution and pass the full replay")
            loaded = {case.get("file") for case in after["cases"].values() if case["status"] == "pass"}
            required = {path for claim in technical if claim["category"] == "SUITE_LOAD" for path in claim["files"]}
            if not required <= loaded:
                raise Invalid("A repaired suite did not produce a passing execution")
            resolved = proposal["targets"]
        elif combined:
            resolved = combined_repair_progress(ci, after, proposal["targets"])
            technical = combined
        else:
            resolved = repair_progress(ci["cases"], after["cases"], proposal["targets"])
        verification = issue_verification(approved["plan"])
        guard_product_claims(after["cases"], approved["plan"])
        missing = missing_issue_obligations(after["cases"], verification["prescribed_cases"], verification["incremental_checks"])
        revision = proposal.get("verification_revision")
        if revision and missing:
            raise Invalid("Amended verification replay is missing approved observations: " + ", ".join(missing))
        verdict = self.audit_verdict(issue, approved, events, tree, ci, after, proposal, material, resolved, technical, missing)
        if verdict is None:
            self.status(pull, "pending", "Awaiting independent human audit of verified replay")
            return
        if verdict != "PASS":
            self.api.labels(pull["number"], REPAIRS)
            raise OperationBlocked("Test repair did not preserve the approved oracle")
        self.check_preview_ci_current(pull, receipt)
        self.publish(issue, pull, changed, base_tree, "repair", events, receipt["key"], approved, oracle)

    def replay_pending(self, issue, pull):
        self.api.labels(issue["number"], PLAN_LABELS | WORK_STAGES, ["stage:test"])
        self.status(pull, "pending", "Replay made progress; another independent repair is pending")

    def check_repair_evidence(self, receipt, approved, ci, oracle, key, proposal, after, technical, run, attempt):
        recovery = proposal.get("recovery")
        human = proposal.get("human_recovery") or recovery
        if (receipt is None or receipt["head"] != ci["head"] or proposal.get("key") != key
                or receipt.get("proposal") != digest(proposal)
                or receipt.get("plan", approved["hash"]) != approved["hash"]
                or receipt.get("oracle", oracle) != oracle or proposal["oracle"] != oracle
                or (human and not self.can_operate(human["actor"]))
                or (receipt.get("human_recovery_comment") is not None
                    and (not human or human["comment"] != receipt["human_recovery_comment"]))
                or (proposal.get("audit_retry") and not self.can_operate(proposal["audit_retry"]["actor"]))
                or (proposal.get("verification_revision") and not self.can_operate(proposal["verification_revision"]["actor"]))
                or receipt.get("kind", "repair") != proposal.get("kind", "repair")
                or proposal.get("technical", False) != bool(technical)
                or (proposal["tested"], proposal["head"], proposal["base"]) != (ci["sha"], ci["head"], ci["base"])
                or after.get("schema") != 1 or any(after.get(field) != ci[field] for field in ("sha", "head", "base"))
                or str(after.get("run_id")) != str(run) or str(after.get("attempt")) != attempt):
            if proposal.get("kind") == "coverage":
                raise Invalid("Coverage replay is stale, unauthenticated or lacks full quality evidence")
            raise Invalid("Repair preview was invalidated or lacks full quality evidence")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["discover", "dispatch", "reconcile", "bootstrap-governance-status"])
    parser.add_argument("--issue", type=int)
    parser.add_argument("--issues-json")
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--result", type=Path)
    parser.add_argument("--defer-assignment", action="store_true")
    parser.add_argument("--head")
    parser.add_argument("--base")
    parser.add_argument("--publish-status", action="store_true")
    args = parser.parse_args()
    api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"], os.environ.get("COPILOT_ASSIGN_TOKEN"))
    try:
        if args.command == "bootstrap-governance-status":
            if (not args.issue or args.issue < 1 or not SHA.fullmatch(args.head or "") or not SHA.fullmatch(args.base or "")
                    or not re.fullmatch(r"[a-z0-9][a-z0-9-]*\[bot\]", os.environ.get("ECHO_STATUS_ISSUER", ""))):
                raise Invalid("Specify the governance PR number, exact HEAD and main, and status App issuer")
            token = os.environ.get("ECHO_STATUS_TOKEN")
            if args.publish_status and not token:
                raise Invalid("Publishing requires the configured status App installation token")
            publisher = GitHub(api.repository, token) if args.publish_status else None
            controller = Controller(api, {}, "bootstrap", publisher)
            controller.control_revision = args.base
            controller.pm = pm_users(api.get("actions/variables/ECHO_PM_USERS")["value"])
            controller.status_app_id = api.get("environments/echo-control/variables/ECHO_STATUS_APP_ID")["value"]
            ci = controller.bootstrap_governance_status(args.issue, args.head, args.base, publish=args.publish_status)
            action = "Published" if args.publish_status else "Verified, no status published"
            print(f"{action} for PR #{args.issue}, HEAD {args.head}, tested {ci['sha']}, CI {ci['id']}.")
            return 0
        event_path = Path(os.environ["GITHUB_EVENT_PATH"])
        event = json.loads(event_path.read_text(encoding="utf-8"))
        trusted = git("rev-parse", "HEAD")
        if os.environ.get("GITHUB_REF") != "refs/heads/main":
            raise Invalid("Control must execute on trusted main")
        if trusted != api.get("git/ref/heads/main")["object"]["sha"]:
            raise ReconciliationWait("Main advanced before execution; the next run will reconcile the new revision")
        status_api = None
        if args.command == "reconcile":
            token = os.environ.get("ECHO_STATUS_TOKEN")
            issuer = os.environ.get("ECHO_STATUS_ISSUER", "")
            if (not token or not re.fullmatch(r"[a-z0-9][a-z0-9-]*\[bot\]", issuer)
                    or not re.fullmatch(r"[1-9]\d*", os.environ.get("ECHO_STATUS_APP_ID", ""))):
                raise Invalid("The separate GitHub App status issuer is required")
            status_api = GitHub(api.repository, token)
        controller = Controller(api, event, os.environ["GITHUB_EVENT_NAME"], status_api)
        controller.control_revision = trusted
        if args.command == "discover":
            issues = controller.discover()
            workflow_output("issues", canonical(issues))
            workflow_output("ready", "true" if issues else "false")
        elif args.command == "dispatch":
            targets = json.loads(args.issues_json) if args.issues_json else [args.issue]
            if not isinstance(targets, list) or not targets or any(type(value) is not int for value in targets):
                raise Invalid("Admission requires a bounded list of Issue numbers")
            for number in sorted(set(targets)):
                try:
                    controller.dispatch(number)
                except Invalid as error:
                    print(f"Admission of #{number} paused: {str(error)[:200]}", file=sys.stderr)
        elif args.issue:
            controller.reconcile(args.issue, args.preview, args.result, args.defer_assignment)
        else:
            raise Invalid("A target Issue or governance PR number is required")
    except ReconciliationWait as error:
        print(f"E.C.H.O. waiting: {error}")
        return 1 if args.command == "bootstrap-governance-status" else 0
    except OperationBlocked as error:
        print(f"E.C.H.O. blocked: {error}")
        return 1 if args.command == "bootstrap-governance-status" else 0
    except (Invalid, OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile) as error:
        message = str(error).replace("\n", " ")[:280]
        print(f"E.C.H.O. reconciliation stopped: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
