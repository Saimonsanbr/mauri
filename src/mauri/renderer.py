"""Core Skia rendering engine: camera, transitions, state interpolation, elements, and layout bounds."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import skia

from mauri.easing import (
    clamp,
    color_str_to_skia,
    eval_progress,
    lerp,
    lerp_color,
    parse_color,
    swing_damped,
    to_skia_color,
)
from mauri.fonts import make_font
from mauri.schema import (
    AnchorType,
    BadgeRowElement,
    BaseElement,
    CardElement,
    ImageElement,
    PictogramGridElement,
    RadialLayoutElement,
    RichTextElement,
    Scene,
    SceneElement,
    ShadowConfig,
    ShapeElement,
    StateChange,
    SvgElement,
    TagElement,
    TextElement,
    TransitionConfig,
)
from mauri.svg_assets import draw_svg, load_svg_bytes
from mauri.themes import bake_background


@dataclass
class BBox:
    element_id: str
    left: float
    top: float
    right: float
    bottom: float
    visible: bool = True

    @property
    def width(self) -> float:
        return max(0.0, self.right - self.left)

    @property
    def height(self) -> float:
        return max(0.0, self.bottom - self.top)


def _resolve_coord(val: float, dim: int, pixel_coords: bool) -> float:
    if pixel_coords:
        return val
    if -2.0 <= val <= 2.0:
        return val * dim
    return val


def _anchor_offset(anchor: AnchorType, w: float, h: float) -> tuple[float, float]:
    ax = 0.5
    ay = 0.5
    if "left" in anchor:
        ax = 0.0
    elif "right" in anchor:
        ax = 1.0
    if "top" in anchor:
        ay = 0.0
    elif "bottom" in anchor:
        ay = 1.0
    return (-w * ax, -h * ay)


def _apply_shadow(paint: skia.Paint, shadow: ShadowConfig | None) -> None:
    if shadow is None or not shadow.enabled:
        return
    sc = color_str_to_skia(shadow.color, shadow.opacity)
    paint.setImageFilter(skia.ImageFilters.DropShadow(shadow.dx, shadow.dy, shadow.blur, shadow.blur, sc))


def _eval_transition(
    tr: TransitionConfig | None, t: float, is_exit: bool = False
) -> dict[str, float]:
    """Compute multiplicative/additive transform deltas from an enter or exit transition."""
    out = {"opacity": 1.0, "dx": 0.0, "dy": 0.0, "scale": 1.0, "rotation": 0.0, "draw": 1.0}
    if tr is None or tr.effect == "none":
        return out

    p = eval_progress(t, tr.start, tr.duration, tr.easing)
    if is_exit:
        p = 1.0 - p

    eff = tr.effect
    if eff == "fade":
        out["opacity"] = clamp(p)
    elif eff == "fade_up":
        out["opacity"] = clamp(p)
        out["dy"] = (1.0 - p) * tr.distance
    elif eff == "fade_down":
        out["opacity"] = clamp(p)
        out["dy"] = -(1.0 - p) * tr.distance
    elif eff == "slide_left":
        out["opacity"] = clamp(p * 1.4)
        out["dx"] = (1.0 - p) * tr.distance
    elif eff == "slide_right":
        out["opacity"] = clamp(p * 1.4)
        out["dx"] = -(1.0 - p) * tr.distance
    elif eff == "pop":
        out["opacity"] = clamp(p * 2.0)
        out["scale"] = max(0.001, p)
    elif eff == "scale":
        out["opacity"] = clamp(p * 1.5)
        out["scale"] = lerp(0.85, 1.0, p)
    elif eff == "swing":
        if t < tr.start and not is_exit:
            out["opacity"] = 0.0
            out["scale"] = 0.001
        else:
            raw = clamp((t - tr.start) / max(0.001, tr.duration))
            out["opacity"] = clamp(raw * 4.0)
            out["scale"] = lerp(0.6, 1.0, clamp(raw * 3.0))
            out["rotation"] = tr.angle * swing_damped(raw)
    elif eff == "draw":
        out["draw"] = clamp(p)
        out["opacity"] = 1.0 if p > 0.0 else 0.0
    return out


def _eval_states(
    states: list[StateChange],
    t: float,
    init: dict[str, Any],
) -> dict[str, Any]:
    """Apply sequential StateChanges smoothly over time."""
    cur = dict(init)
    for st in sorted(states, key=lambda s: s.at):
        p = eval_progress(t, st.at, st.duration, st.easing)
        if p <= 0.0:
            continue
        if st.opacity is not None:
            cur["opacity"] = lerp(cur["opacity"], st.opacity, p)
        if st.scale is not None:
            cur["scale"] = lerp(cur["scale"], st.scale, p)
        if st.rotation is not None:
            cur["rotation"] = lerp(cur["rotation"], st.rotation, p)
        if st.dx is not None:
            cur["dx"] = lerp(cur.get("dx", 0.0), st.dx, p)
        if st.dy is not None:
            cur["dy"] = lerp(cur.get("dy", 0.0), st.dy, p)
        if st.color is not None and "color" in cur:
            cur["color"] = lerp_color(cur["color"], parse_color(st.color), p)
        if st.bg_color is not None and "bg_color" in cur:
            cur["bg_color"] = lerp_color(cur["bg_color"], parse_color(st.bg_color), p)
        if st.text_color is not None and "text_color" in cur:
            cur["text_color"] = lerp_color(cur["text_color"], parse_color(st.text_color), p)
        if st.strike_through is not None:
            cur["strike_progress"] = p if st.strike_through else (1.0 - p)
            if st.strike_color is not None:
                cur["strike_color"] = parse_color(st.strike_color)
    return cur


def _measure_text_with_tracking(font: skia.Font, text: str, tracking: float) -> float:
    if not text:
        return 0.0
    if abs(tracking) < 1e-4:
        return float(font.measureText(text))
    total = 0.0
    for i, ch in enumerate(text):
        total += float(font.measureText(ch))
        if i < len(text) - 1:
            total += tracking
    return total


def _draw_text_with_tracking(
    canvas: skia.Canvas,
    text: str,
    x: float,
    y: float,
    font: skia.Font,
    paint: skia.Paint,
    tracking: float = 0.0,
) -> float:
    if not text:
        return 0.0
    if abs(tracking) < 1e-4:
        canvas.drawString(text, x, y, font, paint)
        return float(font.measureText(text))
    cx = x
    for i, ch in enumerate(text):
        canvas.drawString(ch, cx, y, font, paint)
        cx += float(font.measureText(ch))
        if i < len(text) - 1:
            cx += tracking
    return cx - x


def _wrap_text(font: skia.Font, text: str, max_width: float | None, tracking: float) -> list[str]:
    if max_width is None:
        return text.split("\n")
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            if _measure_text_with_tracking(font, cand, tracking) <= max_width or not cur:
                cur = cand
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


class SceneRenderer:
    """Stateful (per-process) renderer that caches the baked background and renders any timestamp t."""

    def __init__(self, scene: Scene, base_dir: str | Path = "") -> None:
        self.scene = scene
        self.base_dir = str(base_dir)
        self.width = scene.video.width
        self.height = scene.video.height
        self._bg_image: skia.Image = bake_background(self.width, self.height, scene.theme)
        self._image_cache: dict[str, skia.Image] = {}

    def _load_raster_image(self, src: str) -> skia.Image:
        if src not in self._image_cache:
            p = Path(src)
            if not p.is_absolute() and self.base_dir:
                p = Path(self.base_dir) / p
            img = skia.Image.open(str(p))
            if img is None:
                raise FileNotFoundError(f"Could not open image: {p}")
            self._image_cache[src] = img
        return self._image_cache[src]

    def _measure_element(self, el: SceneElement) -> tuple[float, float]:
        if isinstance(el, TextElement):
            font = make_font(el.font, el.size)
            lines = _wrap_text(font, el.content, el.max_width, el.letter_spacing)
            w = max((_measure_text_with_tracking(font, ln, el.letter_spacing) for ln in lines), default=0.0)
            h = len(lines) * el.size * el.line_height
            return (w, h)
        if isinstance(el, RichTextElement):
            total_w = 0.0
            max_h = el.size
            for seg in el.segments:
                f = make_font(seg.font or el.font, seg.size or el.size)
                total_w += _measure_text_with_tracking(f, seg.text, el.letter_spacing)
                max_h = max(max_h, seg.size or el.size)
            return (total_w, max_h * 1.1)
        if isinstance(el, ShapeElement):
            return (el.width, el.height)
        if isinstance(el, SvgElement):
            if el.height is not None:
                return (el.width, el.height)
            svg_bytes = load_svg_bytes(el.src, base_dir=self.base_dir)
            dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(svg_bytes))
            c = dom.containerSize() if dom else skia.Size(100, 100)
            nat_w = c.width() if c.width() > 0 else 100.0
            nat_h = c.height() if c.height() > 0 else 100.0
            return (el.width, el.width * (nat_h / nat_w))
        if isinstance(el, CardElement):
            return (el.width, el.height)
        if isinstance(el, TagElement):
            return (el.width, el.height)
        if isinstance(el, PictogramGridElement):
            svg_bytes = load_svg_bytes(el.icon, base_dir=self.base_dir)
            dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(svg_bytes))
            c = dom.containerSize() if dom else skia.Size(60, 110)
            aspect = (c.height() / c.width()) if c.width() > 0 else 1.8
            cell_w = el.icon_size
            cell_h = el.icon_size * aspect
            total_w = el.cols * cell_w + (el.cols - 1) * el.gap[0]
            total_h = el.rows * cell_h + (el.rows - 1) * el.gap[1]
            return (total_w, total_h)
        if isinstance(el, RadialLayoutElement):
            span = (el.radius_orbit + el.card_size * 0.5) * 2.0
            return (span, span)
        if isinstance(el, BadgeRowElement):
            n = len(el.items)
            total_w = n * el.badge_width + max(0, n - 1) * el.gap
            return (total_w, el.badge_height)
        if isinstance(el, ImageElement):
            img = self._load_raster_image(el.src)
            h = el.height if el.height is not None else el.width * (img.height() / max(1, img.width()))
            return (el.width, h)
        return (100.0, 100.0)

    def _apply_camera(self, canvas: skia.Canvas, t: float) -> None:
        cam = self.scene.camera
        if cam.motion == "static":
            return
        u = clamp(t / max(0.001, self.scene.video.duration))
        cx, cy = self.width * 0.5, self.height * 0.5
        scale = 1.0
        tx, ty = 0.0, 0.0
        if cam.motion == "slow_zoom_in":
            scale = 1.0 + cam.amount * u
        elif cam.motion == "slow_zoom_out":
            scale = (1.0 + cam.amount) - cam.amount * u
        elif cam.motion == "pan":
            scale = 1.0 + max(0.04, cam.amount)
            tx = cam.pan_x * u
            ty = cam.pan_y * u
        canvas.translate(cx + tx, cy + ty)
        canvas.scale(scale, scale)
        canvas.translate(-cx, -cy)

    def render_frame(
        self,
        t: float,
        debug_boxes: bool = False,
        collect_bboxes: bool = False,
    ) -> tuple[skia.Surface, list[BBox]]:
        surface = skia.Surface(self.width, self.height)
        canvas = surface.getCanvas()
        canvas.clear(skia.Color4f(0, 0, 0, 0))

        bboxes: list[BBox] = []

        canvas.save()
        self._apply_camera(canvas, t)

        # Draw baked background
        canvas.drawImage(self._bg_image, 0, 0)

        for el in self.scene.elements:
            bbox = self._draw_element(canvas, el, t)
            if bbox is not None:
                bboxes.append(bbox)

        canvas.restore()

        if debug_boxes:
            self._draw_debug_overlay(canvas, bboxes, t)

        return surface, bboxes

    def _draw_debug_overlay(self, canvas: skia.Canvas, bboxes: list[BBox], t: float) -> None:
        # Safe area (5% margin)
        mx, my = self.width * 0.05, self.height * 0.05
        safe_paint = skia.Paint(
            Color=skia.ColorSetARGB(140, 0, 150, 255),
            Style=skia.Paint.kStroke_Style,
            StrokeWidth=2.0,
            PathEffect=skia.DashPathEffect.Make([10, 6], 0),
        )
        canvas.drawRect(skia.Rect.MakeLTRB(mx, my, self.width - mx, self.height - my), safe_paint)

        box_paint = skia.Paint(
            Color=skia.ColorSetARGB(200, 255, 60, 0),
            Style=skia.Paint.kStroke_Style,
            StrokeWidth=2.0,
        )
        label_font = make_font("Montserrat-Bold", 18)
        label_bg = skia.Paint(Color=skia.ColorSetARGB(200, 255, 60, 0))
        label_fg = skia.Paint(Color=skia.ColorWHITE, AntiAlias=True)
        for b in bboxes:
            if not b.visible:
                continue
            canvas.drawRect(skia.Rect.MakeLTRB(b.left, b.top, b.right, b.bottom), box_paint)
            tw = float(label_font.measureText(b.element_id))
            canvas.drawRect(skia.Rect.MakeXYWH(b.left, max(0, b.top - 24), tw + 12, 24), label_bg)
            canvas.drawString(b.element_id, b.left + 6, max(18, b.top - 6), label_font, label_fg)

    def _draw_element(self, canvas: skia.Canvas, el: SceneElement, t: float) -> BBox | None:
        w, h = self._measure_element(el)
        px = _resolve_coord(el.x, self.width, el.pixel_coords)
        py = _resolve_coord(el.y, self.height, el.pixel_coords)
        ox, oy = _anchor_offset(el.anchor, w, h)

        if isinstance(el, (RadialLayoutElement, BadgeRowElement)):
            enter_d = {"opacity": 1.0, "dx": 0.0, "dy": 0.0, "scale": 1.0, "rotation": 0.0, "draw": 1.0}
        else:
            enter_d = _eval_transition(el.enter, t, is_exit=False)
        exit_d = _eval_transition(el.exit, t, is_exit=True)

        init_state: dict[str, Any] = {
            "opacity": el.opacity,
            "scale": el.scale,
            "rotation": el.rotation,
            "dx": 0.0,
            "dy": 0.0,
        }
        if isinstance(el, TextElement):
            init_state["color"] = parse_color(el.color)
        elif isinstance(el, ShapeElement):
            init_state["color"] = parse_color(el.fill or el.stroke or "#1A1A1A")
        elif isinstance(el, CardElement):
            init_state["bg_color"] = parse_color(el.bg_color)
        elif isinstance(el, TagElement):
            init_state["bg_color"] = parse_color(el.bg_color)

        st = _eval_states(el.states, t, init_state)

        opacity = clamp(st["opacity"] * enter_d["opacity"] * exit_d["opacity"])
        scale = st["scale"] * enter_d["scale"] * exit_d["scale"]
        rotation = st["rotation"] + enter_d["rotation"] + exit_d["rotation"]
        dx = st["dx"] + enter_d["dx"] + exit_d["dx"]
        dy = st["dy"] + enter_d["dy"] + exit_d["dy"]
        draw_frac = min(enter_d["draw"], exit_d["draw"])

        left = px + ox + dx
        top = py + oy + dy
        bbox = BBox(el.id, left, top, left + w, top + h, visible=opacity > 0.01)

        if opacity <= 0.005:
            return bbox

        # Pivot point for scale/rotation
        piv_x, piv_y = el.pivot if el.pivot is not None else (0.5, 0.5)
        cx_local = w * piv_x
        cy_local = h * piv_y

        canvas.save()
        canvas.translate(left + cx_local, top + cy_local)
        if abs(rotation) > 1e-4:
            canvas.rotate(rotation)
        if abs(scale - 1.0) > 1e-4:
            canvas.scale(scale, scale)
        canvas.translate(-cx_local, -cy_local)

        shadow = el.resolved_shadow()

        if isinstance(el, TextElement):
            self._render_text(canvas, el, w, h, st["color"], opacity, shadow)
        elif isinstance(el, RichTextElement):
            self._render_rich_text(canvas, el, opacity, shadow)
        elif isinstance(el, ShapeElement):
            self._render_shape(canvas, el, st["color"], opacity, draw_frac, shadow)
        elif isinstance(el, SvgElement):
            self._render_svg_el(canvas, el, w, h, opacity, shadow)
        elif isinstance(el, CardElement):
            self._render_card(canvas, el, st["bg_color"], opacity, shadow)
        elif isinstance(el, TagElement):
            self._render_tag(canvas, el, st["bg_color"], opacity, shadow)
        elif isinstance(el, PictogramGridElement):
            self._render_pictogram_grid(canvas, el, t, opacity, shadow)
        elif isinstance(el, RadialLayoutElement):
            self._render_radial_layout(canvas, el, w, h, t, opacity, shadow)
        elif isinstance(el, BadgeRowElement):
            self._render_badge_row(canvas, el, t, opacity, shadow)
        elif isinstance(el, ImageElement):
            self._render_image(canvas, el, w, h, opacity, shadow)

        canvas.restore()
        return bbox

    def _render_text(
        self,
        canvas: skia.Canvas,
        el: TextElement,
        w: float,
        h: float,
        color_rgba: tuple[int, int, int, int],
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        font = make_font(el.font, el.size)
        paint = skia.Paint(Color=to_skia_color(color_rgba, opacity), AntiAlias=True)
        _apply_shadow(paint, shadow)
        lines = _wrap_text(font, el.content, el.max_width, el.letter_spacing)
        metrics = font.getMetrics()
        ascent = -metrics.fAscent
        line_step = el.size * el.line_height
        for i, line in enumerate(lines):
            lw = _measure_text_with_tracking(font, line, el.letter_spacing)
            lx = 0.0
            if el.align == "center":
                lx = (w - lw) * 0.5
            elif el.align == "right":
                lx = w - lw
            _draw_text_with_tracking(canvas, line, lx, ascent + i * line_step, font, paint, el.letter_spacing)

    def _render_rich_text(
        self,
        canvas: skia.Canvas,
        el: RichTextElement,
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        base_font = make_font(el.font, el.size)
        ascent = -base_font.getMetrics().fAscent
        cx = 0.0
        for seg in el.segments:
            font = make_font(seg.font or el.font, seg.size or el.size)
            paint = skia.Paint(Color=color_str_to_skia(seg.color, opacity), AntiAlias=True)
            _apply_shadow(paint, shadow)
            cx += _draw_text_with_tracking(canvas, seg.text, cx, ascent, font, paint, el.letter_spacing)

    def _render_shape(
        self,
        canvas: skia.Canvas,
        el: ShapeElement,
        color_rgba: tuple[int, int, int, int],
        opacity: float,
        draw_frac: float,
        shadow: ShadowConfig | None,
    ) -> None:
        if el.shape == "rect":
            rrect = skia.RRect.MakeRectXY(skia.Rect.MakeWH(el.width, el.height), el.radius, el.radius)
            if el.fill:
                p = skia.Paint(Color=to_skia_color(color_rgba, opacity), AntiAlias=True)
                _apply_shadow(p, shadow)
                canvas.drawRRect(rrect, p)
            if el.stroke:
                sp = skia.Paint(
                    Color=color_str_to_skia(el.stroke, opacity),
                    Style=skia.Paint.kStroke_Style,
                    StrokeWidth=el.stroke_width,
                    AntiAlias=True,
                )
                canvas.drawRRect(rrect, sp)
        elif el.shape == "circle":
            r = min(el.width, el.height) * 0.5
            if el.fill:
                p = skia.Paint(Color=to_skia_color(color_rgba, opacity), AntiAlias=True)
                _apply_shadow(p, shadow)
                canvas.drawCircle(el.width * 0.5, el.height * 0.5, r, p)
            if el.stroke:
                sp = skia.Paint(
                    Color=color_str_to_skia(el.stroke, opacity),
                    Style=skia.Paint.kStroke_Style,
                    StrokeWidth=el.stroke_width,
                    AntiAlias=True,
                )
                canvas.drawCircle(el.width * 0.5, el.height * 0.5, r, sp)
        elif el.shape in ("line", "arrow"):
            x2 = el.width * clamp(draw_frac)
            y2 = el.height * clamp(draw_frac)
            stroke_c = color_str_to_skia(el.stroke or el.fill or "#1A1A1A", opacity)
            sp = skia.Paint(
                Color=stroke_c,
                Style=skia.Paint.kStroke_Style,
                StrokeWidth=el.stroke_width,
                StrokeCap=skia.Paint.kRound_Cap,
                AntiAlias=True,
            )
            _apply_shadow(sp, shadow)
            canvas.drawLine(0, 0, x2, y2, sp)
            if el.shape == "arrow" and draw_frac > 0.15:
                ang = math.atan2(el.height, el.width)
                head = max(14.0, el.stroke_width * 4.0)
                for side in (-1, 1):
                    a = ang + math.pi - side * 0.45
                    canvas.drawLine(x2, y2, x2 + math.cos(a) * head, y2 + math.sin(a) * head, sp)

    def _render_svg_el(
        self,
        canvas: skia.Canvas,
        el: SvgElement,
        w: float,
        h: float,
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        if shadow is not None:
            layer_p = skia.Paint(AntiAlias=True)
            _apply_shadow(layer_p, shadow)
            pad = shadow.blur * 3 + max(abs(shadow.dx), abs(shadow.dy))
            canvas.saveLayer(skia.Rect.MakeLTRB(-pad, -pad, w + pad, h + pad), layer_p)
            draw_svg(canvas, el.src, w, h, tint=el.tint, opacity=opacity, base_dir=self.base_dir)
            canvas.restore()
        else:
            draw_svg(canvas, el.src, w, h, tint=el.tint, opacity=opacity, base_dir=self.base_dir)

    def _render_card(
        self,
        canvas: skia.Canvas,
        el: CardElement,
        bg_rgba: tuple[int, int, int, int],
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        rrect = skia.RRect.MakeRectXY(skia.Rect.MakeWH(el.width, el.height), el.radius, el.radius)
        p = skia.Paint(Color=to_skia_color(bg_rgba, opacity), AntiAlias=True)
        _apply_shadow(p, shadow)
        canvas.drawRRect(rrect, p)

        if el.border_color and el.border_width > 0:
            bp = skia.Paint(
                Color=color_str_to_skia(el.border_color, opacity),
                Style=skia.Paint.kStroke_Style,
                StrokeWidth=el.border_width,
                AntiAlias=True,
            )
            canvas.drawRRect(rrect, bp)

        if el.icon:
            svg_bytes = load_svg_bytes(el.icon, base_dir=self.base_dir)
            dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(svg_bytes))
            c = dom.containerSize() if dom else skia.Size(100, 100)
            nat_w = c.width() if c.width() > 0 else 100.0
            nat_h = c.height() if c.height() > 0 else 100.0
            if nat_w >= nat_h:
                iw = el.icon_size
                ih = el.icon_size * (nat_h / nat_w)
            else:
                ih = el.icon_size
                iw = el.icon_size * (nat_w / nat_h)
            canvas.save()
            canvas.translate((el.width - iw) * 0.5, (el.height - ih) * 0.5 - (14 if el.label else 0))
            draw_svg(canvas, el.icon, iw, ih, tint=el.icon_tint, opacity=opacity, base_dir=self.base_dir)
            canvas.restore()

        if el.label:
            font = make_font(el.label_font, el.label_size)
            tw = float(font.measureText(el.label))
            tp = skia.Paint(Color=color_str_to_skia(el.label_color, opacity), AntiAlias=True)
            ly = el.height - 20 if el.icon else (el.height + el.label_size * 0.35) * 0.5
            canvas.drawString(el.label, (el.width - tw) * 0.5, ly, font, tp)

    def _render_tag(
        self,
        canvas: skia.Canvas,
        el: TagElement,
        bg_rgba: tuple[int, int, int, int],
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        rrect = skia.RRect.MakeRectXY(skia.Rect.MakeWH(el.width, el.height), el.radius, el.radius)
        p = skia.Paint(Color=to_skia_color(bg_rgba, opacity), AntiAlias=True)
        _apply_shadow(p, shadow)
        canvas.drawRRect(rrect, p)

        # Punch hole
        hx = 20.0 if el.hole_side == "left" else el.width - 20.0
        hy = el.height * 0.5
        hp = skia.Paint(Color=color_str_to_skia(el.hole_color, opacity), AntiAlias=True)
        canvas.drawCircle(hx, hy, 6.5, hp)

        # Lines of text centered inside the non-hole area
        text_left = 34.0 if el.hole_side == "left" else 12.0
        text_w = el.width - 46.0
        line_h = el.font_size * el.line_height
        total_h = len(el.lines) * line_h
        start_y = (el.height - total_h) * 0.5

        for i, seg in enumerate(el.lines):
            font = make_font(seg.font or el.font, seg.size or el.font_size)
            tp = skia.Paint(Color=color_str_to_skia(seg.color, opacity), AntiAlias=True)
            tw = float(font.measureText(seg.text))
            ascent = -font.getMetrics().fAscent
            tx = text_left + (text_w - tw) * 0.5
            ty = start_y + i * line_h + ascent * 0.85
            canvas.drawString(seg.text, tx, ty, font, tp)

    def _render_pictogram_grid(
        self,
        canvas: skia.Canvas,
        el: PictogramGridElement,
        t: float,
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        svg_bytes = load_svg_bytes(el.icon, base_dir=self.base_dir)
        dom = skia.SVGDOM.MakeFromStream(skia.MemoryStream(svg_bytes))
        c = dom.containerSize() if dom else skia.Size(60, 110)
        aspect = (c.height() / c.width()) if c.width() > 0 else 1.8
        cell_w = el.icon_size
        cell_h = el.icon_size * aspect

        base_rgba = parse_color(el.color)
        hl = el.highlight
        hl_map: dict[int, int] = {}
        hl_rgba = base_rgba
        if hl is not None:
            hl_rgba = parse_color(hl.color)
            for order, idx in enumerate(hl.indices):
                hl_map[idx] = order

        idx = 0
        for r in range(el.rows):
            for col in range(el.cols):
                x = col * (cell_w + el.gap[0])
                y = r * (cell_h + el.gap[1])
                cur_rgba = base_rgba
                item_scale = 1.0
                if hl is not None and idx in hl_map:
                    order = hl_map[idx]
                    item_start = hl.start + order * hl.stagger
                    p = eval_progress(t, item_start, hl.duration, hl.easing)
                    if p > 0.0:
                        cur_rgba = lerp_color(base_rgba, hl_rgba, p)
                        # subtle pop pulse that settles back to 1.0
                        pulse = math.sin(clamp(p) * math.pi)
                        item_scale = 1.0 + (hl.pop_scale - 1.0) * pulse

                hex_c = f"#{cur_rgba[0]:02x}{cur_rgba[1]:02x}{cur_rgba[2]:02x}"
                canvas.save()
                canvas.translate(x + cell_w * 0.5, y + cell_h * 0.5)
                if abs(item_scale - 1.0) > 1e-4:
                    canvas.scale(item_scale, item_scale)
                canvas.translate(-cell_w * 0.5, -cell_h * 0.5)
                if shadow is not None:
                    lp = skia.Paint(AntiAlias=True)
                    _apply_shadow(lp, shadow)
                    pad = shadow.blur * 2 + 12
                    canvas.saveLayer(skia.Rect.MakeLTRB(-pad, -pad, cell_w + pad, cell_h + pad), lp)
                    draw_svg(canvas, el.icon, cell_w, cell_h, tint=hex_c, opacity=opacity, base_dir=self.base_dir)
                    canvas.restore()
                else:
                    draw_svg(canvas, el.icon, cell_w, cell_h, tint=hex_c, opacity=opacity, base_dir=self.base_dir)
                canvas.restore()
                idx += 1

    def _render_radial_layout(
        self,
        canvas: skia.Canvas,
        el: RadialLayoutElement,
        w: float,
        h: float,
        t: float,
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        cx, cy = w * 0.5, h * 0.5
        n = len(el.items)
        base_start = el.enter.start if el.enter else 0.0

        for i, item in enumerate(el.items):
            item_start = base_start + i * el.stagger
            p = eval_progress(t, item_start, el.item_duration, el.item_easing)
            if p <= 0.005:
                continue
            item_op = clamp(p * 1.8) * item.opacity * opacity
            item_scale = max(0.001, p)

            angle_deg = el.start_angle + (360.0 / max(1, n)) * i
            ang = math.radians(angle_deg)
            ix = cx + math.cos(ang) * el.radius_orbit
            iy = cy + math.sin(ang) * el.radius_orbit

            card = CardElement(
                id=f"{el.id}_item_{i}",
                width=el.card_size,
                height=el.card_size,
                radius=el.card_radius,
                bg_color=item.bg_color,
                icon=item.icon,
                icon_size=item.icon_size,
                icon_tint=item.icon_tint,
                label=item.label,
                label_color=item.label_color,
            )
            canvas.save()
            canvas.translate(ix, iy)
            canvas.scale(item_scale, item_scale)
            canvas.translate(-el.card_size * 0.5, -el.card_size * 0.5)
            self._render_card(canvas, card, parse_color(item.bg_color), item_op, shadow)
            canvas.restore()

        if el.center_item is not None:
            c_start = el.center_start if el.center_start is not None else (base_start + n * el.stagger)
            cp = eval_progress(t, c_start, el.item_duration, el.item_easing)
            if cp > 0.005:
                ci = el.center_item
                c_op = clamp(cp * 1.8) * ci.opacity * opacity
                c_scale = max(0.001, cp)
                card = CardElement(
                    id=f"{el.id}_center",
                    width=el.card_size,
                    height=el.card_size,
                    radius=el.card_radius,
                    bg_color=ci.bg_color,
                    icon=ci.icon,
                    icon_size=ci.icon_size,
                    icon_tint=ci.icon_tint,
                    label=ci.label,
                    label_color=ci.label_color,
                )
                canvas.save()
                canvas.translate(cx, cy)
                canvas.scale(c_scale, c_scale)
                canvas.translate(-el.card_size * 0.5, -el.card_size * 0.5)
                self._render_card(canvas, card, parse_color(ci.bg_color), c_op, shadow)
                canvas.restore()

    def _render_badge_row(
        self,
        canvas: skia.Canvas,
        el: BadgeRowElement,
        t: float,
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        base_start = el.enter.start if el.enter else 0.0
        font = make_font(el.font, el.font_size)
        metrics = font.getMetrics()
        baseline_off = -(metrics.fAscent + metrics.fDescent) * 0.5

        for i, item in enumerate(el.items):
            item_start = base_start + i * el.stagger
            p = eval_progress(t, item_start, el.item_duration, el.item_easing)
            if p <= 0.005:
                continue

            st = _eval_states(
                item.states,
                t,
                {
                    "opacity": 1.0,
                    "scale": 1.0,
                    "rotation": 0.0,
                    "dx": 0.0,
                    "dy": 0.0,
                    "bg_color": parse_color(el.bg_color),
                    "text_color": parse_color(el.text_color),
                    "strike_progress": 0.0,
                    "strike_color": parse_color("#9A9890"),
                },
            )

            item_op = clamp(p * 1.8) * st["opacity"] * opacity
            item_scale = max(0.001, p) * st["scale"]
            x = i * (el.badge_width + el.gap) + st["dx"]
            y = st["dy"]

            canvas.save()
            canvas.translate(x + el.badge_width * 0.5, y + el.badge_height * 0.5)
            canvas.scale(item_scale, item_scale)
            canvas.translate(-el.badge_width * 0.5, -el.badge_height * 0.5)

            rrect = skia.RRect.MakeRectXY(
                skia.Rect.MakeWH(el.badge_width, el.badge_height), el.radius, el.radius
            )
            bg_p = skia.Paint(Color=to_skia_color(st["bg_color"], item_op), AntiAlias=True)
            _apply_shadow(bg_p, shadow)
            canvas.drawRRect(rrect, bg_p)

            if el.border_color and el.border_width > 0:
                bp = skia.Paint(
                    Color=color_str_to_skia(el.border_color, item_op),
                    Style=skia.Paint.kStroke_Style,
                    StrokeWidth=el.border_width,
                    AntiAlias=True,
                )
                canvas.drawRRect(rrect, bp)

            tw = float(font.measureText(item.label))
            tp = skia.Paint(Color=to_skia_color(st["text_color"], item_op), AntiAlias=True)
            canvas.drawString(
                item.label,
                (el.badge_width - tw) * 0.5,
                el.badge_height * 0.5 + baseline_off,
                font,
                tp,
            )

            # Animated diagonal strike-through line
            sp_frac = st.get("strike_progress", 0.0)
            if sp_frac > 0.01:
                pad = 10.0
                x1, y1 = pad, el.badge_height - pad
                x2 = lerp(x1, el.badge_width - pad, clamp(sp_frac))
                y2 = lerp(y1, pad, clamp(sp_frac))
                strike_p = skia.Paint(
                    Color=to_skia_color(st["strike_color"], min(1.0, item_op * 1.4)),
                    Style=skia.Paint.kStroke_Style,
                    StrokeWidth=3.5,
                    StrokeCap=skia.Paint.kRound_Cap,
                    AntiAlias=True,
                )
                canvas.drawLine(x1, y1, x2, y2, strike_p)

            canvas.restore()

    def _render_image(
        self,
        canvas: skia.Canvas,
        el: ImageElement,
        w: float,
        h: float,
        opacity: float,
        shadow: ShadowConfig | None,
    ) -> None:
        img = self._load_raster_image(el.src)
        rect = skia.Rect.MakeWH(w, h)
        paint = skia.Paint(AntiAlias=True)
        paint.setAlphaf(clamp(opacity))
        _apply_shadow(paint, shadow)
        if el.radius > 0:
            canvas.save()
            canvas.clipRRect(skia.RRect.MakeRectXY(rect, el.radius, el.radius), doAntiAlias=True)
            canvas.drawImageRect(img, rect, skia.SamplingOptions(skia.FilterMode.kLinear), paint)
            canvas.restore()
        else:
            canvas.drawImageRect(img, rect, skia.SamplingOptions(skia.FilterMode.kLinear), paint)
