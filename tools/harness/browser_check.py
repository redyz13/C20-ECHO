"""Measure approved responsive-layout fixtures in the exported web app via local WebDriver."""

import argparse
import functools
import html
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from model import BROWSER_FIXTURES, INCREMENTAL_ID, Invalid, browser_settings, layout_passes, object_json, require_fields


WEBDRIVER_ERRORS = {
    "invalid argument", "invalid session id", "javascript error", "no such window",
    "script timeout", "session not created", "timeout", "unknown command", "unknown error", "unsupported operation",
}
SESSION_ERRORS = {
    "timed out waiting for connection": ("browser handshake timed out", True),
    "failed to decode response from marionette": ("Marionette connection lost", True),
    "only supports chrome version": ("driver and browser versions are incompatible", False),
    "cannot find chrome binary": ("Chrome executable unavailable", False),
    "binary is not a firefox executable": ("Firefox executable unavailable", False),
}


class BrowserFailure(Exception):
    def __init__(self, message, transient=False):
        super().__init__(message)
        self.transient = transient


MEASURE = """
const frame = document.querySelector('iframe');
const doc = frame.contentDocument;
if (!doc || doc.readyState !== 'complete' || doc.fonts.status !== 'loaded') return null;
const region = doc.querySelector(arguments[0]);
const elements = arguments[1].map(selector => doc.querySelector(selector));
if (!region || elements.some(element => !element)) return null;
const width = doc.documentElement.clientWidth;
function contained(element) {
  const rect = element.getBoundingClientRect();
  const style = doc.defaultView.getComputedStyle(element);
  return rect.width > 0 && rect.height > 0 && rect.left >= -0.5 && rect.right <= width + 0.5
         && rect.top < frame.contentWindow.innerHeight && rect.bottom > 0
         && style.visibility === 'visible' && Number(style.opacity) > 0;
}
return {viewport: frame.contentWindow.innerWidth, documentWidth: width,
        documentContent: Math.max(doc.documentElement.scrollWidth, doc.body.scrollWidth),
        regionWidth: region.clientWidth, regionContent: region.scrollWidth,
        visible: contained(region) && elements.every(contained)};
"""


def browser_fixtures(root):
    paths = sorted((root / BROWSER_FIXTURES).glob("*.browser.json"))
    if len(paths) > 30:
        raise Invalid("Too many browser verification fixtures")
    return paths


def read_fixture(path):
    if path.stat().st_size > 16_000:
        raise Invalid("Browser fixture exceeds 16000 bytes")
    value = object_json(path.read_text(encoding="utf-8"))
    require_fields(value, ("id", "browser"), "Browser fixture")
    if not isinstance(value["id"], str) or not INCREMENTAL_ID.fullmatch(value["id"]):
        raise Invalid("Browser fixture requires an incremental check ID")
    browser_settings(value["browser"])
    return value


class ExportServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)


class ExportHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, base, **kwargs):
        self.base = base
        super().__init__(*args, **kwargs)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/__echo_browser__":
            args = urllib.parse.parse_qs(url.query)
            route = args.get("route", [""])[0]
            width = args.get("width", [""])[0]
            if not route.startswith("/") or route.startswith("//") or not width.isascii() or not width.isdigit():
                return self.send_error(400)
            page = html.escape(self.base + route, quote=True)
            body = (f'<!doctype html><meta charset="utf-8"><iframe title="Measured view" src="{page}" '
                    f'width="{width}" height="800" style="border:0"></iframe>').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.base:
            if not url.path.startswith(self.base + "/"):
                return self.send_error(404)
            self.path = url.path[len(self.base):]
        super().do_GET()

    def log_message(self, *args):
        pass


def request(origin, path, operation, data=None, method=None, timeout=30):
    req = urllib.request.Request(origin + path, method=method,
                                 data=None if data is None else json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as reply:
            return json.load(reply)["value"]
    except urllib.error.HTTPError as error:
        try:
            with error:
                details = json.loads(error.read(8192))["value"]
            code, message = details["error"], details.get("message", "")
        except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError):
            code, message = "", ""
        diagnostic = code if isinstance(code, str) and code in WEBDRIVER_ERRORS else "unrecognized WebDriver error"
        transient = code == "invalid session id" and operation in {"navigation", "layout measurement"}
        # Report known causes only. Driver messages may contain paths, arguments or page data.
        if operation == "session creation" and code in ("session not created", "unknown error") and isinstance(message, str):
            for signature, (reason, recoverable) in SESSION_ERRORS.items():
                if signature in message.lower():
                    diagnostic = f"{diagnostic}, {reason}"
                    transient = recoverable
                    break
        raise BrowserFailure(f"{operation}: HTTP {error.code} ({diagnostic})", transient) from None
    except (OSError, http.client.HTTPException) as error:
        cause = getattr(error, "reason", error)
        transient = isinstance(cause, ConnectionError) or (
            isinstance(cause, TimeoutError) and operation in {"driver readiness", "session creation"}
        )
        raise BrowserFailure(f"{operation}: {type(cause).__name__}", transient) from None
    except (KeyError, TypeError, ValueError):
        raise BrowserFailure(f"{operation}: malformed WebDriver response") from None


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@contextmanager
def webdriver(engine):
    name = "chromedriver" if engine == "chrome" else "geckodriver"
    env_name = "CHROMEWEBDRIVER" if engine == "chrome" else "GECKOWEBDRIVER"
    exe = name + (".exe" if os.name == "nt" else "")
    directory = os.environ.get(env_name)
    driver = str(Path(directory) / exe) if directory else shutil.which(exe)
    if not driver:
        raise BrowserFailure(f"driver launch: {name} executable unavailable")
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    args = [driver, f"--port={port}"]
    if engine == "firefox":
        args += ["--host", "127.0.0.1"]
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {"GH_TOKEN", "GITHUB_TOKEN", "COPILOT_ASSIGN_TOKEN", "ECHO_STATUS_TOKEN",
                                  "ECHO_LEDGER_KEY", "ECHO_COPILOT_REQUEST_TOKEN", "COPILOT_GITHUB_TOKEN"}}
    try:
        process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    except OSError as error:
        raise BrowserFailure(f"driver launch: {name} ({type(error).__name__})") from None
    session = None
    try:
        stop = time.monotonic() + 10
        while time.monotonic() < stop and process.poll() is None:
            try:
                status = request(origin, "/status", "driver readiness", timeout=1)
                if not isinstance(status, dict) or type(status.get("ready")) is not bool:
                    raise BrowserFailure("driver readiness: malformed WebDriver status")
                if status["ready"]:
                    break
            except BrowserFailure as error:
                if not error.transient:
                    raise
            time.sleep(0.1)
        else:
            code = process.poll()
            if code is not None:
                raise BrowserFailure(f"driver readiness: {name} exited with code {code}")
            raise BrowserFailure(f"driver readiness: {name} did not respond within 10 seconds", transient=True)
        if engine == "chrome":
            options = {"goog:chromeOptions": {"args": ["--headless=new", "--window-size=2600,1000", "--disable-background-networking"]}}
        else:
            options = {"moz:firefoxOptions": {"args": ["-headless"]}}
        opened = request(origin, "/session", "session creation",
                         {"capabilities": {"alwaysMatch": {"browserName": engine, **options}}})
        try:
            session = "/session/" + urllib.parse.quote(opened["sessionId"], safe="")
            version = opened["capabilities"]["browserVersion"]
            if not isinstance(version, str) or not version.strip():
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise BrowserFailure("session creation: missing session ID or browser version") from None
        yield origin, session, version
    finally:
        if session:
            try:
                request(origin, session, "session cleanup", method="DELETE", timeout=5)
            except BrowserFailure as error:
                print(f"Browser {engine}: {error}", file=sys.stderr)
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def measure(origin, session, app, probe, width):
    query = urllib.parse.urlencode({"route": probe["route"], "width": width})
    request(origin, session + "/url", "navigation", {"url": app + "/__echo_browser__?" + query})
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        result = request(origin, session + "/execute/sync", "layout measurement",
                         {"script": MEASURE, "args": [probe["region"], probe["visible"]]})
        if result is not None:
            return result
        time.sleep(0.15)
    return None


def measure_engine(engine, address, fixture):
    probe = fixture["browser"]
    measured = []
    version = None
    for attempt in (1, 2):
        try:
            with webdriver(engine) as (origin, session, browser_version):
                if measured and version != browser_version:
                    raise BrowserFailure("browser version changed between sessions")
                version = browser_version
                for width in probe["widths"][len(measured):]:
                    result = measure(origin, session, address, probe, width)
                    measured.append(result)
                    if not layout_passes(result, width):
                        print(f"Browser {engine}: {fixture['id']} failed at {width}px. "
                              "Visible content or measured horizontal bounds failed.", file=sys.stderr)
            return version, measured
        except BrowserFailure as error:
            message = f"{engine}: {error} (attempt {attempt}/2)"
            if attempt == 2 or not error.transient:
                raise BrowserFailure(message) from None
            print(f"Browser {message}. Reopening this browser session.", file=sys.stderr)


def run(root, dist, output, base):
    fixtures = [(path, read_fixture(path)) for path in browser_fixtures(root)]
    if not fixtures:
        return 0
    if not dist.is_dir():
        raise BrowserFailure("web export unavailable")
    testset = ET.Element("testsuite", name="responsive web layout")
    failures = 0
    handler = functools.partial(ExportHandler, directory=dist, base=base.rstrip("/"))
    with ExportServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            address = f"http://127.0.0.1:{server.server_port}"
            for path, fixture in fixtures:
                probe = fixture["browser"]
                for engine in probe["engines"]:
                    widths = probe["widths"]
                    version, measured = measure_engine(engine, address, fixture)
                    result = {"engine": engine, "version": version, "route": probe["route"], "widths": widths,
                              "measurements": measured}
                    print(json.dumps({"check": fixture["id"], **result}))
                    case = ET.SubElement(testset, "testcase", name=f"[{fixture['id']}] {engine} viewport layout",
                                         classname=path.relative_to(root).as_posix(), file=path.relative_to(root).as_posix())
                    if not all(layout_passes(value, width) for value, width in zip(measured, widths)):
                        ET.SubElement(case, "failure", message="Visible content or measured horizontal bounds failed")
                        failures += 1
                    ET.SubElement(case, "system-out").text = json.dumps(result)
        finally:
            server.shutdown()
            thread.join()
    testset.set("tests", str(len(testset)))
    testset.set("failures", str(failures))
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(testset).write(output, encoding="utf-8", xml_declaration=True)
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        return run(root, root / "frontend/dist", args.output, os.environ.get("EXPO_PUBLIC_BASE_PATH", ""))
    except Invalid as error:
        print(f"Browser fixture rejected: {error}")
        return 3
    except BrowserFailure as error:
        print(f"Browser infrastructure failure: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"Browser infrastructure failure while serving or reading/writing checks: {type(error).__name__}",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
