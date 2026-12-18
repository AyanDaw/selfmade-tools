import json
import random
import sys
import zipfile
from pathlib import Path
from time import sleep

import requests

# Temp vars
comic_name = "Comic"
chapter = "1"


class FileCorruptedError(Exception):
    """File is corrupted"""


class UnsupportedTypeError(Exception):
    """Server sent something that is not a known image type"""


EXT_DICT = {
    "image/webp": ".webp",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/jpg": ".jpg",
    "image/avif": ".avif",
}

cbz_file = f"{comic_name} v{int(chapter):03d}.cbz"
file: Path = Path(__file__).parent
jsonfile: Path = file / "url.json"
destination = Path.home() / "Downloads" / "comixliripper" / f"{comic_name} v{int(chapter):03d}"

def show_progress(index: int, total: int):
    downloadProgress = int((index/total)*50)
    percent = int((index/total)*100)
    print(f"Download progress: [{'#'*(downloadProgress)}{' '*(50-downloadProgress)}] [{percent:03d}%]", end='\033[F')


def download_content(url: str) -> tuple[bytes, str]:
    response = requests.get(url, timeout=30)
    if response.status_code == 429:
        wait = response.headers.get("Retry-After", "")
        wait = int(wait) if wait.isdigit() else 450
        print(f"Rate limit hit! Sleeping for {wait}s")
        sleep(wait)
    response.raise_for_status()
    expected = response.headers.get("Content-Length")
    if expected is not None and len(response.content) != int(expected):
        raise FileCorruptedError(f"expected {expected} bytes, got {len(response.content)}")
    contentType = response.headers.get("Content-Type", "").split(';')[0].strip().lower()
    ext = EXT_DICT.get(contentType)
    if ext is None:
        raise UnsupportedTypeError(f"unsupported type: {contentType or 'missing'}")
    return (response.content, ext)


def make_cbz(folder: Path, cbz_path: Path) -> None:
    partfile = cbz_path.with_name(cbz_path.name + ".part")
    with zipfile.ZipFile(partfile, "w", compression=zipfile.ZIP_STORED) as zf:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                zf.write(path, arcname=path.relative_to(folder)) # Keep the folders as it is
    partfile.replace(target=cbz_path)


def main():
    try:
        destination.mkdir(parents=True, exist_ok=True)
        with open(jsonfile, 'r', encoding='utf-8') as filelist:
            data = json.load(filelist)
    except (OSError, json.JSONDecodeError) as e:
        print(e)
        sys.exit(1)
    unsuccessful = []
    totalPages = len(data)
    for index, url in enumerate(data, start=1):
        if any(destination.glob(f"page-{index:03d}.*")):
            print(f"[{index:02d}/{totalPages:02d}] page-{index:03d} already exists, skipping.\033[K")
            show_progress(index=index, total=totalPages)
            sleep(0.05)
            continue
        if index > 1:
            sleep(random.uniform(1, 1.5))
        try:
            content, ext = download_content(url)
            filename: Path = destination / f"{comic_name} v{int(chapter):03d} page-{index:03d}{ext}"
            with open(filename, "wb") as downloadfile:
                downloadfile.write(content)
            print(f"[{index:02d}/{totalPages:02d}] {filename.name}  {len(content)} bytes\033[K")
        except requests.Timeout as timeout:
            unsuccessful.append(index)
            print("timeout", timeout, '\033[K')
        except requests.RequestException as e:
            unsuccessful.append(index)
            print(f"request exception {e}", '\033[K')
        except FileCorruptedError as e:
            unsuccessful.append(index)
            print(f"This file is corrupted: {e}", '\033[K')
        except UnsupportedTypeError as e:
            unsuccessful.append(index)
            print(f"Skipped: {e}", '\033[K')
        except Exception as e:  # noqa: BLE001
            unsuccessful.append(index)
            print(f" random error {e}", '\033[K')
        show_progress(index=index, total=totalPages)
    print("\n\nFailures: ", unsuccessful, '\033[K')
    if not unsuccessful:
        cbz_path = destination.parent / f"{cbz_file}"
        make_cbz(folder= destination, cbz_path= cbz_path)
        print(f"{cbz_file} CBZ file is at: \"{cbz_path}\"")
    else:
        print("because of failures CBZ file isnot made")

if __name__ == "__main__":
    main()