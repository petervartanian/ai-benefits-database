"""Opt-in Safari checks: AIBD_SAFARI_TESTS=1 uv run pytest tests/test_browser_controls.py.

Uses a window of its own, a temporary local site, and a local-only server. It never touches a
window or a tab that it did not open, and at the end it closes the tab that it opened and nothing
else. A site that is already built can be named in AIBD_SAFARI_SITE, which saves the build.

    python tests/test_browser_controls.py SITE_DIR      runs the checks and prints each result
"""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "tests/browser/controls.html"
# The page of checks waits up to six seconds for each step; the whole run stays under this.
PATIENCE_SECONDS = 150


def handler_for(checks_page: bytes) -> type[SimpleHTTPRequestHandler]:
    """The local server: the built site, the page of checks, and three deliberate faults."""

    class Handler(SimpleHTTPRequestHandler):
        failed_search = False

        def log_message(self, *_):
            pass

        def do_GET(self):
            if urlsplit(self.path).path == "/checks.html":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(checks_page)))
                self.end_headers()
                self.wfile.write(checks_page)
                return
            if self.path.startswith("/site/"):
                self.path = self.path.removeprefix("/site")
            test_path = urlsplit(self.path).path
            if test_path in {
                "/slow-compare/benefits.html",
                "/fault-compare/benefits.html",
            }:
                delayed = test_path.startswith("/slow-compare/")
                script = """
                  const originalFetch = window.fetch.bind(window);
                  window.comparisonRequests = 0;
                  window.fetch = function (url, options) {
                    if (String(url).split('?')[0] === 'compare.json') {
                      window.comparisonRequests += 1;
                      if (DELAYED) return new Promise((resolve, reject) => {
                        window.releaseCaseDetails = () => originalFetch(url, options).then(resolve, reject);
                      });
                      if (window.comparisonRequests === 1) return Promise.resolve(new Response('', {status: 503}));
                    }
                    return originalFetch(url, options);
                  };
                """.replace("DELAYED", "true" if delayed else "false")
                html = (Path(self.directory) / "benefits.html").read_text()
                html = html.replace(
                    "<head>", f'<head><base href="/"><script>{script}</script>', 1
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if self.path.startswith("/fault/"):
                self.path = self.path.removeprefix("/fault")
                if (
                    urlsplit(self.path).path == "/search-main.json"
                    and not Handler.failed_search
                ):
                    Handler.failed_search = True
                    self.send_error(503, "Deliberate search failure")
                    return
            try:
                super().do_GET()
            except (BrokenPipeError, ConnectionResetError):
                # A check removed its frame while a file was still on its way.
                pass

    return Handler


def run_checks(site: Path) -> dict:
    """Serve the site, run the page of checks in a Safari window of its own, return its results."""
    handler = handler_for(CHECKS.read_bytes())
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(handler, directory=str(site))
    )
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    address = f"http://127.0.0.1:{server.server_port}/checks.html"
    # The run finds its window by this run's own address, which no other page has, and it scripts
    # a tab only while that tab shows this address. A person who is browsing may take the window
    # over, so at the end the run closes the tab that shows its address and nothing else: the
    # whole window only where that tab is the window's only one.
    script = f"""
        tell application "Safari"
          make new document with properties {{URL:"{address}"}}
          set checkWindow to missing value
          repeat 60 times
            repeat with candidate in windows
              try
                if (URL of current tab of candidate) starts with "{address}" then
                  set checkWindow to id of candidate
                  exit repeat
                end if
              end try
            end repeat
            if checkWindow is not missing value then exit repeat
            delay 0.25
          end repeat
          if checkWindow is missing value then return "unopened"
          set checkResult to "interrupted"
          try
            repeat {PATIENCE_SECONDS * 2} times
              delay 0.5
              set checkTab to current tab of window id checkWindow
              if (URL of checkTab) starts with "{address}" then
                set checkResult to do JavaScript "JSON.stringify({{done: window.done === true, stage: window.stage, total: window.total, results: window.results}})" in checkTab
                if checkResult contains "\\"done\\":true" then exit repeat
              end if
            end repeat
          end try
          try
            set ownWindow to window id checkWindow
            set tabCount to count of tabs of ownWindow
            if tabCount is 1 then
              if (URL of tab 1 of ownWindow) starts with "{address}" then close ownWindow
            else
              repeat with place from tabCount to 1 by -1
                try
                  if (URL of tab place of ownWindow) starts with "{address}" then close tab place of ownWindow
                end try
              end repeat
            end if
          end try
          return checkResult
        end tell
    """
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            check=False,
            text=True,
            capture_output=True,
            timeout=PATIENCE_SECONDS + 120,
        )
        assert result.returncode == 0, result.stderr
        answer = result.stdout.strip()
        assert answer != "unopened", "Safari did not open the page of checks."
        assert (
            answer != "interrupted"
        ), "The page of checks was closed or replaced before it could be read."
        return json.loads(answer)
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


@pytest.mark.skipif(
    sys.platform != "darwin" or os.environ.get("AIBD_SAFARI_TESTS") != "1",
    reason="Requires an explicitly enabled Safari session on macOS.",
)
def test_browser_controls(tmp_path):
    prebuilt = os.environ.get("AIBD_SAFARI_SITE")
    site = Path(prebuilt) if prebuilt else tmp_path
    if not prebuilt:
        from aibd.build import build

        build(
            ROOT / "data/records.json",
            tmp_path,
            ROOT / "data/taxonomy.json",
            ROOT / "data/site.json",
        )
    checks = run_checks(site)
    (tmp_path / "browser-results.json").write_text(json.dumps(checks, indent=2))
    assert checks["done"], checks
    assert checks["total"] and len(checks["results"]) == checks["total"], checks
    failures = [item for item in checks["results"] if not item["passed"]]
    assert not failures, failures


if __name__ == "__main__":
    outcome = run_checks(Path(sys.argv[1]))
    for item in outcome["results"]:
        mark = "pass" if item["passed"] else "FAIL"
        print(mark, "|", item["name"], "|", item.get("error", "")[:300])
    print(
        "done:",
        outcome["done"],
        "| stage:",
        outcome["stage"],
        "|",
        len(outcome["results"]),
        "of",
        outcome.get("total"),
    )
    failed = [item for item in outcome["results"] if not item["passed"]]
    sys.exit(1 if failed or len(outcome["results"]) != outcome.get("total") else 0)
