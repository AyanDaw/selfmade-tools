"""Pure naming rules: text in, text out. Nothing here touches the disk or the network"""
import re

# "v" is what my first script used. Comic managers such as Komga/Kavita read "v001"
CHAPTER_PREFIX = "v"

_NUMBER = re.compile(r"^(\d+)(?:\.(\d+))?$")


def sanitize(text: str, fallback: str = "Untitled") -> str:
    """Keep letters (any language), digits, space and . _ - ; everything else becomes a space.

    A removed character becomes a space, not nothing, so "Re:Zero" -> "Re Zero" and not "ReZero".
    Square brackets and * ? are removed too, because glob() treats them as special characters.
    """
    cleaned = "".join(ch if (ch.isalnum() or ch in " ._-") else " " for ch in text)
    cleaned = " ".join(cleaned.split()).strip(" .")
    return cleaned or fallback


def chapter_label(chapter: str) -> str:
    """"1" -> "v001", "10.5" -> "v010.5"; anything non-numeric ("Extra") is only sanitized."""
    chapter = chapter.strip()
    match = _NUMBER.match(chapter)
    if match:
        whole, fraction = match.groups()
        label = f"{CHAPTER_PREFIX}{int(whole):03d}"
        return f"{label}.{fraction}" if fraction else label
    return sanitize(chapter, fallback="0")


def chapter_name(comic: str, chapter: str) -> str:
    """"Comic v001" - used for the chapter folder and the .cbz name."""
    return f"{sanitize(comic)} {chapter_label(chapter)}"


def page_prefix(comic: str, chapter: str, index: int, width: int = 3) -> str:
    """Page name without extension. Used for the "already downloaded?" glob check, so the
    format lives in exactly one place and the check can never drift from the real names."""
    return f"{chapter_name(comic, chapter)} p{index:0{width}d}"


def page_name(comic: str, chapter: str, index: int, ext: str, width: int = 3) -> str:
    return page_prefix(comic, chapter, index, width) + ext


def cbz_name(comic: str, chapter: str) -> str:
    return chapter_name(comic, chapter) + ".cbz"