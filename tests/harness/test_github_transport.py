import io
import json
import ssl
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/harness"))

from github import APIError, APIUnavailable, GitHub


def http_error(status, headers=None):
    return urllib.error.HTTPError("https://example.test/hidden", status, "private provider detail", headers or {}, None)


class GitHubTransportTests(unittest.TestCase):
    def setUp(self):
        open_request = patch("github.urllib.request.urlopen")
        sleep = patch("github.time.sleep")
        self.open = open_request.start()
        self.sleep = sleep.start()
        self.addCleanup(open_request.stop)
        self.addCleanup(sleep.stop)
        self.api = GitHub("test/echo", "synthetic-token", "synthetic-publisher")

    def test_reads_recover_from_a_transient_status_and_connection_loss(self):
        self.open.side_effect = [http_error(503), TimeoutError(), io.BytesIO(b'{"sha":"abc"}')]
        self.assertEqual(self.api.get("git/ref/heads/main"), {"sha": "abc"})
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual([item.args[0] for item in self.sleep.call_args_list], [0.25, 1])

    def test_unavailable_reads_are_bounded_and_report_only_the_endpoint_path(self):
        self.open.side_effect = urllib.error.URLError("remote provider detail")
        with self.assertRaises(APIUnavailable) as failure:
            self.api.get("test?parameter=secret")
        self.assertEqual(self.open.call_count, 3)
        self.assertNotIn("secret", str(failure.exception))
        self.assertNotIn("provider detail", str(failure.exception))

    def test_writes_are_never_replayed_after_a_timeout_or_server_error(self):
        for error in (TimeoutError(), http_error(502)):
            with self.subTest(error=type(error)):
                self.open.reset_mock()
                self.open.side_effect = error
                with self.assertRaises(APIUnavailable):
                    self.api.post("issues/7/comments", {"body": "sandbox fixture"})
                self.open.assert_called_once()
        self.sleep.assert_not_called()

    def test_rate_limit_delays_above_read_budget_stop_immediately(self):
        self.open.side_effect = http_error(403, {"Retry-After": "60"})
        with self.assertRaisesRegex(APIUnavailable, "HTTP 403"):
            self.api.get("pulls/8")
        self.open.assert_called_once()
        self.sleep.assert_not_called()

    def test_small_retry_after_is_respected_on_a_read(self):
        self.open.side_effect = [http_error(429, {"Retry-After": "2"}), io.BytesIO(b"{}")]
        self.assertEqual(self.api.get("pulls/8"), {})
        self.sleep.assert_called_once_with(2)

    def test_authorization_and_tls_failures_are_not_retried(self):
        self.open.side_effect = http_error(403)
        with self.assertRaises(APIError):
            self.api.get("pulls/8")
        self.open.assert_called_once()
        self.open.reset_mock()
        self.open.side_effect = urllib.error.URLError(ssl.SSLError("private certificate detail"))
        with self.assertRaisesRegex(APIUnavailable, "TLS failure") as failure:
            self.api.get("pulls/8")
        self.assertNotIn("certificate detail", str(failure.exception))
        self.open.assert_called_once()
        self.sleep.assert_not_called()

    def test_issue_closure_queries_actual_closer_with_read_credential(self):
        event = {"createdAt": "2026-12-04T17:20:58Z", "closer": {"__typename": "PullRequest",
                 "number": 21, "merged": True, "baseRefName": "main", "mergeCommit": {"oid": "a" * 40},
                 "repository": {"nameWithOwner": "test/echo"}}}
        issue = {"state": "CLOSED", "stateReason": "COMPLETED", "timelineItems": {"nodes": [event]}}
        response = {"data": {"repository": {"issue": issue}}}
        self.open.return_value = io.BytesIO(json.dumps(response).encode())
        self.assertEqual(self.api.issue_closure(20), {"state": "CLOSED", "stateReason": "COMPLETED", "event": event})
        request = self.open.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertTrue(request.full_url.endswith("/graphql"))
        self.assertEqual(request.get_header("Authorization"), "Bearer synthetic-token")
        payload = json.loads(request.data)
        self.assertEqual(payload["variables"], {"owner": "test", "name": "echo", "number": 20})
        self.assertIn("timelineItems(last: 1, itemTypes: [CLOSED_EVENT])", payload["query"])
        self.assertNotIn("closedByPullRequestsReferences", payload["query"])
        for bad in ({**response, "errors": [{"message": "private detail"}]}, {"data": None},
                    {"data": {"repository": {"issue": None}}}):
            self.open.return_value = io.BytesIO(json.dumps(bad).encode())
            with self.assertRaises(APIUnavailable):
                self.api.issue_closure(20)

    def test_bad_json_is_never_returned_as_evidence(self):
        self.open.return_value = io.BytesIO(b'{"private response":')
        with self.assertRaisesRegex(APIUnavailable, "malformed JSON") as failure:
            self.api.get("pulls/8")
        self.assertNotIn("private response", str(failure.exception))
        self.open.assert_called_once()


if __name__ == "__main__":
    unittest.main()
