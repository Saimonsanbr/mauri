"""Easing curves, spring physics, and color interpolation utilities."""

from __future__ import annotations

import math
from typing import Callable

import skia

ColorTuple = tuple[int, int, int, int]  # (R, G, B, A) 0..255


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def linear(t: float) -> float:
    return clamp(t)


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_cubic(t: float) -> float:
    t = clamp(t)
    return t ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def ease_out_expo(t: float) -> float:
    t = clamp(t)
    return 1.0 if t >= 1.0 else 1.0 - (2.0 ** (-10.0 * t))


def ease_out_back(t: float) -> float:
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def spring(t: float) -> float:
    """Underdamped spring curve that settles smoothly at 1.0."""
    t = clamp(t)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return 1.0 - math.exp(-6.5 * t) * math.cos(10.5 * t)


def swing_damped(t: float) -> float:
    """Oscillating damped pendulum value from 1.0 decaying to 0.0."""
    t = clamp(t)
    if t >= 1.0:
        return 0.0
    return math.exp(-4.5 * t) * math.cos(11.0 * t)


EASINGS: dict[str, Callable[[float], float]] = {
    "linear": linear,
    "ease_out_cubic": ease_out_cubic,
    "ease_in_cubic": ease_in_cubic,
    "ease_in_out_cubic": ease_in_out_cubic,
    "ease_out_expo": ease_out_expo,
    "ease_out_back": ease_out_back,
    "spring": spring,
}


def eval_easing(name: str, t: float) -> float:
    fn = EASINGS.get(name, ease_out_cubic)
    return fn(t)


def eval_progress(t: float, start: float, duration: float, easing: str = "ease_out_cubic") -> float:
    if t <= start:
        return 0.0
    if duration <= 0.0:
        return 1.0
    raw = (t - start) / duration
    if raw >= 1.0:
        return 1.0
    return eval_easing(easing, raw)


def parse_color(color: str, alpha_override: float | None = None) -> ColorTuple:
    """Parse #RGB, #RRGGBB, #RRGGBBAA into (r, g, b, a)."""
    s = color.strip()
    if s.lower() == "transparent":
        return (0, 0, 0, 0)
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            r, g, b = int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16)
            a = 255
        elif len(h) == 6:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            a = 255
        elif len(h) == 8:
            r, g, b, a = (
                int(h[0:2], 16),
                int(h[2:4], 16),
                int(h[4:6], 16),
                int(h[6:8], 16),
            )
        else:
            raise ValueError(f"Invalid hex color: {color!r}")
    else:
        raise ValueError(f"Unsupported color format (use #RRGGBB or #RRGGBBAA): {color!r}")

    if alpha_override is not None:
        a = int(round(a * clamp(alpha_override)))
    return (r, g, b, a)


def to_skia_color(rgba: ColorTuple, opacity: float = 1.0) -> int:
    r, g, b, a = rgba
    a_final = int(round(a * clamp(opacity)))
    return skia.ColorSetARGB(a_final, r, g, b)


def color_str_to_skia(color: str, opacity: float = 1.0) -> int:
    return to_skia_color(parse_color(color), opacity=opacity)


def lerp_color(c1: ColorTuple, c2: ColorTuple, t: float) -> ColorTuple:
    u = clamp(t)
    return (
        int(round(lerp(c1[0], c2[0], u))),
        int(round(lerp(c1[1], c2[1], u))),
        int(round(lerp(c1[2], c2[2], u))),
        int(round(lerp(c1[3], c2[3], u))),
    )
