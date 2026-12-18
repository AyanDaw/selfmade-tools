import json
import random
import sys  # FIX 1
from pathlib import Path
from time import sleep

import requests


class FileCorruptedError(Exception):
    """File is corrupted"""


class UnsupportedTypeError(Exception):  # FIX 5
    """Server sent something that is not a known image type"""


EXT_DICT = {
    "image/webp": ".webp",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/jpg": ".jpg",
    "image/avif": ".avif",
}

file: Path = Path(__file__).parent
jsonfile: Path = file / "url.json"
destination = Path.home() / "Downloads" / "comixliripper"
try:
    destination.mkdir(parents=True, exist_ok=True)
    with open(jsonfile, 'r', encoding='utf-8') as filelist:
        data = json.load(filelist)
except (OSError, json.JSONDecodeError) as e:
    print(e)
    sys.exit(1)  # FIX 1
unsuccessful = []
totalPages = len(data)
for index, url in enumerate(data, start=1):
    if any(destination.glob(f"page-{index:03d}.*")):
        print(f"[{index:02d}/{totalPages:02d}] page-{index:03d} already exists, skipping", ' '*100)
        downloadProgress = int((index/totalPages)*50)
        print(f"Download progress: [{'#'*(downloadProgress)}{' '*(50-downloadProgress)}] [{index:02d}/{totalPages:02d}]", end='\033[F')
        sleep(0.5)
        continue
    if index > 1:
        sleep(random.uniform(1, 2.5))
    try:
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
        filename: Path = destination / f"page-{index:03d}{ext}"
        with open(filename, "wb") as downloadfile:
            downloadfile.write(response.content)
        print(f"[{index:02d}/{totalPages:02d}] {filename.name}  {len(response.content)} bytes", ' '*100)
    except requests.Timeout as timeout:
        unsuccessful.append(index)
        print("timeout", timeout)
    except requests.RequestException as e:
        unsuccessful.append(index)
        print(f"request exception {e}")
    except FileCorruptedError as e:
        unsuccessful.append(index)
        print(f"This file is corrupted: {e}")
    except UnsupportedTypeError as e:
        unsuccessful.append(index)
        print(f"Skipped: {e}")
    except Exception as e:
        unsuccessful.append(index)
        print(f" random error {e}")
    downloadProgress = int((index/totalPages)*50)
    print(f"Download progress: [{'#'*(downloadProgress)}{' '*(50-downloadProgress)}] [{index:02d}/{totalPages:02d}]", end='\033[F')
print("\nFailures: ", unsuccessful)