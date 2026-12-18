"""Fetch a URL as normalized plain text (cached); grep it; check verbatim quotes.

Usage:
  python3 -I scripts/source_text.py URL                 # print the page text (normalized case kept)
  python3 -I scripts/source_text.py URL --grep WORD ... # print 300-char windows around each match
  python3 -I scripts/source_text.py URL --quote "TEXT"  # FOUND or NOT FOUND (exact match after normalization)
PubMed Central / Europe PMC / PubMed pages are read through the Europe PMC API. PDFs go
through pdftotext, in layout and in reading order, and scanned PDFs through OCR
(tesseract), as do the image pages of a PDF that is partly text. Pages that block
scripts: try the Wayback copy,
https://web.archive.org/web/2026/<url>.
"""

from __future__ import annotations

import codecs
import hashlib
import json
import os
import html
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

CACHE = Path(
    os.environ.get("AIBD_PAGE_CACHE", str(Path.home() / ".cache" / "aibd" / "pages"))
)
CACHE.mkdir(parents=True, exist_ok=True)
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15"
)
PMC_PAGE = re.compile(
    r"https?://(?:pmc\.ncbi\.nlm\.nih\.gov/articles|europepmc\.org/article/PMC|"
    r"www\.ncbi\.nlm\.nih\.gov/pmc/articles)/(PMC\d+)"
)
MED_PAGE = re.compile(r"https?://europepmc\.org/(?:abstract|article)/MED/(\d+)")
DOI_PAGE = re.compile(r"https?://(?:dx\.)?doi\.org/(10\.[^\s?#]+)", re.I)
PUBMED = re.compile(r"https?://pubmed\.ncbi\.nlm\.nih\.gov/(\d+)")
CT_PAGE = re.compile(r"https?://(?:www\.)?clinicaltrials\.gov/study/(NCT\d+)")
MSN_PAGE = re.compile(
    r"https?://www\.msn\.com/([a-z]{2}-[a-z]{2})/.*?/ar-([A-Za-z0-9]+)", re.I
)


def soft(text: str) -> str:
    """Unify typography and whitespace but keep case (for display)."""
    text = html.unescape(text)
    pairs = {
        "–": "-",
        "—": "-",
        "−": "-",
        "‑": "-",
        "‐": "-",
        "…": "...",
        "ﬁ": "fi",
        "ﬂ": "fl",
    }
    for a, b in pairs.items():
        text = text.replace(a, b)
    for ch in (" ", " ", " ", " ", " ", " ", " ", " "):
        text = text.replace(ch, " ")
    for ch in ("­", "​", "‌", "‍", "﻿"):
        text = text.replace(ch, "")
    text = re.sub(r"[‘’‚′`´]", "'", text)
    text = re.sub(r"[“”„″]", '"', text)
    return re.sub(r"\s+", " ", text).strip()


def norm(text: str) -> str:
    return soft(text).lower()


def api_urls(url: str) -> list[str]:
    m = PMC_PAGE.match(url)
    if m:
        return [
            f"https://www.ebi.ac.uk/europepmc/webservices/rest/{m.group(1)}/fullTextXML",
            url,
        ]
    m = DOI_PAGE.match(url)
    if m:
        # Publishers often refuse scripts; the same work's indexed text stands in.
        doi = urllib.parse.quote(urllib.parse.unquote(m.group(1)), safe="/")
        return [
            url,
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:%22"
            + doi
            + "%22&resultType=core&format=json",
            "https://api.semanticscholar.org/graph/v1/paper/DOI:"
            + doi
            + "?fields=title,abstract,tldr",
            "https://api.crossref.org/works/" + doi,
        ]
    m = MED_PAGE.match(url) or PUBMED.match(url)
    if m:
        return [
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=EXT_ID:"
            f"{m.group(1)}%20AND%20SRC:MED&resultType=core&format=json",
            url,
        ]
    m = CT_PAGE.match(url)
    if m:
        # A script draws the registry's page. The registry's open API gives the same record.
        return [f"https://clinicaltrials.gov/api/v2/studies/{m.group(1)}", url]
    m = MSN_PAGE.match(url)
    if m:
        # A script draws MSN's page. Its content address gives the article with its publisher.
        return [
            f"https://assets.msn.com/content/view/v2/Detail/{m.group(1)}/{m.group(2)}"
        ]
    return [url]


def msn_article(text: str) -> str:
    """MSN's content address answers in JSON: the title, the publisher, the date, and the body."""
    try:
        data = json.loads(text)
    except ValueError:
        return text
    provider = (data.get("provider") or {}).get("name") or ""
    parts = (
        data.get("title"),
        provider,
        data.get("publishedDateTime"),
        data.get("sourceHref"),
    )
    head = " | ".join(str(part) for part in parts if part)
    return f"<p>{html.escape(head)}</p> {data.get('body') or ''}"


def pdf_text(pdf: Path) -> str:
    """Layout text keeps table rows together. Reading-order and content-order text keep
    each column of a two-column page whole. A scanned PDF has no text, so OCR reads it.
    Where a PDF with text has many pages that are images, OCR reads those pages."""
    parts = []
    for flags in (["-layout"], [], ["-raw"]):
        try:
            parts.append(
                subprocess.run(
                    ["pdftotext", *flags, str(pdf), "-"],
                    capture_output=True,
                    text=True,
                    timeout=120,
                ).stdout
            )
        except Exception:
            pass
    text = " ".join(parts)
    can_ocr = bool(shutil.which("tesseract") and shutil.which("pdftoppm"))
    if len(soft(text)) < 200 and can_ocr:
        return ocr_text(pdf)
    if can_ocr and len(parts) > 1:
        image_pages = textless_pages(parts[1])
        if image_pages:
            text += " " + ocr_text(pdf, pages=image_pages)
    return text


def textless_pages(reading_order_text: str) -> list[int]:
    """The pages of a PDF that carry no text beside pages that do: page images in a
    document that is otherwise text. Returned only when they are at least three pages
    and a fifth of the document, so that a cover or a figure page costs no OCR."""
    pages = reading_order_text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    blank = [
        number
        for number, page in enumerate(pages, start=1)
        if len(re.sub(r"\s+", "", page)) < 40
    ]
    return blank if len(blank) >= 3 and len(blank) * 5 >= len(pages) else []


def ocr_text(pdf: Path, max_pages: int = 60, pages: list[int] | None = None) -> str:
    """OCR of the first pages of a scanned PDF, or of the listed pages only."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            if pages is None:
                subprocess.run(
                    [
                        "pdftoppm",
                        "-r",
                        "300",
                        "-gray",
                        "-l",
                        str(max_pages),
                        str(pdf),
                        f"{tmp}/page",
                    ],
                    capture_output=True,
                    timeout=900,
                )
            else:
                for number in pages[: max_pages * 2]:
                    subprocess.run(
                        [
                            "pdftoppm",
                            "-r",
                            "300",
                            "-gray",
                            "-f",
                            str(number),
                            "-l",
                            str(number),
                            str(pdf),
                            f"{tmp}/page-{number:04d}",
                        ],
                        capture_output=True,
                        timeout=120,
                    )
        except Exception:
            return ""
        pages = []
        for image in sorted(Path(tmp).glob("page-*.pgm")):
            try:
                pages.append(
                    subprocess.run(
                        ["tesseract", str(image), "-"],
                        capture_output=True,
                        text=True,
                        timeout=300,
                    ).stdout
                )
            except Exception:
                continue
        return " ".join(pages)


RENDER_SCRIPT = """
import re, sys
from playwright.sync_api import sync_playwright
url = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_context(user_agent=sys.argv[2]).new_page()
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)
    print(re.sub(r"\\s+", " ", page.evaluate("() => document.body ? document.body.innerText : ''")))
    b.close()
"""


def rendered_text(url: str) -> str | None:
    """Read a page that blocks plain fetches by rendering it in headless Chromium.

    Opt-in with AIBD_RENDER=1, since it needs Playwright (uv run --with playwright)."""
    try:
        run = subprocess.run(
            [
                "uv",
                "run",
                "-q",
                "--with",
                "playwright==1.58.0",
                "python",
                "-c",
                RENDER_SCRIPT,
                url,
                UA,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except Exception:
        return None
    text = soft(run.stdout.strip())
    return (
        text
        if len(text) >= 200 and "Performing security verification" not in text
        else None
    )


def decoded(raw: bytes, ctype: str) -> str:
    """The page's text in its own charset: the header's, the page's own declaration, or UTF-8."""
    header = re.search(r"charset=[\"']?([\w-]+)", ctype, re.IGNORECASE)
    head = raw[:4096].decode("ascii", "replace")
    meta = re.search(r"<meta[^>]+charset=[\"']?([\w-]+)", head, re.IGNORECASE)
    for match in (header, meta):
        if not match:
            continue
        try:
            codecs.lookup(match.group(1))
        except LookupError:
            continue
        return raw.decode(match.group(1), errors="replace")
    return raw.decode("utf-8", errors="replace")


def garbled(text: str) -> bool:
    """A text that was decoded in the wrong charset is full of replacement characters."""
    return text.count("�") > max(20, len(text) // 50)


def fetch_one(url: str) -> str | None:
    key = CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".txt")
    if key.exists() and not garbled(key.read_text()):
        text = key.read_text()
        if text != "__UNFETCHABLE__":
            return text
        rendered = rendered_text(url) if os.environ.get("AIBD_RENDER") else None
        if rendered:
            key.write_text(rendered)
        return rendered
    try:
        run = subprocess.run(
            [
                "curl",
                "-sL",
                "--compressed",
                "--max-time",
                "45",
                "-A",
                UA,
                "-H",
                "Accept: text/html,application/xhtml+xml,application/pdf,*/*",
                "-H",
                "Accept-Language: en-US,en;q=0.9",
                "-w",
                "\\n__CTYPE__%{content_type}__CODE__%{http_code}",
                url,
            ],
            capture_output=True,
            timeout=70,
        )
        raw, _, tail = run.stdout.rpartition(b"\n__CTYPE__")
        tail_s = tail.decode("utf-8", "replace")
        ctype, _, code = tail_s.partition("__CODE__")
        if run.returncode != 0 or not raw.strip() or code.startswith(("4", "5")):
            raise RuntimeError(f"curl failed {code}")
    except Exception:
        rendered = rendered_text(url) if os.environ.get("AIBD_RENDER") else None
        if rendered:
            key.write_text(rendered)
            return rendered
        key.write_text("__UNFETCHABLE__")
        return None
    if "pdf" in ctype.lower() or raw[:5] == b"%PDF-":
        pdf = key.with_suffix(".pdf")
        pdf.write_bytes(raw)
        text = pdf_text(pdf)
    else:
        body = decoded(raw, ctype)
        if "assets.msn.com/content/view" in url:
            body = msn_article(body)
        body = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", body)
        body = re.sub(r"(?is)<br\s*/?>|</(p|div|li|h\d|tr|section|article)>", " ", body)
        body = re.sub(r"(?s)<[^>]+>", " ", body)
        text = body
    text = soft(text)
    if len(text) < 200:
        key.write_text("__UNFETCHABLE__")
        return None
    key.write_text(text)
    return text


def page_text(url: str) -> str | None:
    parts = [t for t in (fetch_one(u) for u in api_urls(url)) if t]
    return " ".join(parts) if parts else None


def quote_found(quote: str, text: str) -> bool:
    # A word that a PDF breaks at a hyphen ("pre- TAAP") matches its unbroken form.
    def joined(value: str) -> str:
        return re.sub(r"-\s+(?=\w)", "-", norm(value))

    q = joined(quote)
    if len(q) < 12:
        return False
    if q in joined(text):
        return True

    # PDF text breaks words at line ends: with a hyphen inside a word ("väsent- ligt"),
    # or with spaces inside Chinese, Japanese or Korean text. Compare the same
    # characters, in the same order, without the line breaks.
    def unbroken(value: str) -> str:
        return re.sub(r"\s+", "", re.sub(r"(?<=\w)-\s+(?=\w)", "", norm(value)))

    if unbroken(quote) in unbroken(text) or re.sub(r"\s+", "", q) in re.sub(
        r"\s+", "", joined(text)
    ):
        return True

    # OCR reads the capital I of "AI" as a lower-case l ("Al", "GenAl", "OpenAl").
    # Compare once more with that reading undone on both sides.
    def ocr_ai(value: str) -> str:
        return norm(re.sub(r"Al\b", "AI", soft(value)))

    return unbroken(ocr_ai(quote)) in unbroken(ocr_ai(text))


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    url = sys.argv[1]
    text = page_text(url)
    if text is None:
        print(
            "UNFETCHABLE: the page could not be read by script. Try the Wayback copy."
        )
        sys.exit(1)
    if "--quote" in sys.argv:
        quote = sys.argv[sys.argv.index("--quote") + 1]
        if quote_found(quote, text):
            print("FOUND")
            return
        words = norm(quote).split()
        low = norm(text)
        best = 0
        for i in range(max(1, len(words) - 4)):
            if " ".join(words[i : i + 5]) in low:
                best += 1
        print(
            f"NOT FOUND (5-word shingles matched: {best} of {max(1, len(words) - 4)}). "
            "Copy the exact passage from the page text."
        )
        sys.exit(1)
    if "--grep" in sys.argv:
        terms = sys.argv[sys.argv.index("--grep") + 1 :]
        low = text.lower()
        shown = 0
        for term in terms:
            for m in re.finditer(re.escape(term.lower()), low):
                print(
                    f"[{term} @ {m.start()}] ...{text[max(0, m.start() - 300):m.end() + 300]}..."
                )
                shown += 1
                if shown > 25:
                    return
        if not shown:
            print("no matches")
        return
    print(text[:60000])
    if len(text) > 60000:
        print(f"\n[truncated: {len(text)} chars; use --grep]")


if __name__ == "__main__":
    main()
