"""Apply and verify a bounded test-only proposal in an unprivileged checkout."""

import argparse
import os
import subprocess
from pathlib import Path

from model import DIGEST, SHA, TEST_FILE_BYTES, TEST_FILE_LIMIT, Invalid, allowed_path, browser_fixture_path, coverage_additions, object_json


def load(path):
    proposal = object_json(path.read_text(encoding="utf-8"))
    if not all(SHA.fullmatch(proposal.get(key, "")) for key in ("tested", "base", "head")):
        raise Invalid("Invalid candidate revision")
    if not DIGEST.fullmatch(proposal.get("key", "")):
        raise Invalid("Invalid proposal key")
    files = proposal.get("files")
    if not isinstance(files, dict) or not 1 <= len(files) <= TEST_FILE_LIMIT:
        raise Invalid("Invalid patch manifest")
    kind = proposal.get("kind", "repair")
    new = proposal.get("new_files", [])
    if (kind not in {"repair", "coverage", "verification"} or not isinstance(new, list)
            or any(not isinstance(path, str) or path not in files for path in new)
            or len(new) != len(set(new)) or (kind == "repair" and new)
            or (kind == "verification" and (not new or not all(browser_fixture_path(path) for path in new)))):
        raise Invalid("Invalid test-only proposal type or new files")
    for path, data in files.items():
        allowed_path(path, True)
        if not isinstance(data, str) or not data.endswith("\n") or len(data.encode("utf-8")) > TEST_FILE_BYTES:
            raise Invalid("Invalid patch member")
    return proposal


def git(*args):
    return subprocess.check_output(["git", *args], text=True, encoding="utf-8").strip()


def inspect(proposal):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        for key, value in (("ready", "true"), ("sha", proposal["tested"]), ("base", proposal["base"]), ("head", proposal["head"])):
            output.write(f"{key}={value}\n")


def checked_path(path):
    root = Path.cwd().resolve()
    candidate = root.joinpath(*path.split("/"))
    for parent in (candidate, *candidate.parents):
        if parent == root:
            break
        if parent.is_symlink() or getattr(parent, "is_junction", lambda: False)():
            raise Invalid("Nonregular path in the test-only manifest")
    if not candidate.resolve().is_relative_to(root):
        raise Invalid("Test path outside the candidate")
    return candidate


def apply(proposal):
    new = set(proposal.get("new_files", []))
    coverage = proposal.get("kind") == "coverage"
    for path, data in proposal["files"].items():
        target = checked_path(path)
        if path in new:
            if target.exists():
                raise Invalid("A proposed new test already exists in the candidate")
            target.parent.mkdir(parents=True, exist_ok=True)
        else:
            if not target.is_file():
                raise Invalid("Test proposal may only update an existing file or add an authorized new test")
            if coverage:
                coverage_additions(target.read_bytes().decode("utf-8"), data)
        target.write_bytes(data.encode("utf-8"))


def check(proposal):
    new = set(proposal.get("new_files", []))
    altered = set(git("diff", "--name-only", "HEAD").splitlines())
    untracked = set(git("ls-files", "--others", "--exclude-standard").splitlines())
    if altered != set(proposal["files"]) - new:
        raise Invalid("Candidate diff diverged from the test-only manifest")
    for filename, data in proposal["files"].items():
        if checked_path(filename).read_bytes() != data.encode("utf-8"):
            raise Invalid("Candidate bytes diverged from the test-only manifest")
    if untracked != new:
        raise Invalid("Unexpected untracked files after verification")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["inspect", "apply", "check"])
    parser.add_argument("proposal", type=Path)
    args = parser.parse_args()
    if not args.proposal.is_file() and args.command == "inspect":
        return
    proposal = load(args.proposal)
    if args.command == "inspect":
        inspect(proposal)
    else:
        if (git("rev-parse", "HEAD") != proposal["tested"] or
                git("show", "-s", "--format=%P", "HEAD").split() != [proposal["base"], proposal["head"]]):
            raise Invalid("Preview checkout differs from the verified commit")
        (apply if args.command == "apply" else check)(proposal)


if __name__ == "__main__":
    main()
