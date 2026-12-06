"""Build reproducible role context from the committed, extracted E.C.H.O. baseline."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import sys
import tempfile


GROUND = "docs/ground-truth"
SOURCES = "docs/sources"
# Keep the normal retrieval bound below the agent document transport bound.
# Preserve complete source slices and the existing manifest contract.
DEFAULT_CONTEXT_BYTES = 200 * 1024
REGISTER = "document-register.yaml"
MT = "traceability/mt.json"
TEST_ITEMS = "verification/tcs/test-items.md"
CASES = "verification/tcs/test-cases/"
SUBSYSTEMS = "architecture/sdd/subsystems/"
RNF = "requirements/rad/non-functional/requirements.md"
FACTORY = "architecture/dpd/abstract-factory.md"
STATE = "architecture/dpd/state.md"
SOURCE_MARKERS = frozenset({"Non specificato", "Nessuno", "N/D"})
ROLE_ALIASES = {
    "independent-tester": "tester",
    "defect-triage": "triage",
    "auditor": "test-repair-auditor",
    "specialist-reviewer": "reviewer",
}
VERIFICATION_ROLES = frozenset({"tester", "triage", "test-repair-auditor", "reviewer"})
ROLES = VERIFICATION_ROLES | {"planner", "implementer"}
DOCUMENTS = frozenset({"RAD", "SDD", "DPD", "MT", "TP", "TCS"})
STANDARDS = frozenset({"TECH_STACK", "CODING_CONVENTIONS", "DESIGN_SYSTEM"})
ID = re.compile(r"\b(?:R(?:N)?F_[A-Z]+_\d+|UC_[A-Z]+|SC_[A-Z]+_\d+|DG_\d+|TI_\d+|TC_\d+\.\d+|KI_[A-Z]+_\d+|(?:SD|SCD)\d+)\b")
MD_LINK = re.compile(r"\]\(([^ )]+)\)")
PIPE_ROW = re.compile(r"^\|\s*([^|]+?)\s*\|")
ITEM_HEADING = re.compile(r"^## (TI_\d+)\b")
CASE_RANGE = re.compile(r"\bTC_(\d+)\.(\d+)\s*[–−-]\s*TC_(\d+)\.(\d+)\b")
FACTORY_REQUIREMENTS = frozenset({
    "RF_GA_1", "RF_GA_3", "RF_GA_4", "RF_GA_6", "RF_GU_1", "RF_GU_2",
    "RF_SE_2", "RF_SE_3", "RF_SE_5", "RNF_I_1", "RNF_IN_1", "RNF_IN_2", "RNF_IN_3",
})
STATE_REQUIREMENTS = frozenset({"RF_GC_3", "RF_GC_4", "RF_SE_1", "RNF_A_2"})


class ContextError(ValueError):
    """Invalid baseline, scope, or evidence."""


def require(condition, message):
    if not condition:
        raise ContextError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def unique_mapping(pairs):
    mapping = {}
    for key, value in pairs:
        require(key not in mapping, f"Duplicate key: {key}")
        mapping[key] = value
    return mapping


def load_json(text):
    return json.loads(text, object_pairs_hook=unique_mapping)


def parse_register(text):
    """Accept the register v3 mapping/scalar subset, never YAML aliases or tags."""
    data = {}
    stack = [data]
    previous_level = -1
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"( *)([A-Za-z_][A-Za-z0-9_]*):(?: (.+))?", line)
        require(match is not None, f"Unsupported register syntax at line {line_number}")
        indentation, key, scalar = match.groups()
        level = len(indentation) // 2
        require(len(indentation) % 2 == 0 and level <= previous_level + 1 and level < len(stack),
                f"Invalid register indentation at line {line_number}")
        stack[level + 1:] = []
        current = stack[-1]
        require(key not in current, f"Duplicate register key at line {line_number}: {key}")
        if scalar is None:
            value = {}
            stack.append(value)
        elif scalar.startswith('"'):
            value = json.loads(scalar)
            require(isinstance(value, str), f"Invalid register string at line {line_number}")
        else:
            require(re.fullmatch(r"[A-Za-z0-9._/][A-Za-z0-9 ._/-]*", scalar) is not None,
                    f"Unsupported register scalar at line {line_number}")
            value = int(scalar) if scalar.isdecimal() else scalar
        current[key] = value
        previous_level = level
    require(data.keys() == {"schema_version", "documents", "engineering_standards"}
            and data["schema_version"] == 3, "Expected Document Register schema v3")
    require(isinstance(data["documents"], dict) and set(data["documents"]) == DOCUMENTS,
            "Expected six canonical documents")
    require(isinstance(data["engineering_standards"], dict) and set(data["engineering_standards"]) == STANDARDS,
            "Expected three engineering standards")
    return data


def valid_relative(path):
    require(isinstance(path, str) and path and not any(c in path for c in ("\\", ":", "\x00"))
            and path == posixpath.normpath(path) and not path.startswith("/")
            and all(part not in {".", ".."} for part in path.split("/")),
            f"Unsafe relative path: {path!r}")
    return path


def git(root, *args):
    proc = subprocess.run(
        ["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        check=False, timeout=30,
    )
    require(proc.returncode == 0, f"Git {args[0]} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


@dataclass(frozen=True)
class GitBlob:
    mode: str
    kind: str
    oid: str


class Snapshot:
    """Read Git blobs. Neither workspace contents nor original sources enter context."""

    def __init__(self, root, revision="HEAD"):
        self.root = Path(root).resolve(strict=True)
        self.commit = git(self.root, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}").decode().strip()
        self.tree = git(self.root, "rev-parse", "--verify", f"{self.commit}:{GROUND}").decode().strip()
        self.sources_tree = git(self.root, "rev-parse", "--verify", f"{self.commit}:{SOURCES}").decode().strip()
        terms = git(self.root, "ls-tree", "-r", "-z", self.commit, "--", GROUND, SOURCES).split(b"\0")
        self.blobs = {}
        self.texts = {}
        for term in filter(None, terms):
            meta, name = term.decode("utf-8").split("\t", 1)
            self.blobs[name] = GitBlob(*meta.split())

    def blob(self, path):
        valid_relative(path)
        blob = self.blobs.get(path)
        require(blob is not None and blob.kind == "blob" and blob.mode == "100644",
                f"Expected a regular tracked baseline file: {path}")
        return blob

    def extracted_blob(self, path):
        valid_relative(path)
        require(PurePosixPath(path).suffix in {".md", ".yaml", ".json", ".puml"},
                f"Unsupported extracted document: {path}")
        return self.blob(f"{GROUND}/{path}")

    def text(self, path):
        blob = self.extracted_blob(path)
        if path not in self.texts:
            raw = git(self.root, "cat-file", "blob", blob.oid)
            require(len(raw) <= 1024 * 1024, f"Extracted text exceeds the input limit: {path}")
            self.texts[path] = raw.decode("utf-8")
        return self.texts[path]


def number_key(identifier):
    return tuple(int(piece) if piece.isdecimal() else piece for piece in re.split(r"(\d+)", identifier))


def identifiers(line):
    ids = set(ID.findall(line))
    for first_group, start, last_group, end in CASE_RANGE.findall(line):
        if first_group == last_group and 0 <= int(end) - int(start) <= 50:
            ids.update(f"TC_{first_group}.{index}" for index in range(int(start), int(end) + 1))
    return ids


def linked_paths(path, line):
    return {
        posixpath.normpath(posixpath.join(posixpath.dirname(path), link.split("#", 1)[0]))
        for link in MD_LINK.findall(line)
        if not link.startswith(("#", "/", "https://", "http://"))
    }


def numbered_lines(text):
    return enumerate(text.splitlines(), 1)


def item_sections(text):
    lines = text.splitlines()
    headings = [(i, match[1]) for i, line in enumerate(lines) if (match := ITEM_HEADING.match(line))]
    result = {}
    for position, (start, name) in enumerate(headings):
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        fields = unique_mapping(
            (line[2:].split(":", 1)[0], line[2:].split(":", 1)[1])
            for line in lines[start:end] if line.startswith("- ") and ":" in line
        )
        reqs = sorted(identifier for identifier in identifiers(fields.get("Functional requirements", "")) if identifier.startswith("RF_"))
        cases = sorted(identifiers(fields.get("Test cases", "")), key=number_key)
        uses = sorted(identifier for identifier in identifiers(fields.get("Use case", "")) if identifier.startswith("UC_"))
        subsystems = sorted(linked_paths(TEST_ITEMS, fields.get("SDD subsystems", "")))
        require(name not in result and len(uses) == 1 and reqs and cases and subsystems
                and all(case.startswith(f"TC_{name[3:]}.") for case in cases),
                f"Invalid or duplicate test item: {name}")
        result[name] = {"start": start + 1, "end": end, "rf_ids": reqs, "use_case": uses[0],
                        "subsystem_paths": subsystems, "case_ids": cases}
    require(set(result) == {f"TI_{i}" for i in range(1, 7)}, "Expected the six TCS test items")
    return result


class Baseline:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.register = parse_register(snapshot.text(REGISTER))
        self._validate_register()
        self.matrix = load_json(snapshot.text(MT))
        require(isinstance(self.matrix, dict) and self.matrix.get("schema_version") == 2, "Expected MT schema v2")
        require(self.matrix.get("source", {}).get("version") == self.register["documents"]["MT"]["version"],
                "MT version disagrees with Document Register")
        self.requirement_rows = self._requirement_rows()
        self.records = self._records()
        self.items = item_sections(snapshot.text(TEST_ITEMS))
        self.cases = self._cases()

    def _validate_register(self):
        for key, entry in self.register["documents"].items():
            require(isinstance(entry, dict) and all(isinstance(entry.get(k), str) and entry[k] for k in (
                "version", "document_status", "extraction_status", "verification_status",
                "path", "known_issues", "source_path", "source")), f"Invalid register entry: {key}")
            require((entry["document_status"], entry["extraction_status"], entry["verification_status"])
                    == ("finalized", "complete", "verified"), f"Inoperable document status: {key}")
            prefix = valid_relative(entry["path"].rstrip("/")) + "/"
            require(entry["known_issues"].startswith(prefix), f"Known issues outside document prefix: {key}")
            self.snapshot.extracted_blob(entry["known_issues"])
            source = posixpath.normpath(posixpath.join(GROUND, entry["source_path"]))
            require(source.startswith(f"{SOURCES}/") and PurePosixPath(source).name == entry["source"]
                    and PurePosixPath(source).suffix in {".pdf", ".xlsx"}, f"Invalid canonical source locator: {key}")
            self.snapshot.blob(source)
        for key, entry in self.register["engineering_standards"].items():
            require(isinstance(entry, dict) and all(isinstance(entry.get(k), str) and entry[k] for k in (
                "version", "path", "validation_status")) and entry.get("document_status") == "approved",
                f"Inoperable engineering standard: {key}")
            require(entry["path"].startswith("engineering/"), f"Invalid engineering standard path: {key}")
            self.snapshot.extracted_blob(entry["path"])

    def _requirement_rows(self):
        files = [RNF, *sorted(
            path.removeprefix(f"{GROUND}/") for path in self.snapshot.blobs
            if path.startswith(f"{GROUND}/requirements/rad/functional/") and path.endswith(".md")
        )]
        pairs = []
        for path in files:
            for line_number, line in numbered_lines(self.snapshot.text(path)):
                row = PIPE_ROW.match(line)
                if row and re.fullmatch(r"R(?:N)?F_[A-Z]+_\d+", row[1]):
                    pairs.append((row[1], (path, line_number, line.split("|")[-2].strip())))
        rows = unique_mapping(pairs)
        require(len(rows) == 53, "Expected 53 extracted RAD requirements")
        return rows

    def _records(self):
        records = {}
        for section, prefix, count in (("functional", "RF_", 30), ("non_functional", "RNF_", 23)):
            source = self.matrix.get(section)
            require(isinstance(source, dict) and len(source) == count, f"Invalid MT section: {section}")
            for identifier, record in source.items():
                require(identifier.startswith(prefix) and identifier in self.requirement_rows,
                        f"Unknown MT requirement: {identifier}")
                require(isinstance(record, dict) and type(record.get("source_row")) is int
                        and record["source_row"] >= 2, f"Invalid MT source row: {identifier}")
                require(isinstance(record.get("target_files"), list)
                        and self.requirement_rows[identifier][0] in record["target_files"],
                        f"Missing RAD locator: {identifier}")
                fields = ("target_files", "architecture_technology")
                fields += (("related_rnfs", "test_cases", "use_cases", "scenarios", "analysis_objects",
                            "sequence_diagrams", "statecharts", "mockups", "sdd_services")
                           if prefix == "RF_" else ("analysis_references", "design_goals", "sdd_subsystems"))
                for field in fields:
                    require(isinstance(record.get(field), list)
                            and all(isinstance(value, str) for value in record[field]),
                            f"Invalid MT field {field}: {identifier}")
                unresolved = record.get("unresolved_references", [])
                require(isinstance(unresolved, list) and all(
                    isinstance(item, dict) and set(item) == {"field", "reference", "note"}
                    and all(isinstance(value, str) for value in item.values()) for item in unresolved),
                        f"Invalid unresolved references: {identifier}")
                require(isinstance(record.get("rad_notes"), str), f"Invalid RAD notes: {identifier}")
                require(prefix == "RF_" or "test_cases" not in record, f"Unexpected RNF test-case association: {identifier}")
                for path in record["target_files"]:
                    self.snapshot.extracted_blob(path)
                records[identifier] = record
            require(len({record["source_row"] for record in source.values()}) == count,
                    f"Duplicate MT source rows in {section}")
        require(records.keys() == self.requirement_rows.keys(), "RAD and MT requirement IDs disagree")
        return records

    def _cases(self):
        case_items = {}
        for item, data in self.items.items():
            for identifier in data["rf_ids"]:
                require(identifier in self.records and identifier.startswith("RF_"), f"Unknown test-item RF: {identifier}")
            for path in data["subsystem_paths"]:
                self.snapshot.extracted_blob(path)
            for case in data["case_ids"]:
                require(case not in case_items, f"Duplicate TCS case: {case}")
                self.snapshot.extracted_blob(f"{CASES}{case}.md")
                case_items[case] = item
        discovered = {
            PurePosixPath(path).stem for path in self.snapshot.blobs
            if path.startswith(f"{GROUND}/{CASES}") and path.endswith(".md")
        }
        require(discovered == set(case_items) and len(discovered) == 44, "Expected 44 indexed TCS files with no gaps")
        relations = defaultdict(set)
        for identifier, record in self.matrix["functional"].items():
            for value in record["related_rnfs"]:
                require(value in SOURCE_MARKERS or value in self.matrix["non_functional"],
                        f"Unknown related RNF: {value}")
            for case in record["test_cases"]:
                if case not in SOURCE_MARKERS:
                    require(case in case_items, f"Unindexed test case in MT: {case}")
                    relations[case].add(identifier)
        return {
            case: {"test_item": item, "source": f"{GROUND}/{CASES}{case}.md", "required": True,
                   "declared_rf_ids": sorted(relations[case], key=number_key), "status": "not_evaluated"}
            for case, item in sorted(case_items.items(), key=lambda entry: number_key(entry[0]))
        }

    @cached_property
    def known_issues(self):
        records = {}
        for category, entry in self.register["documents"].items():
            path = entry["known_issues"]
            lines = list(numbered_lines(self.snapshot.text(path)))
            for line_number, line in lines:
                row = PIPE_ROW.match(line)
                if not row or not re.fullmatch(r"KI_[A-Z]+_\d+", row[1]):
                    continue
                key = row[1]
                require(key not in records, f"Duplicate known issue: {key}")
                continuations = [number for number, content in lines
                                 if content.startswith("- `KI_") and key in identifiers(content.split(":", 1)[0])]
                records[key] = (category, path, line_number, line, continuations)
        return records


class Selection:
    """Deduplicate source slices and retain the reasons for retrieving them."""

    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.lines = defaultdict(dict)

    def add(self, path, reason, selected_lines=None):
        source = self.snapshot.text(path).splitlines()
        requested = selected_lines if selected_lines is not None else range(1, len(source) + 1)
        for line in requested:
            require(1 <= line <= len(source), f"Selection outside file: {path}:{line}")
            self.lines[path].setdefault(line, set()).add(reason)

    def render(self):
        chunks = []
        entries = []
        for path in sorted(self.lines):
            source = self.snapshot.text(path).splitlines()
            enough = self.lines[path]
            cursor = 0
            line_numbers = sorted(enough)
            while cursor < len(line_numbers):
                start = end = line_numbers[cursor]
                reasons = set(enough[start])
                cursor += 1
                while cursor < len(line_numbers) and line_numbers[cursor] == end + 1:
                    end += 1
                    reasons.update(enough[end])
                    cursor += 1
                content = "\n".join(source[start - 1:end]) + "\n"
                repo_path = f"{GROUND}/{path}"
                entries.append({"path": repo_path, "blob": self.snapshot.extracted_blob(path).oid,
                                "start_line": start, "end_line": end,
                                "slice_sha256": sha256(content.encode("utf-8")), "reasons": sorted(reasons)})
                chunks.append(f"## {repo_path} · {start}–{end}\n\n{content}")
        return chunks, entries


def case_partition(baseline, case):
    path = baseline.cases[case]["source"].removeprefix(f"{GROUND}/")
    source = baseline.snapshot.text(path)
    require(source.startswith(f"# {case}\n") and "\n## Oracle\n" in source, f"Invalid TCS case: {case}")
    pointers = set()
    for line in source.splitlines():
        if line.startswith("- Category Partition:"):
            pointers.update(linked_paths(path, line))
    require(len(pointers) == 1 and next(iter(pointers)).startswith("verification/tp/category-partition/"),
            f"Expected a Category Partition locator in {case}")
    return next(iter(pointers))


def resolve_scope(baseline, ids):
    types = {
        "requirements": set(baseline.records),
        "cases": set(baseline.cases),
        "items": set(baseline.items),
        "use_cases": {item["use_case"] for item in baseline.items.values()},
        "subsystems": {PurePosixPath(path).stem for path in baseline.snapshot.blobs
                       if path.startswith(f"{GROUND}/{SUBSYSTEMS}") and path.endswith(".md")},
    }
    known = set().union(*types.values())
    require(ids and not set(ids) - known, f"Unknown or empty scope: {', '.join(sorted(set(ids) - known))}")
    return {key: set(ids) & values for key, values in types.items()}


def item_context(baseline, scope):
    """Broader specifications provide context without changing the explicit scope."""
    items = {
        item for item, data in baseline.items.items()
        if item in scope["items"] or data["use_case"] in scope["use_cases"]
    }
    relevant = {rf for item in items for rf in baseline.items[item]["rf_ids"]}
    uses = scope["use_cases"] | {baseline.items[item]["use_case"] for item in items}
    for case in scope["cases"]:
        data = baseline.cases[case]
        item = baseline.items[data["test_item"]]
        relevant.update(data["declared_rf_ids"] or item["rf_ids"])
        uses.add(item["use_case"])
    return relevant, uses


def object_rows(source, record):
    names = [name.split(" (", 1)[0] for name in record.get("analysis_objects", record.get("analysis_references", []))
             if name not in SOURCE_MARKERS]
    return [1, 3, *(
        number for number, line in numbered_lines(source)
        if line.startswith("|") and any(re.search(rf"\b{re.escape(name)}\b", line) for name in names)
    )]


def select_requirements(baseline, scope, supplementary, selection):
    primary = scope["requirements"] | supplementary
    related = set()
    for identifier in primary:
        record = baseline.records[identifier]
        related.update(value for value in record.get("related_rnfs", []) if value not in SOURCE_MARKERS)
        if identifier.startswith("RNF_"):
            related.update(rf for rf, details in baseline.matrix["functional"].items()
                           if identifier in details["related_rnfs"])
    effective = primary | related
    rad_documents = {row[0] for row in baseline.requirement_rows.values()}
    for identifier in sorted(effective, key=number_key):
        path, line, _ = baseline.requirement_rows[identifier]
        selection.add(path, f"RAD:{identifier}", [1, 3, line])
        record = baseline.records[identifier]
        for path in record["target_files"]:
            if path in rad_documents or path.startswith(CASES):
                continue
            if identifier not in primary and not path.startswith(SUBSYSTEMS):
                if path != "architecture/sdd/design-goals.md":
                    continue
            lines = None
            if path == "requirements/rad/object-model.md":
                lines = object_rows(baseline.snapshot.text(path), record)
            selection.add(path, f"MT locator:{identifier}", lines)
    return effective


def select_items(baseline, scope, related, role, selection):
    primary = scope["requirements"]
    direct = {case for identifier in primary for case in baseline.records[identifier].get("test_cases", [])
              if case not in SOURCE_MARKERS}
    reverse = {case for identifier in related - primary for case in baseline.records[identifier].get("test_cases", [])
               if case not in SOURCE_MARKERS}
    reasons = defaultdict(set)
    for case in direct:
        reasons[case].add("MT_declared_RF")
    for case in scope["cases"]:
        reasons[case].add("explicit_TC")
    applicable = set()
    explicit_items = set()
    declared_use_cases = {case for identifier in primary for case in baseline.records[identifier].get("use_cases", [])}
    for item, data in baseline.items.items():
        broad = item in scope["items"] or data["use_case"] in scope["use_cases"]
        subsystem_hit = any(PurePosixPath(path).stem in scope["subsystems"] for path in data["subsystem_paths"])
        relevant = broad or subsystem_hit or data["use_case"] in declared_use_cases or bool(set(data["rf_ids"]) & primary)
        relevant = relevant or any(case in direct | scope["cases"] for case in data["case_ids"])
        if relevant:
            applicable.add(item)
            if broad:
                explicit_items.add(item)
            for case in data["case_ids"]:
                if broad:
                    reasons[case].add("explicit_test_item_scope")
                if not baseline.cases[case]["declared_rf_ids"]:
                    reasons[case].add("required_unlinked_test_item_case")
    if applicable:
        selection.add(TEST_ITEMS, "TCS index", range(1, 9))
    for item in sorted(applicable):
        data = baseline.items[item]
        selection.add(TEST_ITEMS, item, range(data["start"], data["end"] + 1))
        if item in explicit_items:
            selection.add(f"requirements/rad/use-cases/{data['use_case']}.md", f"TCS item context:{item}")
        # The partition is already a source locator in the individual case files.
        partition = case_partition(baseline, data["case_ids"][0])
        selection.add(partition, f"Category Partition:{item}")
    for case in sorted(reasons, key=number_key):
        path = baseline.cases[case]["source"].removeprefix(f"{GROUND}/")
        partition = case_partition(baseline, case)
        selection.add(partition, f"Category Partition:{case}")
        if role in VERIFICATION_ROLES or case in scope["cases"] or "required_unlinked_test_item_case" in reasons[case]:
            selection.add(path, f"TCS obligation:{case}")
        else:
            selection.add(path, f"TCS locator:{case}", range(1, 10))
    candidates = (reverse | {case for item in applicable for case in baseline.items[item]["case_ids"]}) - reasons.keys()
    return {case: sorted(values) for case, values in reasons.items()}, applicable, candidates


def select_design(baseline, scope, use_cases, selection):
    for name in sorted(scope["subsystems"]):
        selection.add(f"{SUBSYSTEMS}{name}.md", f"explicit subsystem:{name}")
    uses = use_cases
    for name in sorted(use_cases):
        selection.add(f"requirements/rad/use-cases/{name}.md", f"use case context:{name}")
    seed_subsystems = {path for path in selection.lines if path.startswith(SUBSYSTEMS)}
    if scope["requirements"] & FACTORY_REQUIREMENTS or scope["subsystems"] & {"IAccess", "IHelper", "ISafeEscalation", "IFallBack"} or uses & {
        "UC_AO", "UC_ACM", "UC_GU", "UC_GSE",
    }:
        selection.add(FACTORY, "prescribed external integration pattern")
    if (scope["requirements"] & STATE_REQUIREMENTS
            or any(req.startswith("RF_GAI_") for req in scope["requirements"])
            or scope["subsystems"] & {"IRichieste", "IMatching", "IComunicazione", "IFeedback"}
            or uses & {"UC_GAI", "UC_CS"}):
        selection.add(STATE, "prescribed listening request state pattern")
        selection.add("requirements/rad/diagrams/statechart/SCD1.puml", "State lifecycle locator")
    for path in sorted(seed_subsystems):
        inside_dependencies = False
        for line in baseline.snapshot.text(path).splitlines():
            if line.startswith("## "):
                inside_dependencies = line == "## Required services and dependencies"
            if inside_dependencies:
                for target in sorted(linked_paths(path, line)):
                    if target.startswith(SUBSYSTEMS):
                        dependency = baseline.snapshot.text(target)
                        boundary = next((number for number, text in numbered_lines(dependency)
                                         if text == "## Required services and dependencies"), None)
                        selection.add(target, f"SDD declared service dependency:{PurePosixPath(path).stem}",
                                      range(1, boundary) if boundary else None)
    # PlantUML models declare their subdiagrams via Reference: comments.
    diagrams = sorted(path for path in selection.lines if "/diagrams/sequence/" in path)
    for path in diagrams:
        for line in baseline.snapshot.text(path).splitlines():
            if match := re.fullmatch(r"\s*' Reference: ([A-Za-z0-9_]+\.puml)", line):
                target = str(PurePosixPath(path).with_name(match[1]))
                selection.add(target, f"RAD diagram reference:{PurePosixPath(path).stem}")


def select_issues(baseline, selection, active_ids):
    pending = set()
    known_paths = set(selection.lines)
    diagram_ids = {PurePosixPath(path).stem for path in known_paths if path.endswith(".puml")}
    subsystem_names = {PurePosixPath(path).stem for path in known_paths if path.startswith(SUBSYSTEMS)}
    for key, (category, path, _, line, _) in baseline.known_issues.items():
        refs = line.split("|")[2]
        tokens = identifiers(refs)
        links = linked_paths(path, refs)
        if category == "DPD":
            relevant = (key == "KI_DPD_01" and FACTORY in known_paths
                        or key == "KI_DPD_02" and STATE in known_paths)
        elif category == "TCS":
            relevant = bool({token for token in tokens if token.startswith("TC_")} & active_ids)
        else:
            relevant = (tokens & (active_ids | diagram_ids) or links & known_paths
                or set(re.findall(r"\bI[A-Z][A-Za-z]+\b", refs)) & subsystem_names
                or category == "TP" and "TI_1" in active_ids)
        if relevant or key in active_ids:
            pending.add(key)
    selected = set()
    while pending:
        key = min(pending)
        pending.remove(key)
        if key in selected:
            continue
        selected.add(key)
        _, path, line_number, content, continuations = baseline.known_issues[key]
        selection.add(path, key, [1, 3, line_number, *continuations])
        extra = "\n".join(baseline.snapshot.text(path).splitlines()[n - 1] for n in continuations)
        pending.update((identifiers(content + "\n" + extra) & baseline.known_issues.keys()) - selected)
        for link in sorted(linked_paths(path, content + "\n" + extra)):
            if link.startswith(CASES) or link.endswith("known-issues.md") or (
                link.endswith(".puml") and link not in known_paths and key != "KI_MT_04"
            ):
                continue
            if link.endswith((".md", ".puml")):
                selection.add(link, f"disposition locator:{key}")
    # DPD clarifications apply by prescribed pattern even when the MT has no locator.
    paths = baseline.register["documents"]
    if FACTORY in selection.lines or STATE in selection.lines:
        path = paths["DPD"]["known_issues"]
        select_disposition = STATE in selection.lines
        for line_number, line in numbered_lines(baseline.snapshot.text(path)):
            if select_disposition and (line.startswith("- The SDD class diagram") or line.startswith("- DPD §1.2")):
                selection.add(path, "DPD State cross-document clarification", [line_number])
    return sorted(selected)


def add_sections(selection, path, reason, sections):
    source = selection.snapshot.text(path)
    headings = [(number, match[1]) for number, line in numbered_lines(source)
                if (match := re.match(r"^## (\d+)\. ", line))]
    selected = [1, 3]
    for position, (start, name) in enumerate(headings):
        if int(name) in sections:
            end = headings[position + 1][0] if position + 1 < len(headings) else len(source.splitlines()) + 1
            selected.extend(range(start, end))
    require(len(selected) > 2, f"Expected numbered sections in {path}")
    selection.add(path, reason, selected)


def build_context(baseline, role, ids, max_bytes=DEFAULT_CONTEXT_BYTES):
    role = ROLE_ALIASES.get(role, role)
    require(role in ROLES, f"Unknown role: {role}")
    input_ids = sorted(set(ids), key=number_key)
    scope = resolve_scope(baseline, input_ids)
    selection = Selection(baseline.snapshot)
    selection.add("README.md", "authority and extraction policy")
    selection.add("traceability/README.md", "MT source semantics")
    selection.add("architecture/sdd/architecture.md", "cross-cutting architecture")
    supplementary, use_cases = item_context(baseline, scope)
    effective = select_requirements(baseline, scope, supplementary, selection)
    cases, items, candidates = select_items(baseline, scope, effective, role, selection)
    select_design(baseline, scope, use_cases, selection)
    active_ids = set(input_ids) | set(cases) | items | effective | use_cases
    for identifier in scope["requirements"] | supplementary:
        record = baseline.records[identifier]
        for field in ("scenarios", "use_cases", "design_goals"):
            active_ids.update(value for value in record.get(field, []) if value not in SOURCE_MARKERS)
    if STATE in selection.lines:
        active_ids.update({"KI_DPD_02", "KI_RAD_01", "KI_RAD_02"})
    known = select_issues(baseline, selection, active_ids)
    standard_sections = {
        "planner": ({1, 2, 6}, {1, 4, 5}),
        "implementer": ({1, 2, 3, 4, 5}, {1, 2, 3, 4, 5, 6}),
        "tester": ({2, 5, 6}, {4, 5, 6}),
        "triage": ({2, 5, 6}, {4, 5, 6}),
        "test-repair-auditor": ({2, 5, 6}, {4, 5, 6}),
        "reviewer": ({1, 2, 5, 6}, {1, 2, 3, 4, 5, 6}),
    }
    for key, sections in zip(("TECH_STACK", "CODING_CONVENTIONS"), standard_sections[role]):
        add_sections(selection, baseline.register["engineering_standards"][key]["path"], f"standard:{key}", sections)
    if any(req.startswith(("RF_", "RNF_U_", "RNF_L_3")) for req in scope["requirements"]) or scope["use_cases"] or items:
        design_sections = {5, 6, 7} if role == "planner" else {2, 3, 4, 6, 7}
        # Responsive UI work needs the complete approved visual standard, not only navigation.
        if "RNF_U_4" in scope["requirements"]:
            design_sections = set(range(1, 8))
        add_sections(selection, baseline.register["engineering_standards"]["DESIGN_SYSTEM"]["path"],
                     "standard:DESIGN_SYSTEM", design_sections)
    if role in VERIFICATION_ROLES or cases or active_ids & set(baseline.records):
        selection.add("verification/tp/test-plan.md", "verification strategy")

    requirement_obligations = {
        identifier: {
            "priority": baseline.requirement_rows[identifier][2],
            "status": "coverage_not_evaluated",
            "declared_test_cases": baseline.records[identifier].get("test_cases", []),
            "additional_verification_needed": not any(
                case not in SOURCE_MARKERS for case in baseline.records[identifier].get("test_cases", [])
            ),
        } for identifier in sorted(scope["requirements"], key=number_key)
    }
    declared = {identifier: {"selection": "explicit" if identifier in scope["requirements"] else "related_context",
                             **baseline.records[identifier]} for identifier in sorted(effective, key=number_key)}
    chunks, entries = selection.render()
    heading = ("# E.C.H.O. scoped context\n\n"
               f"Role: {role}\n\nScope: {', '.join(input_ids)}\n\n"
               "Use exact source references and documented dispositions. Related requirements and "
               "candidate test cases provide context. A test-item connection does not assert an "
               "individual RF–TC relation, and MT reverse links are not RNF coverage. "
               "See manifest.json for preserved MT records, unresolved references and obligations. "
               "Original sources are not included.\n\n")
    markdown = (heading + "\n".join(chunks)).encode("utf-8")
    require(len(markdown) <= max_bytes,
            f"Context exceeds {max_bytes} bytes (role={role}, received={len(markdown)}). "
            "Narrow the scope or request an explicit larger budget.")
    manifest = {
        "schema_version": 1,
        "role": role,
        "scope": input_ids,
        "baseline": {"git_commit": baseline.snapshot.commit, "ground_truth_tree": baseline.snapshot.tree,
                     "canonical_sources_tree": baseline.snapshot.sources_tree,
                     "register_version": 3, "mt_version": 2, "register": baseline.register,
                     "indexes": {f"{GROUND}/{path}": baseline.snapshot.extracted_blob(path).oid
                                 for path in (REGISTER, MT, TEST_ITEMS)}},
        "selection": entries,
        "mt_records": declared,
        "known_issue_ids": known,
        "unresolved_references": [{"requirement": identifier, **reference}
                                  for identifier, record in declared.items()
                                  for reference in record.get("unresolved_references", [])],
        "verification": {
            "required_tcs_total": len(baseline.cases),
            "requirements": requirement_obligations,
            "selected_cases": {case: {**baseline.cases[case], "selection_reasons": reasons}
                               for case, reasons in sorted(cases.items(), key=lambda entry: number_key(entry[0]))},
            "candidate_cases_needing_scope_review": sorted(candidates, key=number_key),
            "applicable_test_items": sorted(items),
            "supporting_requirements": sorted(effective - scope["requirements"], key=number_key),
        },
        "context_size_bytes": len(markdown),
        "context_sha256": sha256(markdown),
    }
    manifest["manifest_sha256"] = sha256(canonical_json(manifest))
    return manifest, markdown


def build_inventory(baseline):
    return {
        "schema_version": 1,
        "baseline": {"git_commit": baseline.snapshot.commit, "ground_truth_tree": baseline.snapshot.tree,
                     "canonical_sources_tree": baseline.snapshot.sources_tree},
        "required_case_count": len(baseline.cases),
        "cases": baseline.cases,
        "high_priority_rf_without_declared_cases": [
            req for req, row in sorted(baseline.requirement_rows.items(), key=lambda entry: number_key(entry[0]))
            if req.startswith("RF_") and row[2] == "High"
            and not any(case not in SOURCE_MARKERS for case in baseline.records[req]["test_cases"])
        ],
    }


def verify_context(snapshot, manifest, markdown, expected_digest=None):
    require(isinstance(manifest, dict) and manifest.get("schema_version") == 1, "Invalid Context Manifest")
    try:
        origin = manifest["baseline"]["git_commit"]
        require(re.fullmatch(r"[0-9a-f]{40,64}", origin) is not None, "Invalid baseline revision")
        require(manifest["baseline"]["ground_truth_tree"] == snapshot.tree, "The baseline has changed")
        require(manifest["baseline"]["canonical_sources_tree"] == snapshot.sources_tree, "The canonical sources have changed")
        if expected_digest is not None:
            require(manifest["manifest_sha256"] == expected_digest, "Context differs from the approved digest")
        expected, text = build_context(Baseline(Snapshot(snapshot.root, origin)), manifest["role"],
                                       manifest["scope"], max_bytes=max(DEFAULT_CONTEXT_BYTES, len(markdown)))
    except (TypeError, KeyError) as error:
        raise ContextError("Incomplete Context Manifest") from error
    require(manifest == expected and markdown == text, "Context cannot be reconstructed from the registered Git baseline")


def write_file(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(data)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--role", choices=sorted(ROLES | ROLE_ALIASES.keys()))
    parser.add_argument("--ids", nargs="+", help="Requirement, test, use-case and subsystem IDs, separated by spaces or commas")
    parser.add_argument("--output", type=Path, help="Directory for manifest.json and context.md, or inventory.json")
    parser.add_argument("--max-context-bytes", type=int, default=DEFAULT_CONTEXT_BYTES)
    parser.add_argument("--expected-manifest-sha256", help="Digest from independent approval, when verifying")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inventory", action="store_true")
    mode.add_argument("--verify", type=Path, metavar="CONTEXT_DIRECTORY")
    args = parser.parse_args(argv)
    try:
        snapshot = Snapshot(args.root, args.revision)
        if args.verify:
            manifest = load_json((args.verify / "manifest.json").read_text(encoding="utf-8"))
            verify_context(snapshot, manifest, (args.verify / "context.md").read_bytes(), args.expected_manifest_sha256)
            print("Context verified")
            return 0
        baseline = Baseline(snapshot)
        require(args.output is not None, "--output is required")
        output = args.output.resolve()
        for protected in (GROUND, SOURCES, ".git"):
            require(not output.is_relative_to((snapshot.root / protected).resolve()),
                    "Context output belongs outside protected paths")
        if args.inventory:
            files = {"inventory.json": canonical_json(build_inventory(baseline)) + b"\n"}
        else:
            require(args.role and args.ids, "--role and --ids are required")
            ids = [part for argument in args.ids for part in re.split(r"[,\s]+", argument) if part]
            manifest, markdown = build_context(baseline, args.role, ids, args.max_context_bytes)
            files = {"context.md": markdown, "manifest.json": canonical_json(manifest) + b"\n"}
        output.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            write_file(output / name, data)
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"Context error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
