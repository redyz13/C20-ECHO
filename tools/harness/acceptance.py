"""Verify product acceptance for one integrated revision."""

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

from ci_evidence import QUALITY
from context import Baseline, ContextError, Snapshot, git
from control import Controller, MAIN, ROOT
from github import GitHub
from model import REQUIREMENT, SHA, Invalid, allowed_path, independent, object_json, require_text


WORKFLOW = ".github/workflows/acceptance.yml"
OBSERVATION_LIMIT = 256_000
ADDITIONAL = {"TP_INTEGRATION", "TP_EDGE_CASES", "TP_REGRESSION", "KI_TCS_03"}
# TP §§9.1–9.2 and Technology Stack §6 require checks beyond ordinary CI.
ATTACHED = {
    "TP_MANUAL_API", "TP_BROWSER_COMPATIBILITY", "STACK_NATIVE_INTEGRATION",
    "STACK_WEBRTC_PRIVACY_CAPACITY", "STACK_LOCAL_AND_RELEASE",
}


def obligations(baseline):
    in_flows = {rf for item in baseline.items.values() for rf in item["rf_ids"]}
    requirements = {
        identifier for identifier, (_, _, priority) in baseline.requirement_rows.items()
        if identifier.startswith("RNF_") or priority == "High" or identifier in in_flows
    }
    return set(baseline.cases), requirements | ADDITIONAL | ATTACHED


def validate_run(run, repository, revision, run_id):
    if (run.get("id") != run_id or run.get("path", "").split("@")[0] != ".github/workflows/ci.yml"
            or run.get("event") != "push" or run.get("head_branch") != MAIN
            or (run.get("head_repository") or {}).get("full_name") != repository
            or run.get("head_sha") != revision or run.get("status") != "completed"
            or run.get("conclusion") != "success"
            or type(run.get("run_attempt")) is not int or run["run_attempt"] < 1):
        raise Invalid("Require a successful CI push run on main for the exact revision")


def validate_ci(ci, revision, run_id, attempt):
    checks, cases = ci.get("checks"), ci.get("cases")
    if (ci.get("schema") != 1 or ci.get("green") is not True
            or ci.get("error") or ci.get("report_errors") or ci.get("check_failures")
            or any(ci.get(field) != revision for field in ("sha", "head", "base"))
            or str(ci.get("run_id")) != str(run_id) or str(ci.get("attempt")) != str(attempt)
            or not isinstance(checks, dict) or not (QUALITY | {"jest"}).issubset(checks)
            or any(type(code) is not int or code != 0 for code in checks.values())
            or not isinstance(cases, dict) or not cases
            or any(not isinstance(case, dict) or case.get("status") != "pass"
                   or case.get("id") != test for test, case in cases.items())):
        raise Invalid("CI report is incomplete, stale or not passing")
    return cases


def observation_results(results, permitted):
    if not isinstance(results, dict) or not results or len(results) > 40 or not set(results) <= permitted:
        raise Invalid("Expected observations for known additional obligations")
    for item in results.values():
        if (not isinstance(item, dict)
                or set(item) != {"environment", "procedure", "expected", "observed", "result"}
                or item["result"] != "pass"):
            raise Invalid("Require a passing observation with its procedure and expected result")
        for field in ("environment", "procedure", "expected", "observed"):
            require_text(item[field], field, 1000)
    return results


def observation_record(payload, revision, observer, additional):
    if (set(payload) != {"schema", "revision", "results"} or payload["schema"] != 1
            or payload["revision"] != revision):
        raise Invalid("Observations must identify the exact main revision")
    results = observation_results(payload["results"], additional)
    return {"schema": 1, "revision": revision, "observed_by": observer, "results": results}


def observation_archive(api, artifact_id, digest):
    request = urllib.request.Request(f"{api.origin}/{api.repo}/actions/artifacts/{artifact_id}/zip")
    request.add_unredirected_header("Authorization", f"Bearer {api.token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read(OBSERVATION_LIMIT + 1)
    if len(content) > OBSERVATION_LIMIT or "sha256:" + hashlib.sha256(content).hexdigest() != digest:
        raise Invalid("Observation archive digest or size mismatch")
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        members = archive.infolist()
        if (len(members) != 1 or members[0].filename != "observations.json"
                or members[0].file_size > OBSERVATION_LIMIT):
            raise Invalid("Unexpected observation archive contents")
        return object_json(archive.read(members[0]).decode("utf-8"))


def proof_reports(api, manual, repository_id, revision, additional):
    if not isinstance(manual, dict) or len(manual) > 40 or not set(manual) <= additional:
        raise Invalid("Invalid attached results")
    reports = {}
    checked = {}
    for obligation, item in manual.items():
        if (not isinstance(item, dict) or set(item) != {"artifact", "digest"}
                or type(item["artifact"]) is not int or item["artifact"] < 1
                or not isinstance(item["digest"], str)
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", item["digest"])):
            raise Invalid("Invalid attached result")
        artifact_id = item["artifact"]
        if artifact_id not in checked:
            artifact = api.get(f"actions/artifacts/{artifact_id}")
            origin = artifact.get("workflow_run") or {}
            run_id = origin.get("id")
            if (artifact.get("id") != artifact_id or artifact.get("expired") is not False
                    or artifact.get("digest") != item["digest"]
                    or not 0 < artifact.get("size_in_bytes", 0) <= OBSERVATION_LIMIT
                    or origin.get("repository_id") != repository_id or origin.get("head_repository_id") != repository_id
                    or origin.get("head_sha") != revision or origin.get("head_branch") != MAIN
                    or type(run_id) is not int or run_id < 1):
                raise Invalid("Attached report is absent, expired, changed or from another revision")
            run = api.get(f"actions/runs/{run_id}")
            attempt = run.get("run_attempt")
            if (run.get("id") != run_id or run.get("path", "").split("@")[0] != WORKFLOW
                    or run.get("event") != "workflow_dispatch" or run.get("head_branch") != MAIN
                    or (run.get("head_repository") or {}).get("full_name") != api.repository
                    or run.get("head_sha") != revision or run.get("status") != "completed"
                    or run.get("conclusion") != "success" or type(attempt) is not int or attempt < 1
                    or artifact.get("name") != f"echo-observations-{run_id}-{attempt}"):
                raise Invalid("Require an observation report from the trusted acceptance workflow")
            report = observation_archive(api, artifact_id, item["digest"])
            observer = (run.get("actor") or {}).get("login", "").casefold()
            if (set(report) != {"schema", "revision", "observed_by", "results"} or report["schema"] != 1
                    or report["revision"] != revision or not observer or report["observed_by"] != observer):
                raise Invalid("Observation report is not bound to the workflow actor and revision")
            results = observation_results(report["results"], additional)
            checked[artifact_id] = (item["digest"], run_id, attempt, observer, results)
        digest, run_id, attempt, observer, results = checked[artifact_id]
        if digest != item["digest"] or obligation not in results:
            raise Invalid(f"Attached report does not verify {obligation}")
        reports[obligation] = {**item, "run": run_id, "attempt": attempt, "observed_by": observer,
                               **results[obligation]}
    return reports


def test_paths(snapshot):
    rows = git(snapshot.root, "ls-tree", "-r", "-z", snapshot.commit, "--",
               "frontend/tests/", "backend/src/test/").decode("utf-8").split("\0")
    paths = {}
    for row in filter(None, rows):
        meta, path = row.split("\t", 1)
        mode, kind, oid = meta.split()
        if mode == "100644" and kind == "blob":
            paths[path] = oid
    return paths


def verify_coverage(coverage, required, cases, paths, reports):
    tcs, additional = required
    if not isinstance(coverage, dict):
        raise Invalid("Expected an object mapping obligations to observed results")
    missing, unknown = (tcs | additional) - coverage.keys(), coverage.keys() - (tcs | additional)
    if missing or unknown:
        raise Invalid(f"Acceptance coverage is incomplete or invalid: missing {sorted(missing)}, unknown {sorted(unknown)}")
    used_tcs = set()
    result = {}
    for obligation, entries in sorted(coverage.items()):
        if not isinstance(entries, list) or not 1 <= len(entries) <= 20:
            raise Invalid(f"Expected execution evidence for {obligation}")
        resolved = []
        for item in entries:
            if not isinstance(item, dict):
                raise Invalid(f"Invalid evidence mapping for {obligation}")
            if set(item) == {"report"} and obligation not in tcs:
                report = item["report"]
                if isinstance(report, str) and report == obligation and report in reports:
                    resolved.append(item)
                    continue
            elif set(item) == {"test", "file"} and isinstance(item["test"], str) and isinstance(item["file"], str):
                test, path = item["test"], item["file"]
                is_independent = independent(path)
                allowed_path(path, is_independent)
                case = cases.get(test, {})
                if (path in paths and case.get("id") == test and case.get("status") == "pass"
                        and case.get("file") == path and (obligation not in tcs or is_independent)):
                    if case.get("incremental_checks"):
                        raise Invalid(f"Require full product evidence for {obligation}; incremental results do not qualify")
                    if obligation in tcs:
                        if test in used_tcs:
                            raise Invalid("Each prescribed case needs its own observed CI execution")
                        tags = case.get("tcs")
                        if not isinstance(tags, list) or obligation not in tags:
                            raise Invalid(f"CI execution does not report prescribed case {obligation}")
                        used_tcs.add(test)
                    elif REQUIREMENT.fullmatch(obligation) and obligation not in case.get("product_requirements", []):
                        raise Invalid(f"Require full product evidence for {obligation}; incremental results do not qualify")
                    resolved.append({**item, "blob": paths[path]})
                    continue
            raise Invalid(f"No passing execution for approved evidence mapping {obligation}")
        if obligation in ATTACHED and not any("report" in item for item in resolved):
            raise Invalid(f"Require an attached environment report for {obligation}")
        result[obligation] = resolved
    return result


def accepted(api, baseline, payload, approved_by, repository_id):
    revision = baseline.snapshot.commit
    if (set(payload) - {"schema", "revision", "ci_run", "coverage", "reports"}
            or payload.get("schema") != 1 or payload.get("revision") != revision
            or type(payload.get("ci_run")) is not int or payload["ci_run"] < 1):
        raise Invalid("Expected an approved coverage manifest for the current main revision")
    run_id = payload["ci_run"]
    endpoint = f"actions/runs/{run_id}"
    run = api.get(endpoint)
    validate_run(run, api.repository, revision, run_id)
    attempt = run["run_attempt"]
    ci = Controller(api, {}, "workflow_dispatch").load_artifact(run_id, f"echo-ci-{run_id}-{attempt}")
    cases = validate_ci(ci, revision, run_id, attempt)
    required = obligations(baseline)
    reports = proof_reports(api, payload.get("reports", {}), repository_id, revision, required[1])
    coverage = verify_coverage(payload.get("coverage"), required, cases, test_paths(baseline.snapshot), reports)
    latest = api.get(endpoint)
    validate_run(latest, api.repository, revision, run_id)
    if latest["run_attempt"] != attempt or (api.get("git/ref/heads/main").get("object") or {}).get("sha") != revision:
        raise Invalid("CI attempt or main changed during acceptance; submit current evidence")
    return {
        "schema": 1, "revision": revision, "baseline": baseline.snapshot.tree,
        "approved_by": approved_by, "ci_run": run_id, "ci_attempt": attempt,
        "tcs_count": len(required[0]), "additional_count": len(required[1]),
        "coverage": coverage, "reports": reports,
    }


def approver(event, environment):
    repository = environment.get("GITHUB_REPOSITORY", "")
    main_ref = f"refs/heads/{MAIN}"
    actor = environment.get("GITHUB_ACTOR", "").casefold()
    trigger = environment.get("GITHUB_TRIGGERING_ACTOR", "").casefold()
    maintainers = {
        name.strip().casefold() for name in environment.get("ECHO_PM_USERS", "").split(",")
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", name.strip())
    }
    sender = event.get("sender") or {}
    if (environment.get("GITHUB_EVENT_NAME") != "workflow_dispatch" or environment.get("GITHUB_REF") != main_ref
            or environment.get("GITHUB_WORKFLOW_REF") != f"{repository}/{WORKFLOW}@{main_ref}"
            or sender.get("type") != "User" or (sender.get("login") or "").casefold() != actor
            or actor not in maintainers or trigger not in maintainers):
        raise Invalid("Only an authenticated project manager may approve product evidence from main")
    return actor


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-obligations", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        snapshot = Snapshot(ROOT)
        baseline = Baseline(snapshot)
        if args.list_obligations:
            tcs, additional = obligations(baseline)
            print(json.dumps({"tcs": sorted(tcs), "additional": sorted(additional),
                              "attached_reports": sorted(ATTACHED)}, indent=2))
            return 0
        sha = os.environ.get("GITHUB_SHA", "")
        repository_id = os.environ.get("GITHUB_REPOSITORY_ID", "")
        if not args.output or not SHA.fullmatch(sha) or sha != snapshot.commit or not repository_id.isdecimal():
            raise Invalid("Expected an exact GitHub checkout and an acceptance output path")
        event = object_json(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        user = approver(event, os.environ)
        inputs = event.get("inputs") or {}
        payload = object_json(inputs.get("evidence"))
        api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ.get("GH_TOKEN"))
        if inputs.get("operation") == "record-observations":
            if (api.get("git/ref/heads/main").get("object") or {}).get("sha") != sha:
                raise Invalid("Main changed before the observations were recorded")
            _, additional = obligations(baseline)
            result = observation_record(payload, sha, user, additional)
            message = f"Recorded observations for {len(result['results'])} obligations at {sha}"
        elif inputs.get("operation", "accept") == "accept":
            result = accepted(api, baseline, payload, user, int(repository_id))
            message = f"Accepted {sha}: {result['tcs_count']} prescribed cases, {result['additional_count']} additional obligations"
        else:
            raise Invalid("Unknown acceptance operation")
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(message)
    except (ContextError, Invalid, KeyError, OSError, TypeError, ValueError, zipfile.BadZipFile) as error:
        print(f"Product acceptance stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
