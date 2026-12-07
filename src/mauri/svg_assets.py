"""Built-in clean vector SVG icons and SVG rendering helper via Skia SVGDOM."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import skia

from mauri.easing import color_str_to_skia

ICONS_DIR = Path(__file__).parent / "assets" / "icons"

# Crisp editorial vector icons (viewBox 0 0 100 100)
BUILTIN_SVGS: dict[str, str] = {
    "woman": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 110">
  <circle cx="30" cy="14" r="10" fill="#000000"/>
  <path d="M19 30 C19 26 23 25 30 25 C37 25 41 26 41 30 L48 56 C49 59 44 61 43 58 L38 40 L45 74 L37 74 L37 102 C37 106 31 106 31 102 L31 74 L29 74 L29 102 C29 106 23 106 23 102 L23 74 L15 74 L22 40 L17 58 C16 61 11 59 12 56 Z" fill="#000000"/>
</svg>""",
    "person": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 110">
  <circle cx="30" cy="14" r="10" fill="#000000"/>
  <path d="M18 30 C18 26 22 25 30 25 C38 25 42 26 42 30 L45 60 C45 63 40 63 40 60 L38 39 L38 102 C38 106 32 106 32 102 L32 68 L28 68 L28 102 C28 106 22 106 22 102 L22 39 L20 60 C20 63 15 63 15 60 Z" fill="#000000"/>
</svg>""",
    "crown": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M15 72 L10 34 L32 50 L50 24 L68 50 L90 34 L85 72 Z" fill="#000000"/>
  <rect x="16" y="76" width="68" height="8" rx="3" fill="#000000"/>
  <circle cx="10" cy="30" r="4.5" fill="#000000"/>
  <circle cx="50" cy="20" r="5" fill="#000000"/>
  <circle cx="90" cy="30" r="4.5" fill="#000000"/>
</svg>""",
    "eye": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M14 55 C26 36 74 36 86 55 C74 74 26 74 14 55 Z" fill="none" stroke="#1A1A1A" stroke-width="5" stroke-linejoin="round"/>
  <circle cx="50" cy="55" r="12" fill="none" stroke="#1A1A1A" stroke-width="4.5"/>
  <circle cx="50" cy="55" r="5" fill="#1A1A1A"/>
  <path d="M22 38 C36 25 64 25 78 38" fill="none" stroke="#D32F2F" stroke-width="4" stroke-linecap="round"/>
</svg>""",
    "nose": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M40 16 C40 34 45 48 56 62 C61 68 57 76 48 76 L39 76 C36 76 35 80 39 83" fill="none" stroke="#1A1A1A" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M51 22 C54 36 60 48 70 60" fill="none" stroke="#D32F2F" stroke-width="4" stroke-dasharray="6,6" stroke-linecap="round"/>
</svg>""",
    "jaw": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M26 42 C26 20 74 20 74 42 C74 62 66 78 50 86 C34 78 26 62 26 42 Z" fill="none" stroke="#1A1A1A" stroke-width="5"/>
  <path d="M31 64 C38 75 44 82 50 86 C56 82 62 75 69 64" fill="none" stroke="#D32F2F" stroke-width="4.5" stroke-dasharray="6,5" stroke-linecap="round"/>
</svg>""",
    "syringe": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <g transform="rotate(-45 50 50)">
    <rect x="38" y="28" width="24" height="44" rx="4" fill="none" stroke="#1A1A1A" stroke-width="4.5"/>
    <rect x="40" y="46" width="20" height="24" fill="#D32F2F" opacity="0.85"/>
    <line x1="50" y1="12" x2="50" y2="28" stroke="#1A1A1A" stroke-width="4.5" stroke-linecap="round"/>
    <line x1="39" y1="12" x2="61" y2="12" stroke="#1A1A1A" stroke-width="5" stroke-linecap="round"/>
    <line x1="50" y1="72" x2="50" y2="90" stroke="#1A1A1A" stroke-width="4" stroke-linecap="round"/>
    <line x1="43" y1="38" x2="51" y2="38" stroke="#1A1A1A" stroke-width="3"/>
    <line x1="43" y1="48" x2="51" y2="48" stroke="#1A1A1A" stroke-width="3"/>
    <line x1="43" y1="58" x2="51" y2="58" stroke="#1A1A1A" stroke-width="3"/>
  </g>
</svg>""",
    "pill": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <rect x="30" y="18" width="40" height="64" rx="14" fill="none" stroke="#1A1A1A" stroke-width="5"/>
  <line x1="36" y1="28" x2="64" y2="28" stroke="#1A1A1A" stroke-width="4"/>
  <ellipse cx="50" cy="54" rx="8" ry="12" fill="none" stroke="#D32F2F" stroke-width="4.5"/>
</svg>""",
    "legs": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <path d="M32 16 L44 50 L36 86" fill="none" stroke="#1A1A1A" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M68 16 L56 50 L64 86" fill="none" stroke="#1A1A1A" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="31" y="45" width="38" height="10" rx="2" fill="#D32F2F"/>
</svg>""",
    "shirt_hanger": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 310">
  <!-- Hanger hook & triangle -->
  <path d="M132 34 C132 18 154 18 154 32 C154 42 140 46 140 56" fill="none" stroke="#1C1C1E" stroke-width="5" stroke-linecap="round"/>
  <path d="M140 56 L36 106 L244 106 Z" fill="none" stroke="#1C1C1E" stroke-width="4.5" stroke-linejoin="round"/>
  <!-- T-shirt silhouette -->
  <path d="M98 106 L112 106 C118 122 162 122 168 106 L182 106 L258 154 L230 194 L196 172 L196 294 L84 294 L84 172 L50 194 L22 154 Z" fill="#FAF9F5" stroke="#1C1C1E" stroke-width="4.5" stroke-linejoin="round"/>
  <!-- Collar inner curve -->
  <path d="M112 106 C120 128 160 128 168 106" fill="none" stroke="#1C1C1E" stroke-width="4"/>
</svg>""",
    "chart_up": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <polyline points="14,76 38,52 54,62 84,26" fill="none" stroke="#D32F2F" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
  <polyline points="66,26 84,26 84,44" fill="none" stroke="#D32F2F" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
  <line x1="12" y1="84" x2="88" y2="84" stroke="#1A1A1A" stroke-width="5" stroke-linecap="round"/>
</svg>""",
    "check": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <polyline points="20,54 42,74 82,28" fill="none" stroke="#000000" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>
</svg>""",
}


def list_builtin_icons() -> list[str]:
    names = set(BUILTIN_SVGS.keys())
    if ICONS_DIR.exists():
        for p in ICONS_DIR.glob("*.svg"):
            names.add(p.stem)
    return sorted(names)


@lru_cache(maxsize=128)
def load_svg_bytes(src: str, base_dir: str = "") -> bytes:
    if src.startswith("builtin:"):
        name = src.split(":", 1)[1].strip()
        if name in BUILTIN_SVGS:
            return BUILTIN_SVGS[name].encode("utf-8")
        icon_file = ICONS_DIR / f"{name}.svg"
        if icon_file.exists():
            return icon_file.read_bytes()
        raise FileNotFoundError(
            f"Unknown builtin icon {name!r}. Available: {', '.join(list_builtin_icons())}"
        )

    p = Path(src)
    if not p.is_absolute() and base_dir:
        p = Path(base_dir) / p
    if not p.exists():
        raise FileNotFoundError(f"SVG file not found: {p}")
    return p.read_bytes()


def draw_svg(
    canvas: skia.Canvas,
    src: str,
    width: float,
    height: float | None = None,
    tint: str | None = None,
    opacity: float = 1.0,
    base_dir: str = "",
) -> tuple[float, float]:
    """Draw an SVG at (0, 0) with given width (and optional height), returning (w, h)."""
    svg_bytes = load_svg_bytes(src, base_dir=base_dir)
    stream = skia.MemoryStream(svg_bytes)
    dom = skia.SVGDOM.MakeFromStream(stream)
    if dom is None:
        raise ValueError(f"Failed to parse SVG: {src!r}")

    container = dom.containerSize()
    nat_w = container.width() if container.width() > 0 else 100.0
    nat_h = container.height() if container.height() > 0 else 100.0

    target_w = width
    target_h = height if height is not None else width * (nat_h / nat_w)
    sx = target_w / nat_w
    sy = target_h / nat_h

    needs_layer = tint is not None or opacity < 0.999
    if needs_layer:
        layer_paint = skia.Paint(AntiAlias=True)
        if tint is not None:
            layer_paint.setColorFilter(
                skia.ColorFilters.Blend(color_str_to_skia(tint, opacity), skia.BlendMode.kSrcIn)
            )
        elif opacity < 0.999:
            layer_paint.setAlphaf(max(0.0, min(1.0, opacity)))
        canvas.saveLayer(skia.Rect.MakeWH(target_w, target_h), layer_paint)
    else:
        canvas.save()

    canvas.scale(sx, sy)
    dom.setContainerSize(skia.Size(nat_w, nat_h))
    dom.render(canvas)
    canvas.restore()
    return (target_w, target_h)
