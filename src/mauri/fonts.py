"""Font management with bundled Oswald & Montserrat and system fallback."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import skia

FONTS_DIR = Path(__file__).parent / "assets" / "fonts"

BUNDLED_FONTS: dict[str, str] = {
    "oswald": "Oswald-Bold.ttf",
    "oswald-bold": "Oswald-Bold.ttf",
    "oswald-medium": "Oswald-Medium.ttf",
    "montserrat": "Montserrat-SemiBold.ttf",
    "montserrat-regular": "Montserrat-Regular.ttf",
    "montserrat-semibold": "Montserrat-SemiBold.ttf",
    "montserrat-bold": "Montserrat-Bold.ttf",
}


@lru_cache(maxsize=64)
def get_typeface(name: str = "Oswald-Bold") -> skia.Typeface:
    """Resolve a bundled font name, a direct .ttf/.otf path, or a system font."""
    key = name.strip().lower()
    if key in BUNDLED_FONTS:
        font_path = FONTS_DIR / BUNDLED_FONTS[key]
        if font_path.exists():
            tf = skia.Typeface.MakeFromFile(str(font_path))
            if tf is not None:
                return tf

    # Direct file path
    p = Path(name)
    if p.exists() and p.is_file():
        tf = skia.Typeface.MakeFromFile(str(p))
        if tf is not None:
            return tf

    # System font lookup
    tf = skia.Typeface(name)
    if tf is not None:
        return tf

    return skia.Typeface.MakeDefault()


def make_font(name: str, size: float) -> skia.Font:
    tf = get_typeface(name)
    font = skia.Font(tf, float(size))
    font.setSubpixel(True)
    font.setEdging(skia.Font.Edging.kAntiAlias)
    return font


def list_bundled_fonts() -> list[str]:
    return sorted(BUNDLED_FONTS.keys())
