"""Verify isolation and ownership around the pinned formatter commands."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/harness"))
from formatting import CONFIG, normalize
from model import Invalid


JAVA = "backend/src/test/java/org/c20/echo/independent/FactoryTest.java"
FRONTEND = "frontend/tests/independent/factory.test.ts"
FIXTURE = "frontend/tests/independent/fixtures/layout.browser.json"


class FormatterIsolationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        for paths in CONFIG.values():
            for path in paths:
                target = self.root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"trusted configuration\n")
        image = patch("formatting.formatter_image", side_effect=lambda _, kind: kind)
        self.image = image.start()
        self.addCleanup(image.stop)

    @staticmethod
    def staged(args):
        mount = args[args.index("--mount") + 1]
        return Path(mount.removeprefix("type=bind,source=").removesuffix(",target=/work"))

    def test_isolated_normalization_is_idempotent_for_java_and_frontend(self):
        source = {JAVA: "class Test  {}\n", FRONTEND: "export const x  =  1;\n", FIXTURE: '{"widths":[375,1024]}\n'}

        def formatter(args, timeout, operation):
            root = self.staged(args)
            self.assertIn("--network=none", args)
            self.assertIn("--read-only", args)
            self.assertIn("--cap-drop=ALL", args)
            self.assertNotIn("--env", args)
            self.assertEqual(args.count("--mount"), 1)
            path = JAVA if args[-1] == "spotless:apply" else FRONTEND
            kind = "java" if path == JAVA else "frontend"
            self.assertEqual({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()},
                             {path, *CONFIG[kind]})
            target = root / path
            target.write_bytes(target.read_bytes().replace(b"  ", b" "))

        with patch("formatting.docker", side_effect=formatter):
            result = normalize(self.root, source, source, independent=True)
            self.assertEqual(result, {JAVA: "class Test {}\n", FRONTEND: "export const x = 1;\n", FIXTURE: source[FIXTURE]})
            self.assertEqual(normalize(self.root, result, result, independent=True), result)

    def test_protected_and_unapproved_inputs_never_reach_the_formatter(self):
        for files, scope, independent in (
            ({JAVA: "class Probe {}\n"}, [], True),
            ({JAVA: "class Probe {}\n"}, [JAVA], False),
            ({"frontend/.prettierrc.json": "{}\n"}, ["frontend/.prettierrc.json"], False),
        ):
            with self.subTest(files=files), patch("formatting.docker") as formatter:
                with self.assertRaises(Invalid):
                    normalize(self.root, files, scope, independent=independent)
                formatter.assert_not_called()
        self.image.assert_not_called()

    def test_output_must_preserve_the_exact_scope_and_configuration(self):
        for path, error in (("backend/src/main/java/Escape.java", "staged file scope"),
                            ("backend/pom.xml", "trusted configuration")):
            def formatter(args, timeout, operation):
                target = self.staged(args) / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"unexpected change\n")

            with self.subTest(path=path), patch("formatting.docker", side_effect=formatter):
                with self.assertRaisesRegex(Invalid, error):
                    normalize(self.root, {JAVA: "class Probe {}\n"}, [JAVA], independent=True)

    def test_formatter_process_failure_blocks_with_no_output(self):
        with patch("formatting.subprocess.run", side_effect=subprocess.CalledProcessError(1, ["docker"])):
            with self.assertRaisesRegex(Invalid, "Running the frontend formatter failed"):
                normalize(self.root, {FRONTEND: "invalid\n"}, [FRONTEND], independent=True)
