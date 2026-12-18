"""Pack a folder of page images into a .cbz (a .cbz is just a zip with another name)."""
import zipfile
from pathlib import Path

from config import IMAGE_EXTENSIONS


def make_cbz(folder: Path, cbz_path: Path, extensions=IMAGE_EXTENSIONS) -> int:
    """Zip the images of `folder` into `cbz_path` and return how many pages went in.

    - sorted(): the filesystem returns files in any order; readers may follow the archive order.
    - ZIP_STORED: webp/jpg are already compressed, deflating them wastes time for no gain.
    - Only image files are added, so stray Thumbs.db / .part files never end up in the book.
    - Written to "<name>.cbz.part" and renamed at the end: a crash can never leave a broken
      file that looks finished. The zip is also test-read before the rename.
    """
    partfile = cbz_path.with_name(cbz_path.name + ".part")
    pages = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in extensions)
    if not pages:
        raise ValueError(f"no image files found in {folder}")
    try:
        with zipfile.ZipFile(partfile, "w", compression=zipfile.ZIP_STORED) as zf:
            for path in pages:
                zf.write(path, arcname=path.relative_to(folder).as_posix())
        with zipfile.ZipFile(partfile) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise zipfile.BadZipFile(f"corrupt entry in archive: {bad}")
        partfile.replace(cbz_path)
    except BaseException:
        partfile.unlink(missing_ok=True)
        raise
    return len(pages)