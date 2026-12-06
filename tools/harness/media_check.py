#!/usr/bin/env python3
"""Run independent, attributed browser media checks against an isolated candidate stack."""
import argparse
import xml.etree.ElementTree as ET
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

from model import FRONT_INDEPENDENT, Invalid, media_test_path, reports

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "tools/harness/media"


def media_files(root):
    folder = root / FRONT_INDEPENDENT / "media"
    if not folder.exists():
        return []
    if folder.is_symlink() or not folder.is_dir():
        raise Invalid("Independent media directory is not an ordinary directory")
    files = sorted(path.relative_to(root).as_posix() for path in folder.glob("*.media.mjs"))
    if len(files) > 24 or any(not media_test_path(file) or (root / file).is_symlink() or not (root / file).is_file()
                              for file in files):
        raise Invalid("Invalid independent media source inventory")
    return files


def media_environment(directory, inherited):
    """Use Compose input variables, never the CI Pages or host endpoints."""
    return {**inherited,
            "ECHO_DB_SECRET_FILE": str(directory / "db"),
            "ECHO_TURN_SECRET_FILE": str(directory / "turn"),
            "ECHO_ENCRYPTION_SECRET_FILE": str(directory / "encryption"),
            "ECHO_PUBLIC_BASE_PATH": "", "ECHO_PUBLIC_API_URL": "http://localhost:34980",
            "ECHO_PUBLIC_WS_URL": "ws://localhost:34980/ws/signaling", "ECHO_PUBLIC_LOCAL_HTTP": "1",
            "EXPO_PUBLIC_PAGES_LOOPBACK": "0"}


def run_media(folder, report, root=ROOT):
    files = media_files(root)
    if not files:
        raise Invalid("No authorized independent media suites")
    project = "echo-media-" + secrets.token_hex(6)
    tag = hashlib.sha256(b"".join((RUNNER / filename).read_bytes() for filename in (
        "Dockerfile", "package.json", "package-lock.json", "runner.mjs", "audio-start.sh", "pulse.pa"
    ))).hexdigest()[:16]
    image = f"echo-independent-media:{tag}"
    compose = ["docker", "compose", "-p", project, "-f", str(root / "compose.yaml"),
               "-f", str(RUNNER / "compose.override.yaml")]
    with tempfile.TemporaryDirectory(prefix="echo-media-") as raw:
        directory = Path(raw)
        for label in ("db", "turn", "encryption"):
            secret = directory / label
            secret.write_text(secrets.token_hex(32), encoding="ascii")
            # The temp directory is owner-only; nonroot containers must read the mount.
            if os.name == "posix":
                secret.chmod(0o444)
        env = media_environment(directory, os.environ)
        # No platform credentials, Docker socket or backend secret file are passed to the test container.
        run_id = project + "-runner"
        started = False
        runner_started = False
        try:
            subprocess.run(["docker", "build", "--tag", image, str(RUNNER)], env=env, cwd=root,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=360)
            started = True
            subprocess.run([*compose, "up", "-d", "--build", "--wait", "--wait-timeout", "130"],
                           env=env, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           check=True, timeout=540)
            runner_started = True
            result = subprocess.run(["docker", "run", "--rm", "--name", run_id,
                                     "--network", project + "_presentation", "--shm-size", "512m",
                                     "--security-opt", "no-new-privileges:true",
                                     "--mount", f"type=bind,source={folder},target=/suite,readonly", image],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    check=False, timeout=480)
            if result.returncode not in {0, 1} or not result.stdout or len(result.stdout) > 1_000_000:
                for phase in (b"listener", b"backend endpoint", b"frontend endpoint", b"suite inventory", b"test execution"):
                    if result.stderr.endswith(b"Echo media runner stopped during " + phase + b"\n"):
                        print("Media runner interrupted during " + phase.decode("ascii"), file=sys.stderr)
                raise Invalid("Media runner failed before producing complete execution evidence")
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_bytes(result.stdout)
            try:
                cases = reports({"frontend-media": [report]}, {"frontend-media": result.returncode})
                if {case["file"] for case in cases.values()} != set(files):
                    raise Invalid("Media JUnit file attribution does not match the candidate suite inventory")
            except (Invalid, ET.ParseError, ValueError, OSError):
                report.unlink(missing_ok=True)
                raise
            print(f"Independent media runner completed {len(cases)} executions")
            return result.returncode
        finally:
            if runner_started:
                subprocess.run(["docker", "rm", "-f", run_id], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               check=False, timeout=20)
            if started:
                subprocess.run([*compose, "down", "-v"], env=env, cwd=root, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, check=False, timeout=90)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        return run_media(ROOT / FRONT_INDEPENDENT / "media", args.report)
    except (Invalid, ET.ParseError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Media infrastructure or evidence invalid ({type(error).__name__})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
