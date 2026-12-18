"""Terminal output: your two-line layout (one status line that gets overwritten + the progress bar).

The cursor-up trick only works if every message fits on ONE terminal row, so status() cuts the
text to the terminal width and erases the rest of the old line with \\033[K (instead of padding
with 100 spaces, which itself wraps on narrow windows). When output is piped to a file there is
no cursor to move, so plain lines are printed instead.
"""
import shutil
import sys

_TTY = sys.stdout.isatty()


def status(message: str) -> None:
    if not _TTY:
        print(message)
        return
    width = shutil.get_terminal_size((80, 20)).columns
    print(f"{message[:width - 1]}\033[K", flush=True)


def show_progress(index: int, total: int) -> None:
    if not _TTY:
        return
    downloadProgress = int((index/total)*50)
    percent = int((index/total)*100)
    print(f"Download progress: [{'#'*(downloadProgress)}{' '*(50-downloadProgress)}] [{percent:03d}%]",
          end='\033[F', flush=True)


def end_progress() -> None:
    """Move the cursor below the bar so the final summary doesn't overwrite it."""
    if _TTY:
        print("\n\n", end="", flush=True)