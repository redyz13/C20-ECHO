"""GitHub transport. Untrusted values go through JSON and URL encoders."""

import base64
import http.client
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from model import Invalid, SHA, TEST_FILE_LIMIT, allowed_path, check_path, digest
from repair import MAX_FORMAT_FILES


READ_RETRY_DELAYS = (0.25, 1)
TEMPORARY_HTTP_STATUS = {408, 429, 500, 502, 503, 504}


class APIError(Invalid):
    def __init__(self, status, endpoint):
        super().__init__(f"GitHub API {status} for {endpoint.split('?')[0]}")
        self.status = status


class APIUnavailable(OSError):
    """A transport outage cannot classify candidate or authorization evidence."""


def retry_after(error, fallback):
    """Honor rate limits without holding the reconciliation lane."""
    header = error.headers.get("Retry-After") if error.headers else None
    rate_limited = error.code == 429 or (error.code == 403 and error.headers and
                   (header is not None or error.headers.get("X-RateLimit-Remaining") == "0"))
    if not rate_limited and error.code not in TEMPORARY_HTTP_STATUS:
        return False, None
    if header is not None:
        header = header.strip()
        return True, max(float(header), fallback) if header in {"0", "1", "2"} else None
    return True, None if rate_limited else fallback


def quoted(value):
    return urllib.parse.quote(str(value), safe="")


class GitHub:
    def __init__(self, repository, token, publisher=None):
        self.repository = repository
        self.repo = "repos/" + "/".join(quoted(value) for value in repository.split("/"))
        self.token = token
        self.publisher = publisher
        self.origin = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")

    def request(self, method, endpoint, data=None, publish=False, api_version="2022-11-28"):
        token = self.publisher if publish else self.token
        if not token:
            raise Invalid("Missing repository automation credential")
        path = endpoint.split("?")[0]
        request = urllib.request.Request(
            f"{self.origin}/{endpoint}", method=method,
            data=None if data is None else json.dumps(data).encode("utf-8"),
            headers={"Accept": "application/vnd.github+json",
                     "Content-Type": "application/json", "X-GitHub-Api-Version": api_version},
        )
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        delays = (*READ_RETRY_DELAYS, None) if method in {"GET", "HEAD"} else (None,)
        for delay in delays:
            try:
                with urllib.request.urlopen(request, timeout=25) as response:
                    body = response.read(24_000_001)
                break
            except urllib.error.HTTPError as error:
                retryable, wait = retry_after(error, delay or 0)
                if not retryable:
                    raise APIError(error.code, endpoint) from None
                if delay is None or wait is None:
                    raise APIUnavailable(f"GitHub API temporarily unavailable (HTTP {error.code}) for {method} {path}") from None
                time.sleep(wait)
            except ssl.SSLError:
                raise APIUnavailable(f"GitHub API TLS failure for {method} {path}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as error:
                if isinstance(error, urllib.error.URLError) and isinstance(error.reason, ssl.SSLError):
                    raise APIUnavailable(f"GitHub API TLS failure for {method} {path}") from None
                if delay is None:
                    raise APIUnavailable(f"GitHub API connection interrupted for {method} {path}") from None
                time.sleep(delay)
        if len(body) > 24_000_000:
            raise Invalid("GitHub response exceeds the evidence limit")
        try:
            return json.loads(body) if body else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise APIUnavailable(f"GitHub API returned malformed JSON for {method} {path}") from None

    def get(self, path):
        return self.request("GET", f"{self.repo}/{path}")

    def post(self, path, data, publish=False):
        return self.request("POST", f"{self.repo}/{path}", data, publish)

    def pages(self, path, field=None, limit=500):
        query = "&" if "?" in path else "?"
        for page in range(1, (limit + 99) // 100 + 1):
            batch = self.get(f"{path}{query}per_page=100&page={page}")
            batch = batch[field] if field else batch
            yield from batch
            if len(batch) < 100:
                return
        raise Invalid("GitHub collection exceeded the bounded reconciliation window")

    def issue_closure(self, number):
        """Read the actual latest closer, not merely PRs mentioning the Issue."""
        owner, name = self.repository.split("/", 1)
        query = """query($owner: String!, $name: String!, $number: Int!) {
          repository(owner: $owner, name: $name) {
            issue(number: $number) {
              state stateReason
              timelineItems(last: 1, itemTypes: [CLOSED_EVENT]) {
                nodes {
                  ... on ClosedEvent {
                    createdAt
                    closer {
                      __typename
                      ... on PullRequest {
                        number merged baseRefName mergeCommit { oid }
                        repository { nameWithOwner }
                      }
                      ... on Commit { oid }
                    }
                  }
                }
              }
            }
          }
        }"""
        response = self.request("POST", "graphql", {"query": query, "variables": {
            "owner": owner, "name": name, "number": number,
        }})
        # GraphQL can return partial data alongside errors with HTTP 200.
        if not isinstance(response, dict) or response.get("errors"):
            raise APIUnavailable("GitHub GraphQL could not verify Issue closure")
        try:
            issue = response["data"]["repository"]["issue"]
            nodes = issue["timelineItems"]["nodes"]
            if not isinstance(nodes, list) or len(nodes) > 1:
                raise TypeError("Invalid closure timeline")
            if nodes and not isinstance(nodes[0], dict):
                raise TypeError("Invalid closure event")
            return {"state": issue["state"], "stateReason": issue["stateReason"],
                    "event": nodes[0] if nodes else None}
        except (KeyError, TypeError, IndexError):
            raise APIUnavailable("GitHub GraphQL returned incomplete Issue closure evidence") from None

    def cloud_sessions(self, pull, since):
        # Agent Tasks requires the user credential used for Cloud Agent assignments.
        endpoint = f"agents/{self.repo}/tasks"
        sessions = []
        options = {"publish": True, "api_version": "2026-03-10"}
        for page in range(1, 4):
            listing = self.request("GET", f"{endpoint}?since={quoted(since)}&per_page=100&page={page}",
                                   **options)
            tasks = listing["tasks"]
            for task in tasks:
                if not any(item.get("provider") == "github" and item.get("type") == "pull"
                           and (item.get("data") or {}).get("id") in {pull["id"], pull["number"]}
                           for item in task.get("artifacts", [])):
                    continue
                details = self.request("GET", f'{endpoint}/{quoted(task["id"])}', **options)
                if details.get("id") != task["id"]:
                    raise Invalid("Cloud Agent task identity changed")
                matched = []
                for session in details["sessions"]:
                    # Follow-up repairs run against the existing PR branch itself.
                    if (session.get("head_ref") == pull["head"]["ref"]
                            and session.get("base_ref") in {pull["base"]["ref"], pull["head"]["ref"]}):
                        if session.get("task_id") != details["id"]:
                            raise Invalid("Cloud Agent session belongs to another task")
                        matched.append({key: session.get(key) for key in ("id", "state", "created_at", "completed_at")})
                if not matched and details["state"] in {"queued", "in_progress", "waiting_for_user"}:
                    # The task may already identify the PR before its session identifies the branch.
                    matched.append({"id": details["id"], "state": details["state"]})
                sessions.extend({**session, "task_state": details["state"]} for session in matched)
            if len(tasks) < 100:
                return sessions
        raise Invalid("Cloud Agent task window exceeded; completion could not be verified")

    def labels(self, obj, remove=(), add=()):
        live = {label["name"] for label in self.get(f"issues/{obj}")["labels"]}
        for label in sorted(live & set(remove) - set(add)):
            try:
                self.request("DELETE", f"{self.repo}/issues/{obj}/labels/{quoted(label)}")
            except APIError as error:
                if error.status != 404:
                    raise
        additions = sorted(set(add) - live)
        if additions:
            self.post(f"issues/{obj}/labels", {"labels": additions})

    def tree(self, sha):
        if not SHA.fullmatch(sha):
            raise Invalid("Invalid Git revision")
        commit = self.get(f"git/commits/{sha}")
        tree_sha = commit["tree"]["sha"]
        response = self.get(f"git/trees/{tree_sha}?recursive=1")
        if response.get("truncated"):
            raise Invalid("Git tree truncated")
        return tree_sha, {entry["path"]: entry for entry in response["tree"]}

    def file(self, tree, path):
        check_path(path)
        entry = tree.get(path)
        if entry is None:
            return None
        if entry["type"] != "blob" or entry["mode"] != "100644" or entry["size"] > 125_000:
            raise Invalid(f"Non-regular or oversized source: {path}")
        blob = self.get(f'git/blobs/{entry["sha"]}')
        return base64.b64decode(blob["content"]).decode("utf-8")

    def candidate_commit(self, pull, files, parent, base_tree, *, independent=True):
        if not 1 <= len(files) <= (TEST_FILE_LIMIT if independent else MAX_FORMAT_FILES):
            raise Invalid("Publication exceeded its file budget")
        entries = []
        for path, content in sorted(files.items()):
            allowed_path(path, independent)
            blob = self.post("git/blobs", {"content": content, "encoding": "utf-8"}, publish=True)
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        tree = self.post("git/trees", {"base_tree": base_tree, "tree": entries}, publish=True)
        tag = digest([pull, parent, files])
        subject = "test: update independent evidence" if independent else "style: format application files"
        commit = self.post("git/commits", {
            "message": f"{subject} for PR #{pull}\n\nEcho-Publication: {tag}",
            "parents": [parent], "tree": tree["sha"],
        }, publish=True)
        return commit["sha"]

    def restore_independent_commit(self, pull, changes, parent, base_tree):
        if not 1 <= len(changes) <= 6:
            raise Invalid("Independent scope recovery exceeds its file budget")
        entries = []
        for path, oid in sorted(changes.items()):
            allowed_path(path, True)
            if oid is not None and not SHA.fullmatch(oid):
                raise Invalid("Recovery requires an exact Git blob")
            entries.append({"path": path, "mode": "100644", "type": "blob", "sha": oid})
        tree = self.post("git/trees", {"base_tree": base_tree, "tree": entries}, publish=True)
        commit = self.post("git/commits", {"message": f"test: restore independent scope for PR #{pull}",
                                         "parents": [parent], "tree": tree["sha"]}, publish=True)
        return commit["sha"]

    def advance(self, pull, parent, expected_base, commit):
        live = self.get(f'pulls/{pull["number"]}')
        base_ref = live["base"]["ref"]
        if (live["state"] != "open" or not live["draft"] or live["head"]["repo"]["full_name"] != self.repository
                or live["head"]["sha"] != parent or base_ref != "main"
                or self.get(f"git/ref/heads/{quoted(base_ref)}")["object"]["sha"] != expected_base
                or pull.get("current_candidate") and live.get("merge_commit_sha") != pull.get("merge_commit_sha")):
            raise Invalid("PR changed before publication")
        ref = "/".join(quoted(part) for part in live["head"]["ref"].split("/"))
        self.request("PATCH", f"{self.repo}/git/refs/heads/{ref}", {
            "sha": commit, "force": False,
        }, publish=True)

    def ready(self, pull):
        query = """mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id}){
                    pullRequest{isDraft}}}"""
        result = self.request("POST", "graphql", {"query": query, "variables": {"id": pull["node_id"]}}, True)
        if result.get("errors") or result["data"]["markPullRequestReadyForReview"]["pullRequest"]["isDraft"]:
            raise Invalid("GitHub could not mark the PR ready")
