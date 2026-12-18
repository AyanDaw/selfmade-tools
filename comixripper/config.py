"""All tunable settings in one place, so no other file needs editing to change them."""
from pathlib import Path

# Content-Type header -> file extension. An unknown type is treated as a failure on purpose
# (an HTML error page must never be saved as an image). Add new types here when you meet them.
EXT_DICT = {
    "image/webp": ".webp",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/jpg": ".jpg",
    "image/avif": ".avif",
}
IMAGE_EXTENSIONS = frozenset(EXT_DICT.values())

DEFAULT_OUTPUT_DIR = Path.home() / "Downloads" / "comixripper"

REQUEST_TIMEOUT = 30            # seconds before a stuck request is given up
SLEEP_RANGE = (1, 1.5)          # random pause between real downloads (seconds)
SKIP_SLEEP = 0.05               # pause on skipped pages, only so the progress bar is visible
RATE_LIMIT_DEFAULT_WAIT = 450   # used when a 429 answer has no usable Retry-After header
MAX_RETRIES = 2                 # extra attempts for temporary errors (3 tries in total)