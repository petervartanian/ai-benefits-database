"""Check the live sitemaps of petervartanian.xyz after a deploy.

Each sitemap must answer 200 as XML, parse, and list only addresses on the apex that answer 200
themselves. scripts/deploy_cloudflare.sh runs this after every deploy and stops on a failure, so a
sitemap that Search Console cannot fetch, or one that lists a dead page, never stays live unseen.

    python3 scripts/check_sitemaps.py [--gone PATH ...]

--gone names addresses that must answer 410 (retired pages that search engines should drop).
"""

from __future__ import annotations

import argparse
import logging
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

ORIGIN = "https://petervartanian.xyz"
SITEMAPS = ("/sitemap.xml", "/aibd/sitemap.xml")
NAMESPACE = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
AGENT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
RETIRED = ("/site-index/", "/publications/eu-legal-statecraft/")

log = logging.getLogger("check_sitemaps")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def fetch(url: str, method: str = "GET") -> tuple[int, str, bytes]:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": AGENT})
    try:
        with OPENER.open(request, timeout=30) as response:
            body = response.read() if method == "GET" else b""
            return response.status, response.headers.get("content-type", ""), body
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("content-type", ""), b""
    except urllib.error.URLError as error:
        log.error("%s: %s", url, error.reason)
        return 0, "", b""


def sitemap_locations(path: str) -> tuple[list[str], list[str]]:
    status, kind, body = fetch(ORIGIN + path)
    if status != 200 or "xml" not in kind:
        return [], [f"{path} answers {status} {kind!r}, not 200 XML"]
    try:
        root = ET.fromstring(body)
    except ET.ParseError as error:
        return [], [f"{path} does not parse: {error}"]
    locations = [(e.text or "").strip() for e in root.iter(NAMESPACE + "loc")]
    if not locations:
        return [], [f"{path} lists no address"]
    foreign = [loc for loc in locations if not loc.startswith(ORIGIN + "/")]
    return locations, [f"{path} lists an address off the site: {loc}" for loc in foreign]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--gone", nargs="*", default=list(RETIRED))
    args = parser.parse_args()
    problems: list[str] = []
    locations: list[str] = []
    for path in SITEMAPS:
        found, faults = sitemap_locations(path)
        problems += faults
        locations += found
        log.info("%s: %d addresses", path, len(found))
    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda loc: fetch(loc, "HEAD")[0], locations))
    problems += [f"{loc} is in a sitemap but answers {s}" for loc, s in zip(locations, statuses) if s != 200]
    for path in args.gone:
        status = fetch(ORIGIN + path, "HEAD")[0]
        if status != 410:
            problems.append(f"retired {path} answers {status}, not 410")
    for problem in problems:
        log.error(problem)
    if problems:
        return 1
    log.info("sitemaps sound: %d addresses answer 200; %d retired pages answer 410", len(locations), len(args.gone))
    return 0


if __name__ == "__main__":
    sys.exit(main())
