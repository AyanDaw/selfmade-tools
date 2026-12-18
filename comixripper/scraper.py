"""Turn a chapter link into (comic name, chapter number, ordered page URLs) using a real browser.

Why a browser: the page only receives each image's `src` when you scroll to it (lazy loading),
so plain `requests` would see empty placeholders. Playwright does the scrolling for us.
"""
import json
import re
import time
from dataclasses import dataclass


class ScrapeError(Exception):
    """The chapter page could not be turned into a list of image URLs."""


@dataclass
class ChapterInfo:
    comic_name: str | None
    chapter: str | None
    urls: list[str]


# Runs inside the page. Returns [[data-page, img src or ""], ...] for every placeholder div.
_JS_COLLECT = """() => [...document.querySelectorAll('.rpage-page')].map((d, i) => {
    const img = d.querySelector('img.rpage-page__img');
    return [d.dataset.page || String(i + 1), img ? img.src : ''];
})"""


def format_chapter(value) -> str | None:
    """12 -> "12", 12.0 -> "12", 10.5 -> "10.5", None -> None."""
    if value is None or value == "":
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_initial_data(raw: str) -> tuple[str | None, str | None]:
    """Read the series title and chapter number from the <script id="initial-data"> JSON.

    The title sits under an oddly named key inside "queries", so we look at the values instead
    of typing the key, and prefer the entry whose id matches read.mangaId.
    """
    data = json.loads(raw)
    read = data.get("read") or {}
    manga_id = read.get("mangaId")
    queries = [q for q in (data.get("queries") or {}).values() if isinstance(q, dict) and q.get("title")]
    title = None
    for query in queries:
        if manga_id is not None and query.get("id") == manga_id:
            title = query["title"]
            break
    if title is None and queries:
        title = queries[0]["title"]
    return title, format_chapter(read.get("chapterNumber"))


def chapter_from_url(url: str) -> str | None:
    """Fallback: ".../5714278-chapter-10-5" -> "10.5"."""
    match = re.search(r"chapter-(\d+(?:[-.]\d+)?)", url)
    return match.group(1).replace("-", ".") if match else None


def scrape_chapter(url: str, headed: bool = False, timeout_s: float = 120) -> ChapterInfo:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise ScrapeError("Playwright is not installed. Run: pip install playwright && "
                          "playwright install chromium") from e

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=not headed)
        except PlaywrightError as e:
            raise ScrapeError(f"could not start the browser ({e}). Did you run "
                              "'playwright install chromium'?") from e
        try:
            page = browser.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                page.wait_for_selector(".rpage-page", timeout=30_000)
            except PlaywrightError as e:
                raise ScrapeError(f"could not open the chapter or find any pages on it ({e}). "
                                  "If the site shows a verification page, try --headed.") from e

            title = chapter = None
            if page.locator("#initial-data").count():
                try:
                    title, chapter = parse_initial_data(
                        page.eval_on_selector("#initial-data", "el => el.textContent"))
                except (json.JSONDecodeError, AttributeError):
                    pass  # fall back to the URL / --name below
            chapter = chapter or chapter_from_url(url)

            # Scroll in steps and remember every src we see. Collecting while scrolling also works
            # if a site ever removes the src of pages that scrolled out of view.
            pages: dict[str, str] = {}
            deadline = time.monotonic() + timeout_s
            while True:
                rows = page.evaluate(_JS_COLLECT)
                for key, src in rows:
                    if src.startswith("http") and key not in pages:
                        pages[key] = src
                if rows and len(pages) >= len(rows):
                    break
                if time.monotonic() > deadline:
                    raise ScrapeError(f"only {len(pages)} of {len(rows)} pages loaded within "
                                      f"{timeout_s:.0f}s; try again or use --headed")
                page.evaluate("window.scrollBy(0, Math.max(400, window.innerHeight * 0.8))")
                page.wait_for_timeout(300)
        finally:
            browser.close()

    def order(item):
        return int(item[0]) if item[0].isdigit() else 0

    urls = [src for _, src in sorted(pages.items(), key=order)]
    return ChapterInfo(comic_name=title, chapter=chapter, urls=urls)