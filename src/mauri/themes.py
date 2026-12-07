"""Theme presets and pre-baked Skia background generator (grid, paper grain, vignette)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import skia

from mauri.easing import color_str_to_skia, parse_color
from mauri.schema import ThemeConfig


@dataclass(frozen=True)
class ThemeDefaults:
    background: str
    grid_color: str
    grid_opacity: float
    grain_intensity: float
    vignette_strength: float


PRESETS: dict[str, ThemeDefaults] = {
    "paper_light": ThemeDefaults(
        background="#F2F1EC",
        grid_color="#7A7870",
        grid_opacity=0.10,
        grain_intensity=0.032,
        vignette_strength=0.34,
    ),
    "paper_dark_red": ThemeDefaults(
        background="#681319",
        grid_color="#FFFFFF",
        grid_opacity=0.05,
        grain_intensity=0.038,
        vignette_strength=0.68,
    ),
    "paper_dark": ThemeDefaults(
        background="#17191E",
        grid_color="#FFFFFF",
        grid_opacity=0.06,
        grain_intensity=0.030,
        vignette_strength=0.52,
    ),
    "transparent": ThemeDefaults(
        background="transparent",
        grid_color="#000000",
        grid_opacity=0.0,
        grain_intensity=0.0,
        vignette_strength=0.0,
    ),
}


def bake_background(width: int, height: int, theme: ThemeConfig) -> skia.Image:
    """Pre-render the themed background once into a Skia Image for instant per-frame blitting."""
    surface = skia.Surface(width, height)
    canvas = surface.getCanvas()

    if theme.preset == "transparent" and theme.background is None:
        canvas.clear(skia.Color4f(0, 0, 0, 0))
        return surface.makeImageSnapshot()

    defaults = PRESETS[theme.preset]
    bg_hex = theme.background or defaults.background
    bg_rgba = parse_color(bg_hex)
    canvas.clear(skia.ColorSetARGB(bg_rgba[3], bg_rgba[0], bg_rgba[1], bg_rgba[2]))

    # 1. Subtle graph-paper grid
    if theme.grid.enabled:
        grid_opacity = (
            theme.grid.opacity if theme.grid.opacity is not None else defaults.grid_opacity
        )
        if grid_opacity > 0.0:
            grid_color = theme.grid.color or defaults.grid_color
            paint = skia.Paint(
                Color=color_str_to_skia(grid_color, opacity=grid_opacity),
                StrokeWidth=theme.grid.stroke_width,
                Style=skia.Paint.kStroke_Style,
                AntiAlias=False,
            )
            step = theme.grid.spacing
            # Center-aligned grid looks more balanced
            ox = (width % step) / 2.0
            oy = (height % step) / 2.0
            x = ox
            while x <= width:
                canvas.drawLine(x, 0, x, height, paint)
                x += step
            y = oy
            while y <= height:
                canvas.drawLine(0, y, width, y, paint)
                y += step

    # 1b. Subtle horizontal scanlines / lined-paper texture
    if theme.scanlines.enabled and theme.scanlines.opacity > 0.0:
        sl_paint = skia.Paint(
            Color=color_str_to_skia(theme.scanlines.color, opacity=theme.scanlines.opacity),
            StrokeWidth=theme.scanlines.stroke_width,
            Style=skia.Paint.kStroke_Style,
            AntiAlias=False,
        )
        y = 0.0
        while y <= height:
            canvas.drawLine(0, y, width, y, sl_paint)
            y += theme.scanlines.spacing

    # 2. Procedural fine paper grain / subtle texture
    if theme.grain.enabled:
        intensity = (
            theme.grain.intensity
            if theme.grain.intensity is not None
            else defaults.grain_intensity
        )
        if intensity > 0.0:
            rng = np.random.default_rng(theme.grain.seed)
            # Generate grain at half-res for organic paper feel and speed, then scale up
            gw, gh = max(64, width // 2), max(64, height // 2)
            noise = rng.integers(0, 256, size=(gh, gw), dtype=np.uint8)
            alpha = int(round(255 * intensity))
            rgba = np.empty((gh, gw, 4), dtype=np.uint8)
            rgba[..., 0] = noise
            rgba[..., 1] = noise
            rgba[..., 2] = noise
            rgba[..., 3] = alpha
            grain_img = skia.Image.fromarray(rgba, colorType=skia.kRGBA_8888_ColorType)
            grain_paint = skia.Paint(AntiAlias=True)
            canvas.drawImageRect(
                grain_img,
                skia.Rect.MakeWH(width, height),
                skia.SamplingOptions(skia.FilterMode.kLinear),
                grain_paint,
            )

    # 3. Soft radial vignette
    if theme.vignette.enabled:
        strength = (
            theme.vignette.strength
            if theme.vignette.strength is not None
            else defaults.vignette_strength
        )
        if strength > 0.0:
            cx, cy = width * 0.5, height * 0.5
            radius = (width * width + height * height) ** 0.5 * 0.58
            shader = skia.GradientShader.MakeRadial(
                center=(cx, cy),
                radius=radius,
                colors=[
                    skia.ColorSetARGB(0, 0, 0, 0),
                    skia.ColorSetARGB(int(round(255 * strength * 0.25)), 0, 0, 0),
                    skia.ColorSetARGB(int(round(255 * strength)), 0, 0, 0),
                ],
                positions=[0.32, 0.72, 1.0],
            )
            vig_paint = skia.Paint(Shader=shader, AntiAlias=True)
            canvas.drawRect(skia.Rect.MakeWH(width, height), vig_paint)

    return surface.makeImageSnapshot()
