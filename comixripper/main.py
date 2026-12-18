"""Entry point.

    python main.py <chapter link>
    python main.py <chapter link> --name "Comic" --chapter 12 --out ~/Comics --headed
    python main.py --from-json url.json --name "Comic" --chapter 1      (your old workflow)

Re-running the same command is safe: finished pages are skipped, so only missing pages download.
"""
import argparse
import json
import random
import sys
from pathlib import Path
from time import sleep

import config
import requests
from display import end_progress, show_progress, status
from fetcher import FileCorruptedError, UnsupportedTypeError, download_with_retry
from naming import cbz_name, chapter_name, page_name, page_prefix
from packer import make_cbz
from scraper import ChapterInfo, ScrapeError, scrape_chapter


def already_downloaded(destination: Path, prefix: str) -> bool:
    """True if "<prefix>.<image extension>" exists. Any extension counts (it isn't known before the
    request), and leftover ".part" files from a crash are ignored."""
    return any(p.suffix.lower() in config.IMAGE_EXTENSIONS for p in destination.glob(f"{prefix}.*"))


def download_chapter(comic_name: str, chapter: str, urls: list[str],
                     destination: Path) -> tuple[list[int], dict[int, str]]:
    """Your download loop. Returns (failed page numbers, reason per failed page)."""
    unsuccessful: list[int] = []
    reasons: dict[int, str] = {}
    totalPages = len(urls)

    def record_failure(index: int, reason: str) -> None:
        unsuccessful.append(index)
        reasons[index] = reason
        status(f"[{index:02d}/{totalPages:02d}] {reason}")

    made_request = False
    for index, url in enumerate(urls, start=1):
        prefix = page_prefix(comic_name, chapter, index)
        if already_downloaded(destination, prefix):
            status(f"[{index:02d}/{totalPages:02d}] {prefix} already exists, skipping")
            show_progress(index=index, total=totalPages)
            sleep(config.SKIP_SLEEP)
            continue
        if made_request:  # only wait if the previous page really hit the server
            sleep(random.uniform(*config.SLEEP_RANGE))
        made_request = True
        try:
            content, ext = download_with_retry(url)
            filename: Path = destination / page_name(comic_name, chapter, index, ext)
            partfile = filename.with_name(filename.name + ".part")
            with open(partfile, "wb") as downloadfile:
                downloadfile.write(content)
            partfile.replace(filename)  # a half-written page never looks finished
            status(f"[{index:02d}/{totalPages:02d}] {filename.name}  {len(content)} bytes")
        except requests.Timeout as timeout:
            record_failure(index, f"timeout {timeout}")
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else "?"
            record_failure(index, f"HTTP error {code}")
        except requests.RequestException as e:
            record_failure(index, f"request exception {e}")
        except FileCorruptedError as e:
            record_failure(index, f"This file is corrupted: {e}")
        except UnsupportedTypeError as e:
            record_failure(index, f"Skipped: {e}")
        except Exception as e:  # noqa: BLE001
            record_failure(index, f"random error {e}")
        show_progress(index=index, total=totalPages)
    return unsuccessful, reasons


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download a comic chapter and pack it into a .cbz")
    parser.add_argument("url", nargs="?", help="link of the chapter page")
    parser.add_argument("--from-json", metavar="FILE", help="use a JSON list of image URLs instead of a link")
    parser.add_argument("--name", help="comic name (default: read from the page)")
    parser.add_argument("--chapter", help="chapter number (default: read from the page)")
    parser.add_argument("--out", type=Path, default=config.DEFAULT_OUTPUT_DIR, help="output folder")
    parser.add_argument("--headed", action="store_true", help="show the browser window (if headless is blocked)")
    args = parser.parse_args(argv)
    if bool(args.url) == bool(args.from_json):
        parser.error("give either a chapter link or --from-json FILE")
    return args


def get_chapter(args: argparse.Namespace) -> ChapterInfo:
    if args.from_json:
        with open(args.from_json, "r", encoding="utf-8") as listfile:
            urls = json.load(listfile)
        if not isinstance(urls, list) or not all(isinstance(u, str) for u in urls):
            raise ValueError("the JSON file must contain a list of URL strings")
        info = ChapterInfo(comic_name=None, chapter=None, urls=urls)
    else:
        status("Opening the chapter in a browser and collecting page links...")
        info = scrape_chapter(args.url, headed=args.headed)
    info.comic_name = args.name or info.comic_name
    info.chapter = args.chapter or info.chapter
    return info


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        info = get_chapter(args)
    except (ScrapeError, OSError, ValueError) as e:  # ValueError includes json.JSONDecodeError
        print(f"Error: {e}")
        return 1
    if not info.urls:
        print("Error: no page links found.")
        return 1
    if not info.comic_name or not info.chapter:
        print("Error: comic name or chapter could not be read; pass --name and --chapter.")
        return 1

    destination = args.out / chapter_name(info.comic_name, info.chapter)
    try:
        destination.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"Error: {e}")
        return 1

    print(f"{info.comic_name} - chapter {info.chapter}: {len(info.urls)} pages -> {destination}")
    try:
        unsuccessful, reasons = download_chapter(info.comic_name, info.chapter, info.urls, destination)
    except KeyboardInterrupt:
        end_progress()
        print("Interrupted. Run the same command again to continue where it stopped.")
        return 130
    end_progress()

    print("Failures: ", unsuccessful)
    for page, reason in reasons.items():
        print(f"  page {page}: {reason}")
    if unsuccessful:
        print("Because of failures the CBZ file is not made. Run the same command again to retry only these pages.")
        return 1

    cbz_path = destination.parent / cbz_name(info.comic_name, info.chapter)
    try:
        count = make_cbz(folder=destination, cbz_path=cbz_path)
    except (OSError, ValueError) as e:
        print(f"Error while making the CBZ: {e}")
        return 1
    print(f"{cbz_path.name} ({count} pages) is at: \"{cbz_path}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())