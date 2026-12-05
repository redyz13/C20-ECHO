"""Regression tests for interrupted browser sessions and failed layout checks."""

import contextlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/harness"))
import browser_check


FIXTURE = {"id": "IV_2_132a6085ea72c3f1", "browser": {
    "route": "/", "region": "main", "visible": ["h1"], "widths": [375, 1024], "engines": ["chrome", "firefox"],
}}


def layout(width, overflow=False):
    return {"viewport": width, "documentWidth": width, "documentContent": width + 10 * overflow,
            "regionWidth": width, "regionContent": width, "visible": True}


class BrowserCheckTests(unittest.TestCase):
    def test_firefox_session_retry_after_chrome_completes(self):
        sessions = []
        executions = []

        @contextlib.contextmanager
        def driver(engine):
            sessions.append(engine)
            if engine == "firefox" and sessions.count(engine) == 1:
                raise browser_check.BrowserFailure("session creation: Marionette connection lost", transient=True)
            yield engine, "/session", "158.0" if engine == "chrome" else "161.0"

        def measure(engine, session, address, probe, width):
            executions.append((engine, width))
            return layout(width)

        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stderr(StringIO()) as diagnostics, \
                contextlib.redirect_stdout(StringIO()), patch.object(browser_check, "webdriver", driver), \
                patch.object(browser_check, "measure", side_effect=measure):
            root = Path(folder)
            path = root / browser_check.BROWSER_FIXTURES / "home-layout.browser.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(FIXTURE), encoding="utf-8")
            output = root / "layout.xml"
            self.assertEqual(browser_check.run(root, root, output, ""), 0)
            cases = ET.parse(output).getroot().findall("testcase")
        self.assertEqual(sessions, ["chrome", "firefox", "firefox"])
        self.assertEqual(executions, [("chrome", 375), ("chrome", 1024), ("firefox", 375), ("firefox", 1024)])
        self.assertEqual([json.loads(case.findtext("system-out"))["engine"] for case in cases], ["chrome", "firefox"])
        self.assertIn("firefox: session creation: Marionette connection lost (attempt 1/2)", diagnostics.getvalue())

    def test_session_loss_does_not_repeat_or_erase_a_measured_violation(self):
        @contextlib.contextmanager
        def driver(engine):
            yield "origin", "/session", "161.0"

        lost = browser_check.BrowserFailure("layout measurement: ConnectionResetError", transient=True)
        with contextlib.redirect_stderr(StringIO()) as diagnostics, patch.object(browser_check, "webdriver", driver), \
                patch.object(browser_check, "measure", side_effect=[layout(375, True), lost, layout(1024)]) as measure:
            _, results = browser_check.measure_engine("firefox", "address", FIXTURE)
        self.assertEqual([call.args[-1] for call in measure.call_args_list], [375, 1024, 1024])
        self.assertFalse(browser_check.layout_passes(results[0], 375))
        self.assertIn("failed at 375px", diagnostics.getvalue())

    def test_exhausted_transient_failure_and_permanent_failure_stay_fatal(self):
        for transient, attempts in ((True, 2), (False, 1)):
            with self.subTest(transient=transient), contextlib.redirect_stderr(StringIO()), \
                    patch.object(browser_check, "webdriver", side_effect=browser_check.BrowserFailure(
                        "driver unavailable", transient=transient)) as driver:
                with self.assertRaisesRegex(browser_check.BrowserFailure, f"firefox: driver unavailable \\(attempt {attempts}/2\\)"):
                    browser_check.measure_engine("firefox", "address", FIXTURE)
                self.assertEqual(driver.call_count, attempts)

    def test_session_error_classification_is_specific_and_diagnostics_are_redacted(self):
        for message, transient, diagnostic in (
            ("Failed to decode response from marionette", True, "Marionette connection lost"),
            ("This version of ChromeDriver only supports Chrome version 120", False, "versions are incompatible"),
            ("Unknown reason", False, "session not created"),
        ):
            payload = json.dumps({"value": {"error": "session not created", "message": f"{message}; private detail",
                                            "stacktrace": "private trace"}}).encode()
            error = HTTPError("http://127.0.0.1/session", 500, "", {}, BytesIO(payload))
            with self.subTest(message=message), patch.object(browser_check.urllib.request, "urlopen", side_effect=error):
                with self.assertRaisesRegex(browser_check.BrowserFailure, diagnostic) as rejected:
                    browser_check.request("http://127.0.0.1", "/session", "session creation")
                self.assertEqual(rejected.exception.transient, transient)
                self.assertNotIn("private", str(rejected.exception))

    def test_a_page_timeout_is_not_treated_as_a_driver_startup_timeout(self):
        with patch.object(browser_check.urllib.request, "urlopen", side_effect=URLError(TimeoutError())):
            for operation, transient in (("layout measurement", False), ("session creation", True)):
                with self.subTest(operation=operation):
                    with self.assertRaisesRegex(browser_check.BrowserFailure, f"{operation}: TimeoutError") as timeout:
                        browser_check.request("http://127.0.0.1", "/session", operation)
                    self.assertEqual(timeout.exception.transient, transient)
