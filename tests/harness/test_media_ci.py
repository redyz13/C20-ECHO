import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/harness"))
from media_check import media_environment, media_files
from model import Invalid, independent, media_test_path, missing_obligations, reports
from repair import QUALITY, quality_failures

MEDIA = "frontend/tests/independent/media/session.media.mjs"


class MediaEvidenceTests(unittest.TestCase):
    def test_compose_inputs_override_inherited_endpoints_and_secrets(self):
        with tempfile.TemporaryDirectory() as raw:
            directory = Path(raw)
            inherited = {"ECHO_PUBLIC_API_URL": "http://localhost:8080",
                         "ECHO_PUBLIC_WS_URL": "ws://localhost:8080/ws/signaling",
                         "ECHO_PUBLIC_BASE_PATH": "/C20-ECHO",
                         "ECHO_PUBLIC_LOCAL_HTTP": "0", "EXPO_PUBLIC_PAGES_LOOPBACK": "1",
                         "ECHO_ENCRYPTION_SECRET_FILE": "unrelated"}
            env = media_environment(directory, inherited)
            self.assertEqual(env["ECHO_PUBLIC_API_URL"], "http://localhost:34980")
            self.assertEqual(env["ECHO_PUBLIC_WS_URL"], "ws://localhost:34980/ws/signaling")
            self.assertEqual(env["ECHO_PUBLIC_BASE_PATH"], "")
            self.assertEqual(env["ECHO_PUBLIC_LOCAL_HTTP"], "1")
            self.assertEqual(env["EXPO_PUBLIC_PAGES_LOOPBACK"], "0")
            self.assertEqual(env["ECHO_ENCRYPTION_SECRET_FILE"], str(directory / "encryption"))

    def test_inventory_and_exact_authority(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            file = root / MEDIA
            file.parent.mkdir(parents=True)
            file.write_text("export default [];")
            self.assertEqual(media_files(root), [MEDIA])
            self.assertTrue(media_test_path(MEDIA))
            self.assertTrue(independent(MEDIA))
            self.assertFalse(media_test_path("frontend/tests/bootstrap/session.media.mjs"))
            self.assertFalse(media_test_path(MEDIA.replace("session", "../session")))

    def test_media_report_identity_and_runner_agreement(self):
        with tempfile.TemporaryDirectory() as raw:
            report = Path(raw) / "media.xml"
            suite = '<testsuite tests="1"><testcase name="TC_5.2" file="' + MEDIA + '">{}</testcase></testsuite>'
            report.write_text(suite.format(""), encoding="utf-8")
            cases = reports({"frontend-media": [report]}, {"frontend-media": 0})
            self.assertEqual(missing_obligations(cases, ["TC_5.2"], []), [])
            self.assertEqual(next(iter(cases.values()))["file"], MEDIA)
            with self.assertRaisesRegex(Invalid, "Runner/report mismatch"):
                reports({"frontend-media": [report]}, {"frontend-media": 1})
            report.write_text(suite.format('<failure message="Pair did not exchange text"/>'), encoding="utf-8")
            cases = reports({"frontend-media": [report]}, {"frontend-media": 1})
            self.assertEqual(missing_obligations(cases, ["TC_5.2"], []), ["TC_5.2"])
            checks = {**dict.fromkeys(QUALITY | {"jest"}, 0), "media": 1}
            self.assertEqual(quality_failures({"checks": checks, "cases": cases}), [])
            self.assertEqual(quality_failures({"checks": {**checks, "media": 2}, "cases": {},
                                               "check_failures": {"media": "INFRASTRUCTURE"}})[0]["category"],
                             "INFRASTRUCTURE")
