#!/usr/bin/env python3
"""Run the loopback-only Compose bootstrap using local file-mounted secrets."""

import argparse
import hashlib
import os
import re
from pathlib import Path
import secrets
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SECRET_DIR = ROOT / "infra" / ".local"


def ensure_secret(name):
    path = SECRET_DIR / name
    if path.is_symlink():
        raise SystemExit(f"A local secret path cannot be a symbolic link: {name}")
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o400)
    except FileExistsError:
        if not path.is_file() or path.stat().st_size != 64:
            raise SystemExit(f"Invalid local secret file: {name}") from None
        return path
    with os.fdopen(descriptor, "w", encoding="ascii") as output:
        output.write(secrets.token_hex(32))
    # Compose mounts the file into a nonroot container. The parent stays owner-only.
    if os.name == "posix":
        path.chmod(0o444)
    return path


def pages_settings(origin, env):
    """Explicit demo mode: one GitHub Pages origin plus the existing local origins."""
    if not re.fullmatch(r"https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.github\.io", origin):
        raise ValueError("Use an exact HTTPS GitHub Pages origin without a path")
    port = env.get("ECHO_FRONTEND_PORT", "3000")
    project = env.get("COMPOSE_PROJECT_NAME", "echo-local")
    cookie = "ECHO_SESSION_" + hashlib.sha256(project.encode()).hexdigest()[:16]
    return {
        "ECHO_CLIENT_ORIGINS": f"http://localhost:{port},http://127.0.0.1:{port},{origin}",
        "ECHO_ALLOW_LOOPBACK_HTTP": "true",
        "ECHO_PAGES_SESSION_COOKIE": cookie,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["up", "status", "down"], nargs="?", default="up")
    parser.add_argument("--server-only", action="store_true", help="Start only backend, postgres and turn")
    parser.add_argument("--pages-origin", help="Explicit Pages demo origin, e.g. https://owner.github.io")
    args = parser.parse_args()
    if args.action != "up" and (args.server_only or args.pages_origin):
        parser.error("Deployment options apply only to up")
    env = {
        **os.environ,
        "ECHO_DB_SECRET_FILE": str(SECRET_DIR / "db-password"),
        "ECHO_TURN_SECRET_FILE": str(SECRET_DIR / "turn-secret"),
        "ECHO_ENCRYPTION_SECRET_FILE": str(SECRET_DIR / "encryption-key"),
    }
    command = ["docker", "compose", "--file", str(ROOT / "compose.yaml")]
    if args.pages_origin:
        try:
            env.update(pages_settings(args.pages_origin, env))
        except ValueError as error:
            parser.error(str(error))
        command.extend(["--file", str(ROOT / "infra/compose.pages.yaml")])
    if SECRET_DIR.is_symlink():
        raise SystemExit("The local secret directory cannot be a symbolic link")
    if args.action == "up":
        SECRET_DIR.mkdir(mode=0o700, exist_ok=True)
        if os.name == "posix":
            SECRET_DIR.chmod(0o700)
        ensure_secret("db-password")
        ensure_secret("turn-secret")
        ensure_secret("encryption-key")

    operations = {
        "up": ["up", "--build", "--wait", "--wait-timeout", "180"],
        "status": ["ps"],
        "down": ["down"],
    }
    operation = operations[args.action]
    if args.server_only:
        operation = [*operation, "backend", "postgres", "turn"]
    subprocess.run([*command, *operation], cwd=ROOT, env=env, check=True)
    if args.action == "up":
        if args.server_only:
            # A previous full-stack start may have left the frontend running.
            subprocess.run([*command, "stop", "frontend"], cwd=ROOT, env=env, check=True)
        else:
            frontend_port = os.environ.get("ECHO_FRONTEND_PORT", "3000")
            base_path = os.environ.get("ECHO_PUBLIC_BASE_PATH", "").rstrip("/")
            print(f"Frontend: http://localhost:{frontend_port}{base_path}/")
        if args.pages_origin:
            print(f"Pages demo origin: {args.pages_origin} (local browser only)")
        print("Health: http://localhost:" + os.environ.get("ECHO_BACKEND_PORT", "8080") + "/actuator/health")


if __name__ == "__main__":
    main()
