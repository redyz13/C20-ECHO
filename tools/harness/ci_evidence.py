"""Capture CI assertions as data and fail if any mandatory check is absent."""

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from browser_check import browser_fixtures
from context import Baseline, Snapshot
from media_check import media_files
from model import SHA, Invalid, check_path, reports
from repair import QUALITY, REPORT_RUNNERS, check_categories, check_log, technical_details


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def revision(event, env, sha, parents, preview=False):
    pull = event.get("pull_request") or {}
    if preview:
        head, base = env.get("ECHO_PREVIEW_HEAD", ""), env.get("ECHO_MERGE_BASE", "")
        if not SHA.fullmatch(base) or not SHA.fullmatch(head) or parents != [base, head]:
            raise Invalid("Preview checkout differs from the signed candidate parents")
        return head, base
    if pull or env.get("GITHUB_EVENT_NAME") == "pull_request":
        head = (pull.get("head") or {}).get("sha", "")
        number = event.get("number")
        if (type(number) is not int or number < 1 or env.get("GITHUB_REF") != f"refs/pull/{number}/merge"
                or env.get("GITHUB_SHA") != sha or not SHA.fullmatch(head) or len(parents) != 2
                or parents[1] != head or not SHA.fullmatch(parents[0]) or parents[0] == head):
            raise Invalid("Checkout is not GitHub's exact merge candidate")
        return head, parents[0]
    group = event.get("merge_group") or {}
    if group and (group.get("head_sha") != sha or env.get("GITHUB_SHA") != sha or not SHA.fullmatch(group.get("base_sha", ""))):
        raise Invalid("Checkout is not GitHub's exact merge group")
    return sha, sha


JAVA_TEST_ROOT = "backend/src/test/java/"
JAVA_BINARY_NAME = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*")


def java_test_sources(root):
    """Use the pinned JDK parser, not a package-to-directory convention."""
    try:
        result = subprocess.run(
            ["java", str(Path(__file__).with_name("JavaTestSourceIndex.java").resolve()),
             str(root / JAVA_TEST_ROOT)], cwd=root, stdin=subprocess.DEVNULL,
            capture_output=True, encoding="utf-8", timeout=60, check=True,
        )
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise Invalid("Java test source attribution failed") from None
    if len(result.stdout.encode("utf-8")) > 2_000_000:
        raise Invalid("Java test source index exceeds bounds")
    index = {}
    for row in result.stdout.splitlines():
        name, separator, path = row.partition("\t")
        if (not separator or not JAVA_BINARY_NAME.fullmatch(name) or name in index
                or not check_path(path).startswith(JAVA_TEST_ROOT) or not path.endswith(".java")):
            raise Invalid("Invalid or ambiguous Java test source index")
        source = root / path
        if not source.is_file() or source.resolve() != source:
            raise Invalid("Java test source index contains a nonregular path")
        index[name] = path
    if not index:
        raise Invalid("Empty Java test source index")
    return index


def java_source_for_class(index, clazz):
    if JAVA_BINARY_NAME.fullmatch(clazz) and clazz in index:
        return index[clazz]
    raise Invalid("JUnit Java execution has no attributable test source")


def collect(folder, technical=None):
    raw = {}
    for line in (folder / "checks.tsv").read_text(encoding="utf-8").splitlines():
        name, code = line.split("\t")
        if name in raw:
            raise Invalid("Repeated CI check")
        raw[name] = int(code)
        if not 0 <= raw[name] <= 255:
            raise Invalid("Invalid CI check exit code")
    expected = QUALITY | {"jest"}
    if browser_fixtures(Path.cwd()):
        expected = expected | {"browser"}
    media = media_files(Path.cwd())
    if media:
        expected = expected | {"media"}
    if set(raw) != expected:
        raise Invalid("Missing or unexpected CI check outcome")
    suites = {
        "frontend": list(folder.glob("junit/frontend/*.xml")),
        "backend-unit": list(folder.glob("junit/backend-unit/*.xml")),
        "backend-integration": list(folder.glob("junit/backend-integration/*.xml")),
    }
    if "browser" in raw:
        suites["frontend-browser"] = list(folder.glob("junit/frontend-browser/*.xml"))
    if "media" in raw:
        suites["frontend-media"] = list(folder.glob("junit/frontend-media/*.xml"))
    cases = {}
    report_errors = {}
    categories = check_categories(folder, raw)
    details = technical_details(folder, raw, Path.cwd())
    if "lint" in details and categories.get("lint") == "INCONCLUSIVE":
        categories["lint"] = "LINT"
    if details.get("jest", {}).get("cause") in {"NATIVE_MODULE_MOCK", "DIRECT_RELATIVE_IMPORT"} and categories.get("jest") != "INFRASTRUCTURE":
        categories["jest"] = "SUITE_LOAD"
    elif raw["jest"] and "Test suite failed to run" in check_log(folder, "jest")[0] and categories.get("jest") == "INCONCLUSIVE":
        details["jest"] = {"files": [], "cause": "UNATTRIBUTED_SUITE_LOAD"}
    if technical is not None:
        technical.update(details)
    jest_executions = details.get("jest", {}).get("executions") if categories.get("jest") == "SUITE_LOAD" else None
    for name, files in suites.items():
        runner_exit = raw[REPORT_RUNNERS[name]]
        if not files:
            missing_execution = name == "frontend" and jest_executions not in (0, None)
            report_errors[name] = "NOT_EXECUTED" if runner_exit and not missing_execution else "MISSING"
            continue
        try:
            # Maven ignores assertion failures. Jest can emit partial reports
            # when a separate suite cannot compile or the environment fails.
            outcome = (runner_exit if name == "frontend" and categories.get("jest") not in {
                "COMPILATION", "INFRASTRUCTURE", "SUITE_LOAD"
            } and details.get("jest", {}).get("cause") != "UNATTRIBUTED_SUITE_LOAD" else None)
            if name in {"frontend-browser", "frontend-media"}:
                outcome = runner_exit
            observed = reports({name: files}, {name: outcome}, allow_empty=name == "frontend" and jest_executions == 0)
        except (Invalid, OSError, ET.ParseError, ValueError):
            report_errors[name] = "INVALID"
        else:
            if not observed:
                report_errors[name] = "NOT_EXECUTED"
            if name == "frontend-media" and {case["file"] for case in observed.values()} != set(media):
                report_errors[name] = "INVALID"
            else:
                cases.update(observed)
    if (jest_executions is not None and "frontend" not in report_errors
            and sum(key.startswith("frontend::") for key in cases) != jest_executions):
        report_errors["frontend"] = "INVALID"
    java_sources = None
    for case in cases.values():
        path = (case.get("file") or "").replace("\\", "/")
        if case["id"].startswith(("frontend::", "frontend-browser::", "frontend-media::")):
            marker = path.rfind("frontend/")
            if marker >= 0:
                path = path[marker:]
            elif path.startswith("tests/"):
                path = "frontend/" + path
        else:
            if java_sources is None:
                java_sources = java_test_sources(Path.cwd())
            path = java_source_for_class(java_sources, case["id"].split("::")[1])
        case["file"] = path
    if categories.get("jest") == "INCONCLUSIVE" and "jest" not in details and any(
        key.startswith("frontend::") and case["status"] in {"failure", "error"} for key, case in cases.items()
    ):
        del categories["jest"]
    if categories.get("browser") == "INCONCLUSIVE" and "frontend-browser" not in report_errors and any(
        key.startswith("frontend-browser::") and case["status"] in {"failure", "error"} for key, case in cases.items()
    ):
        del categories["browser"]
    if categories.get("media") == "INCONCLUSIVE" and "frontend-media" not in report_errors and any(
        key.startswith("frontend-media::") and case["status"] in {"failure", "error"} for key, case in cases.items()
    ):
        del categories["media"]
    green = not report_errors and not any(raw.values()) and all(c["status"] == "pass" for c in cases.values())
    return raw, cases, green, categories, report_errors


def inventory(cases):
    baseline = Baseline(Snapshot(Path.cwd(), "HEAD"))
    observed = {}
    for entry in cases.values():
        for case in entry["tcs"]:
            if case not in baseline.cases:
                raise Invalid(f"Test uses an unknown prescribed TCS ID: {case}")
            observed.setdefault(case, []).append({
                key: entry[key] for key in ("id", "status", "file")
            })
    return {
        "baseline": baseline.snapshot.tree,
        "count": len(baseline.cases),
        "cases": {case: {"executions": observed.get(case, []),
                         "status": "observed" if case in observed else "not_evaluated"}
                  for case in sorted(baseline.cases)},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--migration-base", action="store_true")
    args = parser.parse_args()
    github_event = os.environ.get("GITHUB_EVENT_PATH")
    event = json.loads(Path(github_event).read_text(encoding="utf-8")) if github_event else {}
    sha = git("rev-parse", "HEAD")
    output = {"schema": 1, "sha": sha, "head": sha, "base": sha,
              "run_id": os.environ.get("GITHUB_RUN_ID"), "attempt": os.environ.get("GITHUB_RUN_ATTEMPT")}
    try:
        parents = git("show", "-s", "--format=%P", sha).split()
        output["head"], output["base"] = revision(event, os.environ, sha, parents, args.preview)
        if args.migration_base:
            base = output["base"] if args.preview or event.get("pull_request") else os.environ.get("ECHO_MERGE_BASE") or sha
            print(base if set(base) != {"0"} else sha)
            return 0
        output["technical"] = {}
        (output["checks"], output["cases"], output["green"], output["check_failures"],
         output["report_errors"]) = collect(args.folder, output["technical"])
    except (Invalid, OSError, ET.ParseError, ValueError) as error:
        if args.migration_base:
            print(str(error), file=sys.stderr)
            return 1
        output.update({"green": False, "error": str(error), "cases": {}, "checks": {}})
    try:
        coverage = inventory(output["cases"])
        (args.folder / "tcs-inventory.json").write_text(json.dumps(coverage), encoding="utf-8")
    except (Invalid, OSError, ValueError) as error:
        output.update({"green": False, "error": str(error), "cases": {}, "checks": {}})
    (args.folder / "evidence.json").write_text(json.dumps(output, ensure_ascii=True), encoding="utf-8")
    if not output["green"]:
        print(output.get("error", "A mandatory quality or test check failed."), file=sys.stderr)
    return 0 if output["green"] or args.preview and not (
        output.get("error") or output.get("report_errors") or output.get("check_failures")
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
