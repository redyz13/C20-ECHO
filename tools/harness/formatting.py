"""Format scoped source text without mounting the candidate checkout or passing credentials."""

import functools
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from model import TEST_FILE_BYTES, Invalid, allowed_path, browser_fixture_path
from repair import JAVA_SOURCE_ROOTS, MAX_FORMAT_FILES, spotless_selector


DOCKERFILE = "tools/harness/formatter.Dockerfile"
CONFIG = {
    "java": ("backend/pom.xml",),
    "frontend": ("frontend/.prettierrc.json", "frontend/.prettierignore"),
}
BUILD_INPUTS = (
    DOCKERFILE, "backend/mvnw", "backend/pom.xml", "backend/.mvn/wrapper/maven-wrapper.properties",
    "frontend/package.json", "frontend/package-lock.json",
)
FRONTEND_EXTENSIONS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".css", ".json"}


def formatter_kind(path):
    if path.startswith(JAVA_SOURCE_ROOTS) and path.endswith(".java"):
        return "java"
    if (path.startswith("frontend/") and PurePosixPath(path).suffix in FRONTEND_EXTENSIONS
            and not browser_fixture_path(path) and not path.startswith("frontend/src/generated/")):
        return "frontend"
    return None


def docker(args, timeout, operation):
    try:
        subprocess.run(["docker", *args], check=True, timeout=timeout,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError as error:
        raise Invalid(f"{operation} failed (exit {error.returncode})") from None
    except subprocess.TimeoutExpired:
        raise Invalid(f"{operation} timed out") from None
    except OSError:
        raise Invalid(f"{operation} could not start Docker") from None


@functools.lru_cache(maxsize=2)
def formatter_image(root, kind):
    # Build only from trusted main's pinned formatter configuration and manifests.
    with tempfile.TemporaryDirectory(prefix="echo-format-build-") as directory:
        context = Path(directory)
        for path in BUILD_INPUTS:
            target = context / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root / path, target)
        iid = context / "image-id"
        docker(["build", "--target", kind, "--iidfile", str(iid), "-f", str(context / DOCKERFILE), str(context)],
               360, f"Preparing the {kind} formatter")
        image = iid.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
            raise Invalid("Formatter image has no verified local identity")
        return image


def snapshot(directory, expected):
    contents = {}
    for path in directory.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise Invalid("Formatter created a linked path")
        if path.is_dir():
            continue
        name = path.relative_to(directory).as_posix()
        if name not in expected or not path.is_file() or path.stat().st_size > TEST_FILE_BYTES:
            raise Invalid("Formatter changed the staged file scope")
        contents[name] = path.read_bytes()
    if contents.keys() != expected:
        raise Invalid("Formatter removed a staged file")
    return contents


def normalize(root, files, scope, *, independent):
    if not 1 <= len(files) <= MAX_FORMAT_FILES or not files.keys() <= set(scope):
        raise Invalid("Formatter files exceed the exact authorized scope")
    for path, body in files.items():
        allowed_path(path, independent)
        if not isinstance(body, str) or "\0" in body or len(body.encode("utf-8")) > TEST_FILE_BYTES:
            raise Invalid("Formatter requires bounded UTF-8 source text")

    formatted = dict(files)
    for kind, configs in CONFIG.items():
        paths = sorted(path for path in files if formatter_kind(path) == kind)
        if not paths:
            continue
        with tempfile.TemporaryDirectory(prefix="echo-format-") as temporary:
            directory = Path(temporary).resolve()
            seed = {**{path: files[path].encode("utf-8") for path in paths},
                    **{path: (root / path).read_bytes() for path in configs}}
            for path, content in seed.items():
                target = directory / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            args = ["run", "--rm", "--pull=never", "--network=none", "--read-only",
                    "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=128",
                    "--cpus=2", "--memory=1g", "--user", str(os.getuid()) if hasattr(os, "getuid") else "1000",
                    "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m,mode=1777",
                    "--mount", f"type=bind,source={directory},target=/work"]
            if kind == "java":
                args += ["--tmpfs", "/work/backend/target:rw,noexec,nosuid,size=32m,mode=1777"]
                command = [spotless_selector(paths, PurePosixPath("/work")), "spotless:apply"]
            else:
                command = [f"/work/{path}" for path in paths]
            docker([*args, formatter_image(root, kind), *command], 120, f"Running the {kind} formatter")
            output = snapshot(directory, seed.keys())
            if any(output[path] != seed[path] for path in configs):
                raise Invalid("Formatter modified trusted configuration")
            for path in paths:
                try:
                    text = output[path].decode("utf-8")
                except UnicodeDecodeError:
                    raise Invalid("Formatter returned source text that is not UTF-8") from None
                if not text.endswith("\n") or "\r" in text or "\0" in text:
                    raise Invalid("Formatter returned invalid source text")
                formatted[path] = text
    return formatted
