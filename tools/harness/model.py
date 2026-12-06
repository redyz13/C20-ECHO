"""Deterministic contracts shared by the trusted controller and its tests."""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath


class Invalid(ValueError):
    """A missing or incompatible input must stop the transition."""


class InvalidSchema(Invalid):
    """A reply does not have the required fields, types or bounds."""


class InvalidJSON(Invalid):
    def __init__(self, kind, message):
        self.kind = kind
        super().__init__(message)


class IndependentScopeViolation(Invalid):
    def __init__(self, paths):
        self.paths = sorted(paths)
        super().__init__(f"Independent test lacks approved publication lineage: {self.paths[0]}")


SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
TC = re.compile(r"(?<![\w.])TC_\d+\.\d+(?![\w.]\d|\w)")
REQUIREMENT = re.compile(r"\b(?:RF|RNF)_[A-Z]+_\d+\b")
INCREMENTAL_ID = re.compile(r"\bIV_[1-9]\d*_[a-f0-9]{16}\b")
PRODUCT_REQUIREMENT = re.compile(r"\[PRODUCT:((?:RF|RNF)_[A-Z]+_\d+)\]")
BROWSER_FIXTURES = "frontend/tests/independent/fixtures/"
MEDIA_PREFIX = "frontend/tests/independent/media/"
MEDIA_TEST = re.compile(re.escape(MEDIA_PREFIX) + r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}\.media\.mjs")
BROWSERS = {"chrome", "firefox"}
EXECUTABLE_TEST_SUFFIXES = (".java", ".ts", ".tsx", ".js", ".jsx")
INCREMENTAL_FIELDS = ("requirement", "criterion", "scope", "test", "observation", "remaining")
BROWSER_FIELDS = ("engines", "route", "widths", "region", "visible")
SCOPE = (
    "frontend/app/", "frontend/src/", "frontend/components/", "frontend/tests/",
    "backend/src/main/java/", "backend/src/main/resources/db/migration/",
    "backend/src/test/java/", "backend/src/test/resources/",
)
API_CONTRACT = "contracts/openapi.yaml"
GENERATED_CLIENT = "frontend/src/generated/"
FRONT_INDEPENDENT = "frontend/tests/independent/"
BACK_TEST = "backend/src/test/"
PROTECTED_SUFFIXES = (".json", ".yml", ".yaml", ".xml", ".sh", ".ps1", ".cmd")
DEPENDENCY_KINDS = {"functional", "implementation", "contract", "integration", "scope"}
TEXT_LIMIT = 3_000
LIST_LIMIT = 80
TRIAGE_LIMIT = 150
ORACLE_TEXT_LIMIT = 1_500
ORACLE_RECEIPT_LIMIT = 24_000
TEST_FILE_LIMIT = 6
TEST_FILE_BYTES = 75_000
TEST_FILE_PROTOCOL = "ECHO-TEST-FILES/1"
TEST_FILE_PREFIX = "ECHO-FILE "
TEST_FILE_END = "ECHO-END-FILE"
TEST_FILES_END = "ECHO-END"
TEST_DIFF_LIMIT = 300
COVERAGE_ADDITION_LIMIT = 400
PATH_LIMIT = 240
PLAN_STATUSES = {"READY_FOR_APPROVAL", "BLOCKED"}
PLAN_BLOCKED_FIELDS = ("schema", "status", "summary")
PLAN_READY_FIELDS = (*PLAN_BLOCKED_FIELDS, "references", "scope", "independent_scope",
                     "implementation", "acceptance", "verification", "cases", "risk", "incremental_checks")
ORACLE_RESPONSE_FIELDS = ("id", "source", "setup", "action", "expected")
TRIAGE_FIELDS = ("id", "kind", "confidence", "reference", "evidence", "files")
CONFIDENCES = {"HIGH", "LOW"}
VERDICT_FIELDS = ("verdict", "references", "evidence")
VERDICTS = {"PASS", "CHANGES_REQUESTED", "INCONCLUSIVE"}
DIAGNOSES = {
    "IMPLEMENTATION_DEFECT", "TEST_DEFECT", "INCONCLUSIVE", "INFRASTRUCTURE", "POLICY",
}


def canonical(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def object_json(text):
    """An agent supplies exactly one JSON object. Reject ambiguous duplicate keys."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InvalidJSON("syntax", "Duplicate JSON key")
            result[key] = value
        return result

    def invalid_constant(_):
        raise InvalidJSON("syntax", "Non-finite numbers are not valid JSON")

    if not isinstance(text, str):
        raise InvalidJSON("transport", "Expected JSON text")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        raise InvalidJSON("transport", "JSON contains invalid Unicode") from None
    if size > 2_000_000:
        raise InvalidJSON("size", "JSON exceeds 2000000 UTF-8 bytes")
    text = text.strip(" \t\r\n")
    if not text:
        raise InvalidJSON("empty", "JSON response is empty")
    try:
        data = json.loads(text, object_pairs_hook=unique, parse_constant=invalid_constant)
    except Invalid:
        raise
    except json.JSONDecodeError as error:
        if error.msg == "Extra data":
            raise InvalidJSON("transport", "Expected one JSON object with no trailing content") from None
        tail = text[error.pos:]
        partial_literal = tail in {"t", "tr", "tru", "f", "fa", "fal", "fals", "n", "nu", "nul"}
        if error.pos == len(text) or error.msg.startswith("Unterminated string") or partial_literal:
            raise InvalidJSON("incomplete", "JSON ended before the object was complete") from None
        raise InvalidJSON("syntax", f"Invalid JSON at line {error.lineno}, column {error.colno}") from None
    except (ValueError, RecursionError) as error:
        raise InvalidJSON("syntax", "Invalid JSON value or nesting") from error
    if not isinstance(data, dict):
        raise InvalidSchema("Expected one JSON object")
    return data


def check_path(path):
    if not isinstance(path, str) or not re.fullmatch(rf"[A-Za-z0-9_.\-/]{{1,{PATH_LIMIT}}}", path):
        raise Invalid("Invalid Git path")
    parts = PurePosixPath(path).parts
    if not parts or ".." in parts or path != "/".join(parts) or path.startswith("/"):
        raise Invalid("Noncanonical Git path")
    if any(part.startswith(".") or part.casefold() in {"node_modules", "target", "dist", "build"} for part in parts):
        raise Invalid("Hidden or generated path")
    return path


def independent(path):
    return (
        path.startswith(FRONT_INDEPENDENT)
        or path.startswith(BACK_TEST) and "/independent/" in path
    )


def allowed_path(path, is_independent=False):
    check_path(path)
    if independent(path) != is_independent:
        raise Invalid(f"Path belongs to a different authority: {path}")
    if path == API_CONTRACT and not is_independent:
        return
    if not path.startswith(SCOPE):
        raise Invalid(f"Protected or out-of-project path: {path}")
    if path.endswith(PROTECTED_SUFFIXES):
        if not (is_independent and "/fixtures/" in path and path.endswith(".json")):
            raise Invalid(f"Configuration or executable tool is protected: {path}")


def path_authority():
    return {
        "scope": f"Exact files under {', '.join(SCOPE)} excluding every independent path. {API_CONTRACT} is allowed. "
                 f"Files under {GENERATED_CLIENT} are derived outputs only when {API_CONTRACT} changes.",
        "independent_scope": f"Tester only. Frontend: {FRONT_INDEPENDENT}<name>.test.tsx. "
                             f"Backend: {BACK_TEST}java/<package>/independent/<Name>Test.java; "
                             f"{BACK_TEST}resources/independent/fixtures/<name>.json for resources; "
                             f"{BROWSER_FIXTURES}<name>.browser.json for controller-managed browser fixtures; "
                             f"{MEDIA_PREFIX}<name>.media.mjs for authenticated browser media suites. "
                             "Ordinary JSON resources are not executable tests.",
        "protected": f"Reject suffixes {', '.join(PROTECTED_SUFFIXES)} except canonical OpenAPI and independent "
                     "JSON under /fixtures/. Use canonical paths without hidden or generated build directories. "
                     "Everything outside the listed source roots is protected.",
    }


def snapshot(issue, baseline, policy):
    return {
        "issue": issue["number"],
        "issue_hash": digest([issue["title"], issue.get("body") or ""]),
        "baseline": baseline,
        "policy": policy,
    }


def require_fields(data, fields, label="response"):
    if not isinstance(data, dict):
        raise InvalidSchema(f"{label} must be a JSON object")
    missing = [field for field in fields if field not in data]
    extra = sorted(set(data) - set(fields))
    # Report keys, never untrusted values. Bound and sanitize names before
    # copying the diagnostic to task.json or the public issue ledger.
    names = [name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", name)
             else "<nonstandard key>" for name in extra[:12]]
    detail = ", ".join(names) + (f" (+{len(extra) - 12} more)" if len(extra) > 12 else "")
    if missing:
        unexpected = f"; unexpected fields: {detail}" if extra else ""
        raise InvalidSchema(f"{label} is missing required fields: {', '.join(missing)}{unexpected}")
    if extra:
        raise InvalidSchema(f"{label} has unexpected fields: {detail}; must contain only: {', '.join(fields)}")


def require_text(value, field, limit=TEXT_LIMIT):
    if not isinstance(value, str):
        raise InvalidSchema(f"{field} must be a string")
    if not value.strip():
        raise InvalidSchema(f"{field} must contain non-whitespace text")
    if len(value) > limit:
        raise InvalidSchema(f"{field} exceeds {limit} characters (received {len(value)})")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise InvalidSchema(f"{field} contains invalid Unicode") from None
    return value


def require_list(value, field, limit=LIST_LIMIT, minimum=0):
    if not isinstance(value, list):
        raise InvalidSchema(f"{field} must be an array")
    if len(value) > limit:
        raise InvalidSchema(f"{field} exceeds {limit} entries (received {len(value)})")
    if len(value) < minimum:
        raise InvalidSchema(f"{field} must contain at least {minimum} entries")
    return value


def require_choice(value, field, choices):
    if not isinstance(value, str):
        raise InvalidSchema(f"{field} must be a string")
    if value not in choices:
        raise InvalidSchema(f"{field} must be one of {', '.join(sorted(choices))}")
    return value


def require_distinct_strings(items, field):
    for index, item in enumerate(items):
        if not isinstance(item, str):
            raise InvalidSchema(f"{field}[{index}] must be a string")
    if len(items) != len(set(items)):
        raise InvalidSchema(f"{field} must not contain duplicates")
    return items


def plan(data, expected, issue_dependencies, required_cases, valid_refs, *, response=False):
    if "status" not in data:
        raise InvalidSchema("Plan is missing required field: status")
    status = require_choice(data["status"], "status", PLAN_STATUSES)
    fields = PLAN_BLOCKED_FIELDS if status == "BLOCKED" else PLAN_READY_FIELDS
    if response:
        require_fields(data, fields, "Plan response")
    if type(data.get("schema")) is not int:
        raise InvalidSchema("schema must be the integer 1")
    if data["schema"] != 1:
        raise InvalidSchema("schema must equal 1")
    require_text(data.get("summary"), "summary")
    if status == "BLOCKED":
        return {**{key: data[key] for key in fields}, "snapshot": expected}
    for field in ("implementation", "acceptance", "risk"):
        for index, item in enumerate(require_list(data.get(field), field, minimum=1)):
            require_text(item, f"{field}[{index}]")
    for field, role in (("scope", False), ("independent_scope", True)):
        paths = require_distinct_strings(require_list(data.get(field), field, minimum=1), field)
        for index, path in enumerate(paths):
            try:
                allowed_path(path, role)
            except Invalid as error:
                raise Invalid(f"{field}[{index}]: {str(error).split(':', 1)[0]}") from None
    if any(path.startswith(GENERATED_CLIENT) for path in data["scope"]) and API_CONTRACT not in data["scope"]:
        raise Invalid("Generated client scope requires the OpenAPI contract")
    refs = require_distinct_strings(require_list(data.get("references"), "references"), "references")
    if set(refs) != set(valid_refs):
        raise Invalid("references must match the Issue IDs in task.json.references")
    cases = require_distinct_strings(require_list(data.get("cases"), "cases"), "cases")
    if any(not TC.fullmatch(item) for item in cases):
        raise Invalid("cases must contain exact TCS IDs")
    if not set(required_cases).issubset(cases):
        raise Invalid("cases must include every ID in task.json.required_cases")
    require_text(data.get("verification"), "verification")
    return {**{key: data[key] for key in fields if key in data}, "snapshot": expected, "dependencies": issue_dependencies}


def media_test_path(path):
    return isinstance(path, str) and MEDIA_TEST.fullmatch(path) is not None


def browser_fixture_path(path):
    return path.startswith(BROWSER_FIXTURES) and path.endswith(".browser.json") and "/" not in path[len(BROWSER_FIXTURES):]


def browser_settings(value):
    require_fields(value, BROWSER_FIELDS, "browser")
    engines = require_distinct_strings(require_list(value["engines"], "browser.engines", 2, 1), "browser.engines")
    if not set(engines) <= BROWSERS:
        raise Invalid("browser.engines may contain only chrome and firefox")
    route = require_text(value["route"], "browser.route", PATH_LIMIT)
    if not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*", route):
        raise Invalid("browser.route must be an absolute export route ending in /, without query or fragment")
    widths = require_list(value["widths"], "browser.widths", 8, 2)
    if any(type(width) is not int or not 240 <= width <= 2400 for width in widths) or len(set(widths)) != len(widths):
        raise Invalid("browser.widths must contain distinct integer viewport widths between 240 and 2400")
    require_text(value["region"], "browser.region", PATH_LIMIT)
    for index, selector in enumerate(require_list(value["visible"], "browser.visible", 8, 1)):
        require_text(selector, f"browser.visible[{index}]", PATH_LIMIT)
    return value


def incremental_checks(plan, values):
    required = set(plan["additional_verification"])
    checks = {}
    fixtures = set()
    for index, entry in enumerate(require_list(values, "incremental_checks", 20)):
        label = f"incremental_checks[{index}]"
        fields = (*INCREMENTAL_FIELDS, "browser") if isinstance(entry, dict) and "browser" in entry else INCREMENTAL_FIELDS
        require_fields(entry, fields, label)
        requirement = require_text(entry["requirement"], f"{label}.requirement")
        if requirement not in required:
            raise Invalid(f"{label}.requirement must be in task.json.additional_verification")
        criterion = entry["criterion"]
        if type(criterion) is not int or not 1 <= criterion <= len(plan["acceptance"]):
            raise Invalid(f"{label}.criterion must be a 1-based approved acceptance criterion")
        paths = require_distinct_strings(require_list(entry["scope"], f"{label}.scope", minimum=1), f"{label}.scope")
        if not set(paths) <= set(plan["scope"]):
            raise Invalid(f"{label}.scope must be contained in the exact application scope")
        test = require_text(entry["test"], f"{label}.test", PATH_LIMIT)
        allowed_path(test, True)
        if test not in plan["independent_scope"]:
            raise Invalid(f"{label}.test must be an authorized independent test file")
        browser = browser_fixture_path(test)
        if browser != ("browser" in entry) or (not browser and not (test.endswith(EXECUTABLE_TEST_SUFFIXES) or media_test_path(test))):
            raise Invalid(f"{label}.test must be an executable test or a *.browser.json fixture with browser settings")
        if browser:
            browser_settings(entry["browser"])
            if test in fixtures:
                raise Invalid("Each browser fixture must belong to one incremental check")
            fixtures.add(test)
        require_text(entry["observation"], f"{label}.observation", 1000)
        require_text(entry["remaining"], f"{label}.remaining", 1000)
        snapshot = plan["snapshot"]
        fingerprint = digest([snapshot["baseline"], plan["acceptance"][criterion - 1], entry])[:16]
        key = f"IV_{snapshot['issue']}_{fingerprint}"
        if key in checks:
            raise Invalid("Duplicate incremental check")
        checks[key] = {"id": key, **entry}
    if {entry["requirement"] for entry in checks.values()} != required:
        raise Invalid("Supply at least one incremental check for each additional verification requirement")
    if {path for path in plan["independent_scope"] if browser_fixture_path(path)} != fixtures:
        raise Invalid("Every authorized browser fixture needs an incremental check")
    return list(checks.values())


def layout_passes(observed, width):
    sizes = {"viewport", "documentWidth", "documentContent", "regionWidth", "regionContent"}
    return (isinstance(observed, dict) and set(observed) == sizes | {"visible"}
            and all(type(observed[key]) is int and observed[key] > 0 for key in sizes)
            and observed["viewport"] == width and observed["visible"] is True
            and observed["documentWidth"] <= width
            and observed["documentContent"] <= observed["documentWidth"]
            and observed["regionContent"] <= observed["regionWidth"])


def browser_passes(result):
    if not isinstance(result, dict) or set(result) != {"engine", "version", "route", "widths", "measurements"}:
        return False
    widths, measurements = result["widths"], result["measurements"]
    return (isinstance(result["engine"], str) and result["engine"] in BROWSERS
            and isinstance(result["version"], str) and bool(result["version"].strip())
            and isinstance(widths, list) and 2 <= len(widths) <= 8 and isinstance(measurements, list)
            and len(widths) == len(measurements)
            and all(layout_passes(value, width) for value, width in zip(measurements, widths)))


def browser_fixture(check):
    return {"id": check["id"], "browser": check["browser"]}


def issue_verification(plan):
    checks = plan.get("incremental_checks", [])
    if plan["additional_verification"] and not checks:
        raise Invalid("Refresh and approve the plan with explicit incremental checks before verification")
    return {"prescribed_cases": plan["cases"], "incremental_checks": checks,
            "product_requirements_open": plan["additional_verification"]}


def dependencies(body):
    match = re.search(r"(?ms)^### Dependencies\s*\n(.*?)(?=^### |\Z)", body)
    if not match:
        return []
    lines = match.group(1).strip()
    if lines.casefold() in {"", "_no response_", "none"}:
        return []
    result = []
    for line in lines.splitlines():
        found = re.fullmatch(r"\s*(?:-\s+)?([a-z]+)\s+#([1-9]\d*)\s*", line)
        if not found or found[1] not in DEPENDENCY_KINDS:
            raise Invalid("Dependencies must use one 'kind #123' per line")
        kind, number = found[1], int(found[2])
        if number in {entry["issue"] for entry in result}:
            raise Invalid("Issue dependency repeated")
        result.append({"kind": kind, "issue": number})
    return result


def authorize_approval(command, permitted, available, current):
    match = re.fullmatch(r"/echo approve ([a-f0-9]{64})", command.strip())
    if not match or not permitted:
        raise Invalid("Approval requires repository write access and an exact plan digest")
    selected = available.get(match[1])
    if (selected is None or digest(selected) != match[1]
            or selected.get("snapshot") != current or selected.get("status") != "READY_FOR_APPROVAL"):
        raise Invalid("The approved plan is unavailable, blocked, or stale")
    return match[1], selected


def extend_scope(command, active):
    parts = command.split()
    if len(parts) < 4 or parts[:3] != ["/echo", "extend", active["hash"]]:
        raise Invalid("Scope extension must identify the active plan and exact paths")
    paths = parts[3:]
    scope = active["plan"]["scope"]
    if len(paths) > 8 or len(scope) + len(paths) > 80 or len(set(scope + paths)) != len(scope) + len(paths):
        raise Invalid("Scope extension is oversized or repeats an approved path")
    for path in paths:
        allowed_path(path)
        if path.startswith(GENERATED_CLIENT):
            raise Invalid("Authorize the OpenAPI contract to regenerate the client")
    return {**active["plan"], "scope": sorted(scope + paths)}


def scope_keys(frozen):
    paths = frozen["scope"] + frozen["independent_scope"]
    return {API_CONTRACT if path.startswith(GENERATED_CLIENT) else path.casefold() for path in paths}


def enforce_diff(changes, scopes, independent_lineage):
    """GitHub file records include both paths of a rename and may be paginated."""
    if not changes or len(changes) >= 300:
        raise Invalid("Empty or oversized pull request")
    contract_change = API_CONTRACT in scopes and any(
        change.get("filename") == API_CONTRACT and change.get("status") in {"added", "modified"}
        for change in changes
    )
    violations = set()
    for change in changes:
        names = {change.get("filename"), change.get("previous_filename", change.get("filename"))}
        for name in names:
            allowed_path(name, independent(name) if isinstance(name, str) else False)
            if independent(name):
                if change.get("status") in {"renamed", "copied"} or len(names) != 1:
                    raise Invalid(f"Independent test cannot be renamed or copied: {name}")
                if name not in independent_lineage or change.get("status") == "removed":
                    violations.add(name)
            elif name.startswith(GENERATED_CLIENT):
                if not contract_change or not name.endswith(".ts"):
                    raise Invalid("Generated client changes require a change to the approved OpenAPI contract")
            elif name not in scopes:
                raise Invalid(f"Application change outside the exact approved plan: {name}")
    if violations:
        raise IndependentScopeViolation(violations)


def reports(files, outcomes, *, allow_empty=False):
    """Aggregate named suites and refuse invisible, duplicated or ambiguous results."""
    cases = {}
    if set(files) != set(outcomes) or not files:
        raise Invalid("Missing runner outcome")
    for suite, paths in files.items():
        if not paths:
            raise Invalid(f"No JUnit report for {suite}")
        suite_items = {}
        for path in sorted(paths, key=str):
            with Path(path).open("rb") as stream:
                payload = stream.read(10_000_001)
            if len(payload) > 10_000_000:
                raise Invalid(f"Unsupported JUnit XML in {suite}")
            xml = payload.decode("utf-8-sig")
            if re.search(r"<!DOCTYPE|<!ENTITY", xml, re.I):
                raise Invalid(f"Unsupported JUnit XML in {suite}")
            root = ET.fromstring(xml)
            if root.tag not in {"testsuite", "testsuites"}:
                raise Invalid("Invalid JUnit root")
            groups = [(group, group.findall("testcase")) for group in root.iter("testsuite")]
            observed = sum(len(children) for _, children in groups)
            if observed != sum(1 for _ in root.iter("testcase")):
                raise Invalid("JUnit test case is outside its suite")
            if not observed and any(
                int(node.get(field, "0")) != 0
                for node in root.iter() if node.tag in {"testsuite", "testsuites"}
                for field in ("tests", "errors", "failures", "skipped")
            ):
                raise Invalid("Empty JUnit report declares test executions or outcomes")
            for group, children in groups:
                if children and group.get("tests") is not None and int(group.attrib["tests"]) != len(children):
                    raise Invalid("Incomplete JUnit test suite")
                for case in children:
                    name = require_text(case.get("name"), "test name", 500)
                    clazz = case.get("classname") or group.get("name") or ""
                    key = f"{suite}::{clazz}::{name}"
                    if key in suite_items:
                        raise Invalid(f"Duplicate test identity in {suite}")
                    flags = [node for node in case if node.tag in {"failure", "error", "skipped"}]
                    if len({node.tag for node in flags}) > 1:
                        raise Invalid("Conflicting JUnit outcomes")
                    status = flags[0].tag if flags else "pass"
                    details = "\n".join((node.get("message", "") + "\n" + (node.text or ""))[:1800]
                                        for node in flags)[:3000]
                    entry = {"id": key, "status": status, "details": details,
                             "file": case.get("file") or group.get("file"),
                             "tcs": sorted(set(TC.findall(name))),
                             "requirements": sorted(set(REQUIREMENT.findall(name)))}
                    if ids := sorted(set(INCREMENTAL_ID.findall(name))):
                        entry["incremental_checks"] = ids
                        entry["tcs"] = []
                        entry["requirements"] = []
                    elif full := sorted(set(PRODUCT_REQUIREMENT.findall(name))):
                        entry["product_requirements"] = full
                    if suite == "frontend-browser" and status == "pass":
                        browser = object_json(case.findtext("system-out") or "")
                        if not ids or not browser_passes(browser):
                            raise Invalid("Passing browser result lacks passing measured layout")
                        entry["browser"] = browser
                    suite_items[key] = entry
        failures = any(case["status"] in {"failure", "error"} for case in suite_items.values())
        outcome = outcomes[suite]
        if ((not suite_items and not allow_empty) or outcome not in (0, 1, None)
                or (outcome is not None and failures != (outcome == 1))):
            raise Invalid(f"Runner/report mismatch in {suite}")
        cases.update(suite_items)
    return cases


def missing_obligations(cases, tcs, requirements):
    observed_cases = set()
    observed_requirements = set()
    for entry in cases.values():
        if entry["status"] == "pass" and not entry.get("incremental_checks") and independent(entry.get("file") or ""):
            observed_cases.update(entry["tcs"])
            observed_requirements.update(entry.get("requirements", []))
    return sorted((set(tcs) - observed_cases) | (set(requirements) - observed_requirements))


def guard_product_claims(cases, plan):
    if plan.get("incremental_checks") and any(
            case.get("file") in plan["independent_scope"] and case.get("product_requirements")
            for case in cases.values()):
        raise Invalid("An incremental test cannot claim product requirement acceptance")


def missing_issue_obligations(cases, tcs, checks):
    absent = set(missing_obligations(cases, tcs, []))
    for check in checks:
        passing = [case for case in cases.values() if case.get("status") == "pass"
                   and case.get("file") == check["test"] and check["id"] in case.get("incremental_checks", [])]
        if browser := check.get("browser"):
            observed = {item["engine"] for case in passing if case["id"].startswith("frontend-browser::")
                        and browser_passes(item := case.get("browser"))
                        and item["route"] == browser["route"] and item["widths"] == browser["widths"]}
            if set(browser["engines"]) <= observed:
                continue
        elif passing:
            continue
        absent.add(check["id"])
    return sorted(absent)


def coverage_additions(before, after):
    """Keep every original line unchanged and in order, even inside Java classes."""
    prior = iter(before.splitlines(keepends=True))
    expected = next(prior, None)
    count = 0
    for line in after.splitlines(keepends=True):
        if line == expected:
            expected = next(prior, None)
        else:
            count += 1
    if expected is not None or not count:
        raise Invalid("Coverage additions must preserve all existing test lines")
    return count


def coverage_progress(before, after, targets, files, checks=()):
    if any(after.get(key) != case for key, case in before.items()):
        raise Invalid("A prior passing test changed or disappeared during coverage replay")
    if any(case["status"] != "pass" for case in after.values()):
        raise Invalid("Coverage replay must remain green")
    added = {key: case for key, case in after.items() if key not in before and case.get("file") in files}
    tcs = [item for item in targets if TC.fullmatch(item)]
    incremental = [check for check in checks if check["id"] in targets]
    if set(targets) != set(tcs) | {check["id"] for check in incremental}:
        raise Invalid("Coverage replay targets must be approved TCS cases or incremental checks")
    resolved = set(targets) - set(missing_issue_obligations(added, tcs, incremental))
    if not resolved:
        raise Invalid("No missing obligation has a new passing independent execution")
    return sorted(resolved)


def decide(cases, classification, target_paths, citations):
    failures = {key for key, value in cases.items() if value["status"] in {"failure", "error", "skipped"}}
    require_fields(classification, ("failures",), "Triage response")
    claims = require_list(classification["failures"], "failures", TRIAGE_LIMIT)
    seen = set()
    normalized = []
    for index, claim in enumerate(claims):
        field = f"failures[{index}]"
        require_fields(claim, TRIAGE_FIELDS, field)
        identifier = claim["id"]
        if not isinstance(identifier, str):
            raise Invalid(f"{field}.id must be a string")
        if identifier not in failures or identifier in seen:
            raise Invalid(f"{field}.id must identify a failed, errored or skipped task.json.test_results entry exactly once")
        seen.add(identifier)
        case = cases[identifier]
        kind = require_choice(claim["kind"], f"{field}.kind", DIAGNOSES)
        confidence = require_choice(claim["confidence"], f"{field}.confidence", CONFIDENCES)
        evidence = require_text(claim["evidence"], f"{field}.evidence")
        reference = require_text(claim["reference"], f"{field}.reference")
        if reference not in citations:
            raise Invalid(f"{field}.reference must be a verbatim path from task.json.citations")
        paths = require_distinct_strings(require_list(claim["files"], f"{field}.files"), f"{field}.files")
        for path_index, path in enumerate(paths):
            try:
                check_path(path)
            except Invalid as error:
                raise Invalid(f"{field}.files[{path_index}]: {error}") from None
        if case["status"] == "skipped" or confidence != "HIGH":
            kind = "INCONCLUSIVE"
        if kind == "TEST_DEFECT" and (not paths or not set(paths) <= set(target_paths) or case.get("file") not in paths):
            kind = "INCONCLUSIVE"
        normalized.append({"id": identifier, "kind": kind, "files": paths, "evidence": evidence, "reference": reference})
    if seen != failures:
        raise Invalid("failures must diagnose each observed failure exactly once")
    kinds = {item["kind"] for item in normalized}
    if kinds & {"POLICY", "INFRASTRUCTURE"}:
        route = "HUMAN_REVIEW"
    elif "TEST_DEFECT" in kinds:
        route = "TEST_REPAIR"
    elif "IMPLEMENTATION_DEFECT" in kinds:
        route = "IMPLEMENTATION_REPAIR"
    else:
        route = "HUMAN_REVIEW" if kinds else "ALL_PASS"
    return route, normalized


def repair_progress(before, after, targets):
    if not set(before) <= set(after):
        raise Invalid("A prior test disappeared")
    for key, result in after.items():
        if result["status"] in {"failure", "error", "skipped"}:
            previous = before.get(key)
            if previous is None or previous["status"] == "pass" or result["status"] == "skipped":
                raise Invalid("Repair introduced a failure or skip")
    resolved = sorted(key for key in targets if key in before
                      and before[key]["status"] in {"failure", "error"}
                      and after[key]["status"] == "pass")
    if not resolved:
        raise Invalid("No targeted failure passed after repair")
    return resolved


CHECK_EXIT_CLAIM = re.compile(r"(?im)^(?:The )?([a-z][a-z0-9_-]*) CI check failed with exit code ([1-9]\d{0,2})\b")


def replay_observation(replay):
    """Derive check and execution outcomes from the authenticated replay."""
    green = replay["green"]
    checks = replay["check_exit_codes"]
    executions = replay["test_executions"]
    counts = dict.fromkeys(("pass", "failure", "error", "skipped"), 0)
    if (type(green) is not bool or not isinstance(checks, dict) or not checks
            or not isinstance(executions, dict) or not executions
            or any(type(code) is not int or not 0 <= code <= 255 for code in checks.values())):
        raise Invalid("Replay lacks complete check or execution evidence")
    for execution in executions.values():
        status = execution.get("status") if isinstance(execution, dict) else None
        if not isinstance(status, str) or status not in counts:
            raise Invalid("Replay contains an invalid test execution outcome")
        counts[status] += 1
    failed_checks = {name: code for name, code in checks.items() if code != 0}
    if green != (not failed_checks and not any(counts[state] for state in ("failure", "error", "skipped"))):
        raise Invalid("Replay green status conflicts with its checks or executions")
    return {"green": green, "failed_check_exit_codes": failed_checks, "execution_counts": counts}


def validate_verdict(data, judgement, citations, replay=None):
    require_fields(data, VERDICT_FIELDS, "Verdict response")
    verdict = require_choice(data["verdict"], "verdict", judgement)
    require_text(data["evidence"], "evidence")
    references = require_distinct_strings(require_list(data["references"], "references", minimum=1), "references")
    for index, reference in enumerate(references):
        if reference not in citations:
            raise Invalid(f"references[{index}] must be a verbatim path from task.json.citations")
    if replay is not None:
        replay_observation(replay)
        for check, code in CHECK_EXIT_CLAIM.findall(data["evidence"]):
            if replay["check_exit_codes"].get(check.lower()) != int(code):
                raise Invalid("The CI exit-code claim in evidence conflicts with task.json.current_replay")
    return verdict


def response_contract(role, material):
    text = f"JSON string containing non-whitespace text, maximum {TEXT_LIMIT} characters"
    array = f"array of distinct strings, maximum {LIST_LIMIT} entries"
    if role == "planner":
        return {
            "fields_by_status": {"BLOCKED": PLAN_BLOCKED_FIELDS, "READY_FOR_APPROVAL": PLAN_READY_FIELDS},
            "schema": "integer 1", "status": sorted(PLAN_STATUSES), "summary_and_verification": text,
            "implementation_acceptance_risk": f"arrays of 1–{LIST_LIMIT} strings, each a {text}",
            "scope_and_independent_scope": f"nonempty {array}; exact canonical Git paths up to {PATH_LIMIT} characters within task.json.path_authority",
            "references": f"{array}; same IDs as task.json.references",
            "cases": f"{array}; include task.json.required_cases and add only applicable registered TCS IDs from task.json.allowed_cases",
            "incremental_checks": {"fields": INCREMENTAL_FIELDS, "max_entries": 20,
                "requirement": "Use only IDs in task.json.additional_verification, at least one check per ID. "
                               "If that array is empty, incremental_checks must be [].",
                "criterion": "1-based index into acceptance", "scope": "nonempty subset of scope",
                "test": f"one exact independent_scope path ending in {', '.join(EXECUTABLE_TEST_SUFFIXES)}, "
                        f"or one {BROWSER_FIXTURES}<name>.browser.json with the browser object. "
                        f"Use {MEDIA_PREFIX}<name>.media.mjs for browser media, without layout settings. "
                        "Do not use directories, documentation, reports, ordinary JSON resource fixtures or helper data as tests. "
                        "For executable tests omit browser; each browser fixture belongs to one incremental check.",
                "observation_and_remaining": "nonblank text up to 1000 characters each",
                "browser": f"Optional settings {BROWSER_FIELDS} for a *.browser.json file in {BROWSER_FIXTURES}. "
                           "Use chrome, firefox or both, route starting and ending with /, 2–8 distinct integer widths between 240 and 2400, "
                           "one region CSS selector and 1–8 visible CSS selectors. Each selector is at most 240 characters."},
            "blocked_example": {"schema": 1, "status": "BLOCKED", "summary": "The required interface is unspecified."},
            "envelope_rules": "Return exactly the fields for the chosen status, no snapshot, dependencies, "
                              "context, implementation_context, additional_verification, hash or generated incremental IDs. "
                              "The controller attaches metadata after validation.",
            "incremental_example": {"requirement": next(iter(material.get("additional_verification", [])), "<additional_verification ID>"),
                "criterion": 1, "scope": ["backend/src/main/java/org/c20/echo/Example.java"],
                "test": "backend/src/test/java/org/c20/echo/independent/ExampleTest.java",
                "observation": "Observable behavior of the increment.", "remaining": "Product-level workflow verification remains open."},
            "example_note": "Illustrative shape only; replace paths, requirement, criterion and observations with actual task evidence.",
        }
    if role == "tester" and material.get("mode") == "oracle":
        return {
            "fields": ["oracles"], "oracles": f"array of 1–{LIST_LIMIT} objects; each ID appears once",
            "entry_fields": ORACLE_RESPONSE_FIELDS,
            "id_and_source": "Use task.json.oracle_contract: every required ID, optional IDs only when useful, and one exact source path for that ID",
            "setup_action_expected": f"nonblank strings, at most {ORACLE_TEXT_LIMIT} characters each",
            "expectations": "Derive expected behavior from the cited source. Keep unspecified values unspecified.",
            "total": f"canonical JSON for all oracle entries must fit {ORACLE_RECEIPT_LIMIT} ASCII characters including escapes",
        }
    if role == "tester":
        actions = {
            "initial": "Create only new tests at the authorized unused paths.",
            "coverage": f"Add at most {COVERAGE_ADDITION_LIMIT} lines total. Preserve every original line and its order. Exercise the obligations in task.json.missing.",
            "repair": f"Change existing attributed tests only, at most {TEST_DIFF_LIMIT} added or removed lines total. Preserve the frozen expectations and prior valid executions.",
        }
        contract = {
            "mode_requirements": actions[material["mode"]],
            "fields": ["files"], "files": f"Controller-reconstructed map with 1–{TEST_FILE_LIMIT} exact paths from task.json.allowed_files",
            "envelope_rules": "Return exactly the framed file transport described below, not JSON. "
                              "The controller reconstructs the canonical files object. "
                              "No explanations, diffs, arrays, extra metadata or enclosing Markdown fences.",
            "file_transport": {
                "header": TEST_FILE_PROTOCOL, "file_start_prefix": TEST_FILE_PREFIX,
                "file_end": TEST_FILE_END, "response_end": TEST_FILES_END,
                "rules": "Start with the exact header on its own line. For each file you create or change, emit the prefix followed "
                         "by its exact authorized path, a newline, the complete raw source text (not JSON-escaped), "
                         "then the file_end marker on its own line. End with the response_end marker on its own line. "
                         "Use LF only. Do not duplicate paths or use delimiter lines inside source. "
                         "No text outside the framed response; the final LF is optional."
            },
            "values": f"complete nonblank UTF-8 file text; at most {TEST_FILE_BYTES} bytes per file; LF terminated, without CR or NUL",
            "expectations": "Assert an exact value only if the specification prescribes it or the test controls it through "
                            "an explicit fixture or input-to-output contract. For unspecified outputs, assert the approved "
                            "observable properties. Preserve supported expectations when repairing a test.",
            "restrictions": "Keep tests enabled. The controller supplies the frozen oracle digest.",
        }
        if material.get("allowed_files"):
            contract["file_transport"]["example"] = (
                f"{TEST_FILE_PROTOCOL}\n{TEST_FILE_PREFIX}{material['allowed_files'][0]}\n"
                f"<complete raw source text>\n{TEST_FILE_END}\n{TEST_FILES_END}\n"
            )
        return contract
    if role == "triage":
        return {
            "fields": ["failures"], "failures": f"array of at most {TRIAGE_LIMIT} objects; one per task.json.failed_executions key",
            "entry_fields": TRIAGE_FIELDS, "kind": sorted(DIAGNOSES), "confidence": sorted(CONFIDENCES),
            "id": "exact observed execution ID", "evidence": text,
            "reference": "one exact source path from task.json.citations",
            "files": f"{array} of repair target paths. For TEST_DEFECT include the exact failing independent file and "
                     "use only task.json.targets. Explain other evidence paths in evidence.",
            "routing": "Skipped, LOW-confidence and unsupported test diagnoses remain INCONCLUSIVE.",
        }
    contract = {"fields": VERDICT_FIELDS, "verdict": sorted(VERDICTS), "evidence": text,
                "references": f"nonempty {array}; copy paths verbatim from task.json.citations"}
    if material.get("citations"):
        contract["format_example"] = {"verdict": "INCONCLUSIVE", "references": material["citations"][:1],
                                      "evidence": "The available evidence does not establish one of the required observations."}
    if role == "test-repair-auditor":
        contract["evidence_scope"] = (
            "Give the independent semantic judgement. The controller records check outcomes from current_replay."
        )
    return contract


def candidate_key(pull, approval, policy, run):
    head, base = pull["head"]["sha"], pull["base"]["sha"]
    if not all(SHA.fullmatch(value) for value in (head, base, run["sha"])):
        raise Invalid("Invalid candidate SHA")
    if run["head"] != head or run["base"] != base:
        raise Invalid("Evidence is stale for the current merge candidate")
    return digest([pull["number"], head, base, run["sha"], approval, policy, run["id"], run["attempt"]])
