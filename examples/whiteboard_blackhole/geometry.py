"""Gerador procedural determinístico dos traços do Buraco Negro.

Porte fiel da geometria SVG original (viewBox 800x550) para estruturas puras
de Python convertíveis diretamente em `skia.Path`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Literal

VIEWBOX_WIDTH = 800.0
VIEWBOX_HEIGHT = 550.0
CX = 395.0
CY = 278.0

StrokeStyle = Literal["thin", "medium", "scribble"]
# Comandos suportados: ("M", x, y), ("L", x, y), ("Q", cx, cy, x, y), ("A_DOT", cx, cy, r)
PathCmd = tuple


@dataclass(frozen=True, slots=True)
class StrokeSpec:
    layer: str
    commands: tuple[PathCmd, ...]
    style: StrokeStyle = "medium"
    speed_factor: float = 1.0


def create_seeded_random(seed: int) -> Callable[[], float]:
    """PRNG Lehmer idêntico ao original em JS para manter o mesmo esboço orgânico."""
    s = seed % 2147483647
    if s <= 0:
        s += 2147483646

    def rand() -> float:
        nonlocal s
        s = (s * 16807) % 2147483647
        return (s - 1) / 2147483646.0

    return rand


def _build_event_horizon(strokes: list[StrokeSpec]) -> None:
    rand = create_seeded_random(101)
    radius = 33.0
    center_y = CY - 8.0

    # 1. Contorno externo em dupla passada
    for p in range(2):
        cmds: list[PathCmd] = []
        steps = 36
        for i in range(steps + 1):
            angle = (i / steps) * math.tau + p * 0.4
            jitter = (rand() - 0.5) * 2.2
            r = radius + jitter
            x = CX + math.cos(angle) * r
            y = center_y + math.sin(angle) * (r * 0.96)
            cmds.append(("M" if i == 0 else "L", round(x, 1), round(y, 1)))
        strokes.append(StrokeSpec("core", tuple(cmds), "medium", 1.2))

    # 2. Preenchimento rabiscado em hachuras cruzadas
    hatch_angles = (-0.65, 0.55, -0.15)
    for idx, theta in enumerate(hatch_angles):
        cos_a = math.cos(theta)
        sin_a = math.sin(theta)
        step_size = 4.8 if idx == 2 else 3.6
        max_r = radius - 2.2
        cmds = []
        direction = 1.0

        offset = -max_r + 2.0
        while offset <= max_r - 2.0 + 1e-6:
            chord_half = math.sqrt(max(0.0, max_r * max_r - offset * offset))
            if chord_half >= 3.0:
                p1_lx = -chord_half * direction + (rand() - 0.5) * 2.0
                p2_lx = chord_half * direction + (rand() - 0.5) * 2.0
                ly = offset + (rand() - 0.5) * 1.2

                x1 = CX + p1_lx * cos_a - ly * sin_a
                y1 = center_y + p1_lx * sin_a + ly * cos_a
                x2 = CX + p2_lx * cos_a - ly * sin_a
                y2 = center_y + p2_lx * sin_a + ly * cos_a

                cmds.append(("M" if not cmds else "L", round(x1, 1), round(y1, 1)))
                cmds.append(("L", round(x2, 1), round(y2, 1)))
                direction *= -1.0
            offset += step_size

        if cmds:
            strokes.append(StrokeSpec("core", tuple(cmds), "scribble", 2.6))


def _build_accretion_disk(strokes: list[StrokeSpec]) -> None:
    rand = create_seeded_random(202)
    tilt_angle = math.radians(-11.0)
    cos_t = math.cos(tilt_angle)
    sin_t = math.sin(tilt_angle)

    bh_center_y = CY - 8.0
    bh_radius = 32.5
    ring_radii = (68.0, 86.0, 108.0, 134.0, 162.0, 192.0, 224.0, 252.0)

    for index, rx in enumerate(ring_radii):
        ry = rx * 0.27
        is_major = (index % 2 == 1) or (index == len(ring_radii) - 1)
        style: StrokeStyle = "medium" if is_major else "thin"
        total_turns = 1.18 if is_major else 0.92
        start_angle = rand() * math.tau
        segments = 90

        current_seg: list[PathCmd] = []
        for i in range(segments + 1):
            t = i / segments
            angle = start_angle + t * math.tau * total_turns
            wobble = math.sin(angle * 3.0 + index) * 1.4 + (rand() - 0.5) * 1.1
            lx = (rx + wobble) * math.cos(angle)
            ly = (ry + wobble * 0.35) * math.sin(angle)

            wx = CX + lx * cos_t - ly * sin_t
            wy = CY + 4.0 + lx * sin_t + ly * cos_t

            dist_to_bh = math.hypot(wx - CX, wy - bh_center_y)
            occluded = (ly < -2.0) and (dist_to_bh < bh_radius)

            if occluded:
                if len(current_seg) > 1:
                    strokes.append(StrokeSpec("disk", tuple(current_seg), style, 1.8))
                current_seg = []
            else:
                current_seg.append(("M" if not current_seg else "L", round(wx, 1), round(wy, 1)))

        if len(current_seg) > 1:
            strokes.append(StrokeSpec("disk", tuple(current_seg), style, 1.8))

    arc_configs = (
        (120.0, 0.15, 0.75),
        (178.0, 2.6, 3.35),
        (208.0, 0.4, 1.05),
        (148.0, 3.5, 4.1),
    )
    for rx, start, end in arc_configs:
        ry = rx * 0.27
        cmds: list[PathCmd] = []
        steps = 28
        for i in range(steps + 1):
            a = start + (i / steps) * (end - start)
            lx = rx * math.cos(a)
            ly = ry * math.sin(a)
            wx = CX + lx * cos_t - ly * sin_t
            wy = CY + 4.0 + lx * sin_t + ly * cos_t
            cmds.append(("M" if i == 0 else "L", round(wx, 1), round(wy, 1)))
        strokes.append(StrokeSpec("disk", tuple(cmds), "thin", 1.6))


def _build_spacetime_funnels(strokes: list[StrokeSpec]) -> None:
    rand = create_seeded_random(303)
    axis_tilt = math.radians(-11.0)
    cos_a = math.cos(axis_tilt)
    sin_a = math.sin(axis_tilt)

    def to_world(lx: float, ly: float) -> tuple[float, float]:
        rx = lx * cos_a - ly * sin_a
        ry = lx * sin_a + ly * cos_a
        return CX + rx, (CY - 6.0) + ry

    funnels = (
        (-1.0, 30.0, 178.0, 32.0, 148.0, 6, 9),
        (1.0, 36.0, 158.0, 32.0, 122.0, 5, 9),
    )

    for direction, y_start, y_end, r_base, r_top, rings, meridians in funnels:
        for m in range(meridians):
            u = -1.0 + (2.0 * m) / (meridians - 1)
            is_edge = (m == 0) or (m == meridians - 1)
            steps = 24
            cmds: list[PathCmd] = []
            for s in range(steps + 1):
                t = s / steps
                radius_t = r_base + (r_top - r_base) * (t**1.55)
                lx = u * radius_t + (rand() - 0.5) * 0.9
                arch_offset = math.sqrt(max(0.0, 1.0 - u * u)) * (6.0 + t * 14.0)
                ly = direction * (y_start + t * (y_end - y_start) - arch_offset * 0.35)
                wx, wy = to_world(lx, ly)
                cmds.append(("M" if s == 0 else "L", round(wx, 1), round(wy, 1)))
            strokes.append(
                StrokeSpec("funnels", tuple(cmds), "medium" if is_edge else "thin", 1.5)
            )

        for r in range(1, rings + 1):
            t = r / rings
            is_rim = r == rings
            radius_t = r_base + (r_top - r_base) * (t**1.55)
            steps = 32
            cmds = []
            for s in range(steps + 1):
                u = -1.0 + (2.0 * s) / steps
                lx = u * radius_t
                arch_height = (6.0 + t * 15.0) * math.sqrt(max(0.0, 1.0 - u * u))
                ly = direction * (y_start + t * (y_end - y_start) + arch_height * 0.45) + (
                    rand() - 0.5
                ) * 0.7
                wx, wy = to_world(lx, ly)
                cmds.append(("M" if s == 0 else "L", round(wx, 1), round(wy, 1)))
            strokes.append(
                StrokeSpec("funnels", tuple(cmds), "medium" if is_rim else "thin", 1.5)
            )


def _build_corner_planet(strokes: list[StrokeSpec]) -> None:
    rand = create_seeded_random(404)
    px = 648.0
    py = 112.0
    pr = 26.0

    for p in range(2):
        cmds: list[PathCmd] = []
        steps = 36
        for i in range(steps + 1):
            a = (i / steps) * math.tau + p * 0.7
            r = pr + (rand() - 0.5) * 1.4
            x = px + math.cos(a) * r
            y = py + math.sin(a) * r
            cmds.append(("M" if i == 0 else "L", round(x, 1), round(y, 1)))
        strokes.append(StrokeSpec("planet", tuple(cmds), "medium", 1.1))

    for by in (-13.0, -5.0, 4.0, 12.0):
        half_w = math.sqrt(max(0.0, (pr - 2.0) ** 2 - by * by))
        if half_w < 4.0:
            continue
        x_start = px - half_w * 0.65
        x_end = px + half_w * 0.92
        curve_y = py + by + 2.5
        cmds = [
            ("M", round(x_start, 1), round(py + by, 1)),
            ("Q", round(px, 1), round(curve_y, 1), round(x_end, 1), round(py + by - 1.0, 1)),
        ]
        strokes.append(StrokeSpec("planet", tuple(cmds), "thin", 1.2))

    a = -0.35
    while a <= 1.45 + 1e-6:
        x_outer = px + math.cos(a) * (pr - 1.5)
        y_outer = py + math.sin(a) * (pr - 1.5)
        length = 7.0 + math.sin(a + 0.4) * 5.0
        x_inner = x_outer - length * 0.85
        y_inner = y_outer - length * 0.45
        cmds = [
            ("M", round(x_outer, 1), round(y_outer, 1)),
            ("L", round(x_inner, 1), round(y_inner, 1)),
        ]
        strokes.append(StrokeSpec("planet", tuple(cmds), "thin", 1.3))
        a += 0.16


def _build_stars(strokes: list[StrokeSpec]) -> None:
    rand = create_seeded_random(505)

    four_point_stars = (
        (145.0, 175.0, 17.0),
        (172.0, 120.0, 11.0),
        (138.0, 398.0, 16.0),
        (618.0, 365.0, 14.0),
        (668.0, 405.0, 19.0),
        (565.0, 168.0, 10.0),
        (245.0, 432.0, 9.0),
    )

    def j() -> float:
        return (rand() - 0.5) * 1.1

    for sx, sy, s in four_point_stars:
        inner = s * 0.22
        cmds: list[PathCmd] = [
            ("M", round(sx + j(), 1), round(sy - s + j(), 1)),
            ("Q", round(sx + inner, 1), round(sy - inner, 1), round(sx + s + j(), 1), round(sy + j(), 1)),
            ("Q", round(sx + inner, 1), round(sy + inner, 1), round(sx + j(), 1), round(sy + s + j(), 1)),
            ("Q", round(sx - inner, 1), round(sy + inner, 1), round(sx - s + j(), 1), round(sy + j(), 1)),
            ("Q", round(sx - inner, 1), round(sy - inner, 1), round(sx + j(), 1), round(sy - s + j(), 1)),
        ]
        strokes.append(StrokeSpec("stars", tuple(cmds), "medium", 1.1))

    tiny_dots = (
        (235.0, 162.0), (215.0, 218.0), (118.0, 280.0),
        (185.0, 360.0), (315.0, 445.0), (495.0, 438.0),
        (575.0, 418.0), (675.0, 295.0), (682.0, 210.0),
        (542.0, 105.0), (285.0, 112.0),
    )
    for dx, dy in tiny_dots:
        strokes.append(StrokeSpec("stars", (("A_DOT", dx, dy, 1.6),), "medium", 0.9))


def build_all_strokes() -> list[StrokeSpec]:
    """Retorna todos os traços na ordem exata em que o artista desenha a cena."""
    strokes: list[StrokeSpec] = []
    _build_event_horizon(strokes)
    _build_accretion_disk(strokes)
    _build_spacetime_funnels(strokes)
    _build_corner_planet(strokes)
    _build_stars(strokes)
    return strokes
