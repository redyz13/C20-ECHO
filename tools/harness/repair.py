"""Classify check failures without forwarding runner logs to an agent."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from model import Invalid, allowed_path, check_path, independent


QUALITY = {
    "install", "lint", "format", "types", "expo", "contract", "web", "branding",
    "compose", "harness", "infra", "migration-history", "java",
}
REPORT_RUNNERS = {"frontend": "jest", "frontend-browser": "browser", "frontend-media": "media", "backend-unit": "java", "backend-integration": "java"}
REPAIRABLE = {"COMPILATION", "TYPE_CHECK", "LINT", "FORMAT", "CONTRACT", "BUILD"}
BLOCKING = {"INFRASTRUCTURE", "POLICY", "INCONCLUSIVE"}
ATTRIBUTABLE = {"lint", "types", "jest", "format", "java"}
LOG_HEAD_LIMIT = 262_144
RUNNER_OUTPUT_LIMIT = 4_000_000
JAVA_SOURCE_ROOTS = ("backend/src/main/java/", "backend/src/test/java/")
MAX_FORMAT_FILES = 80
DIAGNOSTIC_LOCATION_LIMIT = 16
DIAGNOSTIC_POSITION = re.compile(r"[1-9][0-9]{0,6}")
MAVEN_GOAL_FAILURE = "[ERROR] Failed to execute goal "
SPOTLESS_HEADER = re.compile(
    r"com\.diffplug\.spotless:spotless-maven-plugin:[^\s:]+:check \([^()]+\) on project "
    r"[^\s:]+: The following files had format violations:"
)
SPOTLESS_COUNT = re.compile(
    r"(?m)^\[INFO\] Spotless\.Java is keeping \d+ files clean - (\d{1,3}) needs changes to be clean,"
)
SPOTLESS_FOOTER = "[ERROR] Run 'mvn spotless:apply' to fix these violations."
INFRASTRUCTURE = re.compile(
    r"Could not find a valid Docker environment|Could not connect to Ryuk|Could not pull image|"
    r"Could not (?:resolve|transfer|download) (?:artifact|dependencies)|"
    r"Could not resolve dependencies|invalid target release|\b(?:EAI_AGAIN|ENOSPC|ETIMEDOUT)\b",
    re.I,
)


def category(check, exit_code, log):
    if check in {"browser", "media"} and exit_code != 1:
        return "POLICY" if exit_code == 3 else "INFRASTRUCTURE"
    if exit_code >= 125 or INFRASTRUCTURE.search(log):
        return "INFRASTRUCTURE"
    if check == "install" and "npm ci" in log and "in sync" in log:
        return "POLICY"
    if check in {"install", "compose", "expo"}:
        return "INFRASTRUCTURE"
    if check in {"harness", "infra", "branding"}:
        return "POLICY"
    if check == "migration-history":
        return "POLICY" if re.search(
            r"Integrated migration removed or changed|Duplicate Flyway versions|"
            r"New migration must follow the integrated history|Invalid Flyway versioned filename",
            log,
        ) else "INFRASTRUCTURE"
    if check == "format" and exit_code == 1 and "Code style issues found in" in log:
        return "FORMAT"
    if check == "lint" and exit_code == 1 and re.search(r"\d+ problems? \(\d+ errors?, \d+ warnings?\)", log):
        return "LINT"
    if check == "types" and re.search(r"\.(?:tsx?|jsx?)\(\d+,\d+\):\s*error TS\d+:", log):
        return "TYPE_CHECK"
    if check == "java":
        if "The following files had format violations" in log:
            return "FORMAT"
        if re.search(r"\bCOMPILATION ERROR\b|\bCompilation failure\b", log):
            return "COMPILATION"
    if check == "web" and re.search(r"Bundling failed|Unable to resolve module|SyntaxError:", log):
        return "BUILD"
    if check == "jest" and re.search(
        r"Jest encountered an unexpected token|Cannot find module ['\"]\.|\berror TS\d+:", log,
    ):
        return "COMPILATION"
    if check == "contract":
        if "REST contract must use only internal references" in log:
            return "POLICY"
        if re.search(r"Generated REST client is stale|Swagger schema validation failed|YAMLException", log):
            return "CONTRACT"
    return "INCONCLUSIVE"


def check_log(folder, check):
    path = folder / "checks" / f"{check}.log"
    if not path.is_file():
        return "", False
    limit = RUNNER_OUTPUT_LIMIT if check == "java" else LOG_HEAD_LIMIT
    with path.open("rb") as stream:
        log = stream.read(limit)
        complete = not stream.read(1)
        if not complete:
            stream.seek(-65_536, os.SEEK_END)
            log = log[:LOG_HEAD_LIMIT] + b"\n" + stream.read(65_536)
    return re.sub(r"\x1b\[[0-9;]*m", "", log.decode("utf-8", errors="replace")), complete


def check_categories(folder, checks):
    return {check: category(check, code, check_log(folder, check)[0]) for check, code in checks.items() if code}


def runner_json(folder, filename):
    with (folder / "checks" / filename).open("rb") as stream:
        data = stream.read(RUNNER_OUTPUT_LIMIT + 1)
    if len(data) > RUNNER_OUTPUT_LIMIT:
        raise Invalid("Runner output exceeds the attribution limit")
    return json.loads(data)


def diagnostic_path(raw, root, local):
    raw = raw.strip().replace("\\", "/")
    path = Path(raw)
    if path.is_absolute():
        candidate = path.relative_to(root).as_posix()
    else:
        candidate = raw if raw.startswith(local + "/") else f"{local}/{raw}"
    return check_path(candidate)


def java_format_path(path):
    if not isinstance(path, str) or not path.startswith(JAVA_SOURCE_ROOTS) or not path.endswith(".java"):
        raise Invalid("Spotless diagnostic is outside the Java source roots")
    allowed_path(path, independent(path))
    return path


def spotless_paths(log, root):
    lines = log.splitlines()
    goals = [index for index, line in enumerate(lines) if line.startswith(MAVEN_GOAL_FAILURE)]
    counts = SPOTLESS_COUNT.findall(log)
    if len(goals) != 1 or len(counts) != 1 or not SPOTLESS_HEADER.fullmatch(lines[goals[0]][len(MAVEN_GOAL_FAILURE):]):
        return []
    count = int(counts[0])
    if not 1 <= count <= 80:
        return []
    start = goals[0] + 1
    if SPOTLESS_FOOTER not in lines[start:]:
        return []
    stop = lines.index(SPOTLESS_FOOTER, start)
    paths = []
    remaining = False
    for line in lines[start:stop]:
        if line == "[ERROR] Violations also present in:" and 0 < len(paths) < count and not remaining:
            remaining = True
        elif match := re.fullmatch(r"\[ERROR\] {5}(\S+\.java)", line):
            raw = match[1].replace("\\", "/")
            if "//" in raw or any(part in {".", ".."} for part in raw.split("/")):
                return []
            paths.append(java_format_path(diagnostic_path(raw, root, "backend")))
        elif paths and not remaining and (
            re.fullmatch(r"\[ERROR\] {9}(?:(?:@@|[ +\-\\]).*)?", line)
            or re.fullmatch(r"\[ERROR\] {5}\.\.\. \(\d+ more lines that didn't fit\)", line)
        ):
            # The diff can be shortened while the complete list of files remains available.
            continue
        else:
            return []
    return paths if len(paths) == len(set(paths)) == count else []


# Restrict missing-module attribution to a direct, relative import in the failed
# independent suite, independently corroborated by the complete tsc diagnostic.
def relative_import_failure(folder, root, path, source, message):
    if not isinstance(message, str):
        return False
    matches = re.findall(
        r"(?m)^\s*Cannot find module '((?:\.\.?/)+[A-Za-z0-9_./-]+)' from '([^'\n]+)'\s*$", message
    )
    if len(matches) != 1:
        return False
    specifier, importer = matches[0]
    if diagnostic_path(importer, root, "frontend") != path:
        return False
    if not re.search(r"\bfrom\s+(['\"])" + re.escape(specifier) + r"\1", source):
        return False
    log, complete = check_log(folder, "types")
    if not complete:
        return False
    for line in log.splitlines():
        match = re.fullmatch(
            r"(.+?)\([1-9]\d*,[1-9]\d*\):\s*error TS2307: Cannot find module '([^']+)' or its corresponding type declarations\.",
            line,
        )
        if match and match[2] == specifier and diagnostic_path(match[1], root, "frontend") == path:
            return True
    return False


def jest_details(folder, root):
    report = runner_json(folder, "jest.json")
    failed = [suite for suite in report["testResults"] if suite["status"] == "failed"]
    executions = report["numTotalTests"]
    if not failed or len(failed) != report["numRuntimeErrorTestSuites"] or type(executions) is not int or executions < 0:
        return {}
    paths, causes = [], set()
    for suite in failed:
        message = suite.get("message", "")
        if suite["assertionResults"]:
            return {}
        path = diagnostic_path(suite["name"], root, "frontend")
        if not independent(path):
            return {}
        file = root / path
        if file.resolve() != file or not file.is_file() or file.stat().st_size > 125_000:
            return {}
        source = file.read_text(encoding="utf-8")
        if (re.search(r"TurboModuleRegistry.*\bDevMenu\b", message, re.S)
                and re.search(r"could not be found|not found", message, re.I)
                and re.search(r"\bjest\.mock\(\s*['\"]react-native['\"]\s*[,)]", source)):
            causes.add("NATIVE_MODULE_MOCK")
        elif relative_import_failure(folder, root, path, source, message):
            causes.add("DIRECT_RELATIVE_IMPORT")
        else:
            return {}
        paths.append(path)
    if len(causes) != 1 or len(paths) != len(set(paths)):
        return {}
    return {"files": sorted(paths), "cause": causes.pop(), "executions": executions}


def technical_details(folder, checks, root):
    details = {}
    for check in sorted(ATTRIBUTABLE & {name for name, code in checks.items() if code}):
        try:
            if check == "jest":
                if result := jest_details(folder, root):
                    details[check] = result
                continue
            if check == "lint":
                rows = runner_json(folder, "eslint.json")
                paths = [diagnostic_path(row["filePath"], root, "frontend") for row in rows if row["messages"]]
            else:
                log, complete = check_log(folder, check)
                if not complete:
                    continue
                if check == "types":
                    errors = [line for line in log.splitlines() if re.search(r"\berror TS\d+:", line)]
                    matches = [re.match(r"^(?P<path>.+?)\((?P<line>\d+),(?P<column>\d+)\):\s*error (?P<code>TS\d{1,5}):", line)
                               for line in errors]
                    if not errors or not all(matches):
                        continue
                    paths = [diagnostic_path(match["path"], root, "frontend") for match in matches]
                elif check == "format":
                    paths = [diagnostic_path(match, root, "frontend") for match in re.findall(
                        r"(?m)^\[warn\] (\S+\.(?:[cm]?jsx?|tsx?|css|json))\s*$", log
                    )]
                    if len(paths) != len(set(paths)) or not re.search(rf"Code style issues found in {len(paths)} files?\b", log):
                        continue
                elif check == "java" and category(check, checks[check], log) == "FORMAT":
                    paths = spotless_paths(log, root)
                else:
                    paths = [diagnostic_path(match, root, "backend") for match in re.findall(
                        r"(?m)^\[ERROR\]\s+(.+\.java):\[\d+,\d+\]", log
                    )]
            if 1 <= len(set(paths)) <= 80:
                details[check] = {"files": sorted(set(paths))}
                if check == "types":
                    details[check]["codes"] = sorted({match["code"] for match in matches})[:16]
                    positions = {
                        (path, int(match["line"]), int(match["column"]), match["code"])
                        for path, match in zip(paths, matches)
                        if (DIAGNOSTIC_POSITION.fullmatch(match["line"]) and DIAGNOSTIC_POSITION.fullmatch(match["column"])
                            and match["code"].isascii())
                    }
                    if positions:
                        details[check]["locations"] = [
                            {"file": file, "line": line, "column": column, "code": code}
                            for file, line, column, code in sorted(positions)[:DIAGNOSTIC_LOCATION_LIMIT]
                        ]
                if check == "lint":
                    rules = {message.get("ruleId") for row in rows for message in row["messages"]
                             if isinstance(message, dict) and isinstance(message.get("ruleId"), str)
                             and re.fullmatch(r"[A-Za-z0-9_@/.-]{1,120}", message["ruleId"])}
                    if rules:
                        details[check]["rules"] = sorted(rules)[:16]
        except (Invalid, OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return details


def claim(identifier, category_name, evidence):
    kind = "IMPLEMENTATION_DEFECT" if category_name in REPAIRABLE else category_name
    return {"id": identifier, "kind": kind, "category": category_name, "files": [],
            "evidence": evidence, "reference": "Authenticated CI run"}


OPTIONAL_QUALITY = {"jest", "browser", "media"}


def quality_failures(ci, independent_paths=None, *, implementation_paths=None):
    """Return bounded, trusted descriptions for failures outside ordinary JUnit triage."""
    if ci.get("error"):
        return [claim("ci:evidence", "POLICY", "CI evidence is invalid or incomplete.")]
    checks = ci.get("checks", {})
    cases = ci.get("cases", {})
    if not isinstance(checks, dict) or not isinstance(cases, dict):
        raise Invalid("Invalid CI check outcomes")
    categories = ci.get("check_failures", {})
    if not isinstance(categories, dict) or any(
        name not in QUALITY | OPTIONAL_QUALITY or not isinstance(label, str)
        or label not in REPAIRABLE | BLOCKING | {"SUITE_LOAD"} or checks.get(name) in (None, 0)
        for name, label in categories.items()
    ):
        raise Invalid("Invalid CI failure categories")
    failures = []
    for name in sorted(QUALITY | OPTIONAL_QUALITY):
        code = checks.get(name)
        if code is None and name in OPTIONAL_QUALITY:
            continue
        if type(code) is not int or not 0 <= code <= 255:
            raise Invalid("Invalid or missing mandatory CI outcome")
        observed_suite = {"jest": "frontend::", "browser": "frontend-browser::", "media": "frontend-media::"}.get(name)
        if code == 0 or observed_suite and name not in categories and any(
            key.startswith(observed_suite) and case.get("status") in {"failure", "error"}
            for key, case in cases.items()
        ):
            continue
        label = categories.get(name, "INCONCLUSIVE")
        failure = claim(f"check:{name}", label, f"CI {name} failed with exit code {code}.")
        format_check = label == "FORMAT" and name in {"format", "java"}
        if ((independent_paths is not None or implementation_paths is not None or format_check)
                and name in ATTRIBUTABLE and label in REPAIRABLE | {"SUITE_LOAD"}):
            technical = ci.get("technical", {})
            if not isinstance(technical, dict) or not isinstance(technical.get(name, {}), dict):
                raise Invalid("Invalid technical diagnostic evidence")
            detail = technical.get(name, {})
            files = detail.get("files", [])
            if not isinstance(files, list) or len(files) > 80:
                raise Invalid("Invalid attributed diagnostic paths")
            files = {java_format_path(path) if format_check and name == "java" else check_path(path) for path in files}
            test_files = {path for path in files if independent(path)}
            if test_files and test_files == files and independent_paths is not None and files <= independent_paths and (
                label != "SUITE_LOAD" or name == "jest" and detail.get("cause") in {"NATIVE_MODULE_MOCK", "DIRECT_RELATIVE_IMPORT"}
            ):
                failure.update(kind="TEST_DEFECT", files=sorted(files))
                if label == "SUITE_LOAD":
                    failure["evidence"] = ("The suite failed before assertions: a direct relative import is unresolved by both Jest and TypeScript."
                                           if detail.get("cause") == "DIRECT_RELATIVE_IMPORT" else
                                           "The suite failed before assertions: a whole-module react-native mock and a missing DevMenu TurboModule.")
            elif format_check:
                if files and not test_files and implementation_paths is not None and files <= implementation_paths:
                    failure["files"] = sorted(files)
                else:
                    failure["kind"] = "INCONCLUSIVE"
            elif test_files or label == "SUITE_LOAD" or not files and independent_paths:
                failure.update(kind="INCONCLUSIVE")
            elif files and implementation_paths is not None:
                if files <= implementation_paths:
                    failure["files"] = sorted(files)
                else:
                    failure.update(kind="INCONCLUSIVE",
                                   evidence=f"CI {name} attributes a failure outside the approved implementation scope.")
        failures.append(failure)
    report_errors = ci.get("report_errors", {})
    if not isinstance(report_errors, dict) or any(
        suite not in REPORT_RUNNERS or not isinstance(status, str)
        or status not in {"NOT_EXECUTED", "MISSING", "INVALID"}
        for suite, status in report_errors.items()
    ):
        raise Invalid("Invalid JUnit report status")
    for suite, status in sorted(report_errors.items()):
        runner = REPORT_RUNNERS[suite]
        if status != "NOT_EXECUTED" or not checks.get(runner) or runner not in categories:
            failures.append(claim(f"report:{suite}", "POLICY", f"JUnit evidence for {suite} is incomplete."))
    if any(entry.get("status") == "error" and INFRASTRUCTURE.search(entry.get("details") or "")
           for entry in cases.values()):
        failures.append(claim("test:environment", "INFRASTRUCTURE", "A test runner reported an environment failure."))
    return failures


def spotless_selector(files, root):
    return "-DspotlessFiles=" + ",".join(re.escape(str(root / path)) for path in files)


def autofix(kind, files, root):
    if not 1 <= len(files) <= MAX_FORMAT_FILES or len(set(files)) != len(files):
        raise Invalid("Expected distinct, explicitly authorized files")
    for path in files:
        allowed_path(path)
    java = kind == "java-format"
    if java:
        if not all(path.startswith("backend/src/") and path.endswith(".java") for path in files):
            raise Invalid("Java formatting requires scoped Java files")
    elif kind not in {"format", "lint"} or not all(
        path.startswith("frontend/") and not path.startswith("frontend/src/generated/")
        and Path(path).suffix in {".ts", ".tsx", ".js", ".jsx", ".css"} for path in files
    ):
        raise Invalid("Autofix requires scoped client source files")
    root = root.resolve()
    for path in files:
        target = root / path
        if target.resolve() != target or not target.is_file():
            raise Invalid(f"Cannot format a missing or linked file: {path}")
        subprocess.run(["git", "ls-files", "--error-unmatch", "--", path], cwd=root,
                       check=True, stdout=subprocess.DEVNULL)
    if java:
        subprocess.run(["bash", "./mvnw", "-B", spotless_selector(files, root), "spotless:apply"],
                       cwd=root / "backend", check=True)
        return
    tool = (["node_modules/prettier/bin/prettier.cjs", "--write"] if kind == "format"
            else ["node_modules/eslint/bin/eslint.js", "--fix", "--fix-type", "layout"])
    subprocess.run(["node", *tool, "--", *(path.removeprefix("frontend/") for path in files)],
                   cwd=root / "frontend", check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["autofix"])
    parser.add_argument("--kind", required=True, choices=["format", "lint", "java-format"])
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    try:
        autofix(args.kind, args.files, Path(__file__).resolve().parents[2])
    except (Invalid, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Autofix stopped: {error}\n")


if __name__ == "__main__":
    main()
