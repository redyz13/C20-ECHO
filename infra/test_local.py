"""Server-only and local Pages launcher configuration regressions."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("echo_local_launcher", Path(__file__).with_name("local.py"))
local = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local)


class LocalLauncherTests(unittest.TestCase):
    def test_pages_origins_and_cookie_are_explicit_and_project_specific(self):
        a = local.pages_settings("https://owner.github.io", {"COMPOSE_PROJECT_NAME": "sandbox"})
        b = local.pages_settings("https://owner.github.io", {"COMPOSE_PROJECT_NAME": "official"})
        self.assertEqual(a["ECHO_CLIENT_ORIGINS"],
                         "http://localhost:3000,http://127.0.0.1:3000,https://owner.github.io")
        self.assertNotEqual(a["ECHO_PAGES_SESSION_COOKIE"], b["ECHO_PAGES_SESSION_COOKIE"])
        for invalid in ("http://owner.github.io", "https://owner.github.io/project", "https://example.com", "*"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                local.pages_settings(invalid, {})

    def invoke(self, *args):
        with tempfile.TemporaryDirectory() as folder, patch.object(local, "SECRET_DIR", Path(folder)), \
                patch.dict(os.environ, {"COMPOSE_PROJECT_NAME": "echo-test"}, clear=True), \
                patch("sys.argv", ["local.py", *args]), patch.object(local.subprocess, "run") as run:
            local.main()
            return run.call_args_list

    def test_up_provisions_persistent_encryption_key(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(local, "SECRET_DIR", Path(folder)), \
                patch.dict(os.environ, {}, clear=True), patch("sys.argv", ["local.py", "up"]), \
                patch.object(local.subprocess, "run") as run:
            local.main()
            key = Path(folder) / "encryption-key"
            first = key.read_text(encoding="ascii")
            self.assertRegex(first, r"^[0-9a-f]{64}$")
            self.assertEqual(run.call_args.kwargs["env"]["ECHO_ENCRYPTION_SECRET_FILE"], str(key))
            local.main()
            self.assertEqual(key.read_text(encoding="ascii"), first)

    def test_normal_up_preserves_original_command(self):
        calls = self.invoke("up")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0][-5:], ["up", "--build", "--wait", "--wait-timeout", "180"])
        self.assertNotIn("ECHO_PAGES_SESSION_COOKIE", calls[0].kwargs["env"])

    def test_pages_server_only_does_not_start_frontend(self):
        calls = self.invoke("up", "--server-only", "--pages-origin", "https://owner.github.io")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].args[0][-3:], ["backend", "postgres", "turn"])
        self.assertEqual(calls[1].args[0][-2:], ["stop", "frontend"])
        self.assertIn(str(local.ROOT / "infra/compose.pages.yaml"), calls[0].args[0])
        self.assertIn("https://owner.github.io", calls[0].kwargs["env"]["ECHO_CLIENT_ORIGINS"])
