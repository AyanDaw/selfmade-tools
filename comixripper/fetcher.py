"""HTTP only: download one image and verify it. No printing of progress, no saving, no page numbers."""
import random
from time import sleep

import requests
from config import EXT_DICT, MAX_RETRIES, RATE_LIMIT_DEFAULT_WAIT, REQUEST_TIMEOUT


class FileCorruptedError(Exception):
    """File is corrupted"""


class UnsupportedTypeError(Exception):
    """Server sent something that is not a known image type"""


# Temporary problems worth another try. A 404 or an unknown file type is NOT in here:
# asking again would give the same answer.
_RETRY_ERRORS = (
    requests.Timeout,
    requests.ConnectionError,
    requests.exceptions.ChunkedEncodingError,  # body cut short (requests' own corruption check)
    FileCorruptedError,
)
_RETRY_STATUS = {429, 500, 502, 503, 504}


def download_content(url: str) -> tuple[bytes, str]:
    response = requests.get(url, timeout=REQUEST_TIMEOUT)
    if response.status_code == 429:
        wait = response.headers.get("Retry-After", "")
        wait = int(wait) if wait.isdigit() else RATE_LIMIT_DEFAULT_WAIT
        print(f"Rate limit hit! Sleeping for {wait}s")
        sleep(wait)
    response.raise_for_status()
    expected = response.headers.get("Content-Length")
    # requests un-compresses gzip/br bodies, so the sizes only have to match when nothing was compressed.
    if (expected is not None and expected.isdigit()
            and not response.headers.get("Content-Encoding")
            and len(response.content) != int(expected)):
        raise FileCorruptedError(f"expected {expected} bytes, got {len(response.content)}")
    contentType = response.headers.get("Content-Type", "").split(';')[0].strip().lower()
    ext = EXT_DICT.get(contentType)
    if ext is None:
        raise UnsupportedTypeError(f"unsupported type: {contentType or 'missing'}")
    return (response.content, ext)


def download_with_retry(url: str, retries: int = MAX_RETRIES) -> tuple[bytes, str]:
    """download_content(), but temporary errors get another go (1-2 s, then 2-3 s, ... of backoff)."""
    for attempt in range(retries + 1):
        try:
            return download_content(url)
        except _RETRY_ERRORS:
            if attempt == retries:
                raise
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            if status not in _RETRY_STATUS or attempt == retries:
                raise
        sleep(2 ** attempt + random.random())
    raise RuntimeError("unreachable")