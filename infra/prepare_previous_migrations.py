#!/usr/bin/env python3
"""Verify forward-only migration scope and stage the last integrated SQL for Testcontainers."""

import argparse
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = Path("backend/src/main/resources/db/migration")
FILENAME = re.compile(r"V([0-9]+(?:[._][0-9]+)*)__[A-Za-z0-9][A-Za-z0-9_.-]*\.sql\Z")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def previous_at(ref):
    revision = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    listing = git("ls-tree", "-rz", revision, "--", MIGRATIONS.as_posix())
    previous = {}
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, object_id = metadata.decode("ascii").split()
        path = Path(raw_path.decode("utf-8"))
        if mode not in {"100644", "100755"} or kind != "blob" or path.parent != MIGRATIONS:
            raise ValueError(f"Unsupported prior Flyway entry: {path.name}")
        previous[path.name] = git("cat-file", "blob", object_id)
    return previous, revision


def version(name):
    match = FILENAME.fullmatch(name)
    if not match:
        raise ValueError(f"Invalid Flyway versioned filename: {name}")
    numbers = [int(value) for value in re.split(r"[._]", match.group(1))]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers)


def verify_forward_only(previous, candidate):
    versions = {}
    for name in sorted(candidate):
        number = version(name)
        if number in versions:
            raise ValueError(f"Duplicate Flyway versions: {name} and {versions[number]}")
        versions[number] = name
    for name, content in previous.items():
        if candidate.get(name) != content:
            raise ValueError(f"Integrated migration removed or changed: {name}")
    if previous:
        latest = max(map(version, previous))
        for name in candidate.keys() - previous.keys():
            if version(name) <= latest:
                raise ValueError(f"New migration must follow the integrated history: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Integrated Git revision")
    parser.add_argument("--output", type=Path, required=True, help="New scratch directory")
    args = parser.parse_args()
    try:
        previous, revision = previous_at(args.base)
        candidate = {}
        for path in (ROOT / MIGRATIONS).iterdir():
            if not path.is_file() or path.is_symlink():
                raise ValueError(f"Unexpected migration entry: {path.name}")
            # Git text normalization does not change Flyway's checksum of SQL lines.
            candidate[path.name] = path.read_bytes().replace(b"\r\n", b"\n")
        verify_forward_only(previous, candidate)
        args.output.mkdir(parents=True)
        for name, content in previous.items():
            (args.output / name).write_bytes(content)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Migration baseline rejected: {error}\n")
    print(f"Flyway baseline {revision}: {len(previous)} previous, {len(candidate)} candidate")


if __name__ == "__main__":
    main()
