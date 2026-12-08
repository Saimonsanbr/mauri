"""Simulação determinística da timeline dos traços e cinemática fluida da mão.

Pré-assa a textura orgânica diretamente nos Paths do Skia (zero flicker durante
o crescimento do traço) e aplica inércia suave na mão para eliminar tremores em
rabiscos e hachuras curtas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import skia

from .geometry import StrokeSpec, create_seeded_random


@dataclass(frozen=True, slots=True)
class FrameState:
    frame_idx: int
    time_sec: float
    completed_count: int
    active_idx: int          # -1 se nenhum traço está sendo desenhado neste frame
    active_progress: float   # comprimento já revelado no traço ativo
    hand_x: float
    hand_y: float
    hand_rotation: float
    hand_lift: float         # 0 = ponta no papel, 1 = levantada
    hand_opacity: float
    float_offset_y: float    # leve flutuação após concluir o desenho


def ease_in_out_cubic(t: float) -> float:
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def build_skia_path(spec: StrokeSpec, seed_offset: int = 0) -> skia.Path:
    """Constrói o `skia.Path` já com a micro-irregularidade orgânica pré-assada.

    Como a perturbação é aplicada uma única vez na geometria (e não via
    `DiscretePathEffect` a cada frame), o traço nunca vibra/flica ao crescer.
    """
    raw = skia.Path()
    is_dot = False
    for cmd in spec.commands:
        op = cmd[0]
        if op == "M":
            raw.moveTo(cmd[1], cmd[2])
        elif op == "L":
            raw.lineTo(cmd[1], cmd[2])
        elif op == "Q":
            raw.quadTo(cmd[1], cmd[2], cmd[3], cmd[4])
        elif op == "A_DOT":
            cx, cy, r = cmd[1], cmd[2], cmd[3]
            raw.addCircle(cx, cy, r)
            is_dot = True

    if is_dot:
        return raw

    measure = skia.PathMeasure(raw, False)
    total_len = float(measure.getLength())
    if total_len < 6.0:
        return raw

    # Reamostra a cada ~5.5px com leve deslocamento perpendicular fixo (textura de papel/grafite)
    rand = create_seeded_random(1009 + seed_offset * 37)
    step = 5.5
    n_steps = max(2, int(math.ceil(total_len / step)))
    baked = skia.Path()

    prev_jitter = 0.0
    for i in range(n_steps + 1):
        d = min(total_len, (i / n_steps) * total_len)
        res = measure.getPosTan(d)
        if not res:
            continue
        pos, tan = res
        # Normal perpendicular à tangente
        nx = -float(tan.fY)
        ny = float(tan.fX)
        # Suaviza o ruído entre amostras consecutivas para parecer mão humana, não serrilhado
        target_jitter = (rand() - 0.5) * 0.72
        jitter = prev_jitter * 0.45 + target_jitter * 0.55
        prev_jitter = jitter
        # Mantém início e fim exatos
        edge_fade = math.sin((i / n_steps) * math.pi)
        x = float(pos.fX) + nx * jitter * edge_fade
        y = float(pos.fY) + ny * jitter * edge_fade
        if i == 0:
            baked.moveTo(x, y)
        else:
            baked.lineTo(x, y)

    return baked


def _point_at(measure: skia.PathMeasure, dist: float) -> tuple[float, float]:
    res = measure.getPosTan(max(0.0, min(dist, measure.getLength())))
    if not res:
        return 0.0, 0.0
    pos, _tan = res
    return float(pos.fX), float(pos.fY)


def build_timeline(
    strokes: list[StrokeSpec],
    fps: int = 60,
    speed: float = 1.0,
    hold_end_sec: float = 1.5,
) -> list[FrameState]:
    """Simula a animação completa a `fps` fixo com movimento fluido e humano da mão."""
    measures: list[tuple[skia.PathMeasure, float]] = []
    for idx, spec in enumerate(strokes):
        p = build_skia_path(spec, seed_offset=idx)
        m = skia.PathMeasure(p, False)
        measures.append((m, float(m.getLength())))

    if not measures:
        return []

    first_x, first_y = _point_at(measures[0][0], 0.0)

    phase = "entering"
    hand_x = 900.0
    hand_y = 640.0
    prev_x = hand_x
    prev_y = hand_y
    rotation = 2.0
    lift = 1.0
    opacity = 0.0

    from_x, from_y = hand_x, hand_y
    to_x, to_y = first_x, first_y
    travel_elapsed = 0.0
    travel_duration = 0.72
    travel_peak_lift = 1.0

    current_stroke_idx = 0
    current_progress = 0.0

    # Velocidade base mais calma e orgânica (antes: 820 px/s)
    base_px_per_sec = 460.0

    dt = 1.0 / fps
    done_elapsed = 0.0
    frames: list[FrameState] = []

    frame_idx = 0
    max_frames = fps * 240  # guarda de segurança (4 minutos)

    while frame_idx < max_frames:
        elapsed = frame_idx * dt

        if phase == "entering":
            travel_elapsed += dt * speed
            t = min(1.0, travel_elapsed / travel_duration)
            e = ease_in_out_cubic(t)
            hand_x = from_x + (to_x - from_x) * e
            hand_y = from_y + (to_y - from_y) * e
            opacity = min(1.0, t * 2.0)
            lift = 1.0 if t < 0.60 else 1.0 - ease_in_out_cubic((t - 0.60) / 0.40)
            if t >= 1.0:
                phase = "drawing"
                lift = 0.0
                opacity = 1.0

        elif phase == "traveling":
            travel_elapsed += dt * speed
            t = min(1.0, travel_elapsed / travel_duration)
            e = ease_in_out_cubic(t)
            hand_x = from_x + (to_x - from_x) * e
            hand_y = from_y + (to_y - from_y) * e
            lift = math.sin(t * math.pi) * travel_peak_lift
            opacity = 1.0
            if t >= 1.0:
                phase = "drawing"
                lift = 0.0

        elif phase == "drawing":
            spec = strokes[current_stroke_idx]
            measure, length = measures[current_stroke_idx]

            # Limita picos extremos de velocidade em rabiscos para evitar tremor
            capped_factor = min(spec.speed_factor, 1.55)
            # Perfil humano: acelera suave no começo do traço e desacelera no final
            frac = current_progress / max(1.0, length)
            human_ease = 0.62 + 0.52 * math.sin(frac * math.pi)
            step_len = base_px_per_sec * capped_factor * human_ease * speed * dt

            current_progress += step_len

            if current_progress >= length:
                # Conclui o traço atual
                end_x, end_y = _point_at(measure, length)
                current_stroke_idx += 1
                current_progress = 0.0

                if current_stroke_idx >= len(strokes):
                    phase = "exiting"
                    from_x, from_y = hand_x, hand_y
                    to_x, to_y = 920.0, 660.0
                    travel_elapsed = 0.0
                    travel_duration = 0.80
                else:
                    next_x, next_y = _point_at(measures[current_stroke_idx][0], 0.0)
                    dist = math.hypot(next_x - end_x, next_y - end_y)
                    if dist > 6.0:
                        phase = "traveling"
                        from_x, from_y = hand_x, hand_y
                        to_x, to_y = next_x, next_y
                        travel_elapsed = 0.0
                        if dist <= 26.0:
                            # Micro-deslocamento entre hachuras vizinhas: deslize curto sem pulo brusco
                            travel_duration = 0.09 + (dist / 26.0) * 0.07
                            travel_peak_lift = 0.25
                        else:
                            # Deslocamento médio/longo: arco respirado e natural
                            travel_duration = min(0.42, max(0.18, dist / 680.0))
                            travel_peak_lift = min(1.0, 0.45 + dist / 240.0)
            else:
                # Ponto alvo no traço (com leve lookahead em rabiscos rápidos)
                is_scribble_or_short = (spec.style == "scribble") or (length < 34.0)
                lookahead = 10.0 if is_scribble_or_short else 2.0
                target_x, target_y = _point_at(measure, min(length, current_progress + lookahead))

                # Inércia suave: acompanha de perto em contornos, desliza suave em rabiscos/hachuras
                follow_rate = 14.0 if is_scribble_or_short else 34.0
                alpha = 1.0 - math.exp(-follow_rate * dt)
                hand_x += (target_x - hand_x) * alpha
                hand_y += (target_y - hand_y) * alpha
                lift = 0.0
                opacity = 1.0

        elif phase == "exiting":
            travel_elapsed += dt * max(0.8, speed)
            t = min(1.0, travel_elapsed / travel_duration)
            e = ease_in_out_cubic(t)
            hand_x = from_x + (to_x - from_x) * e
            hand_y = from_y + (to_y - from_y) * e
            lift = min(1.0, t * 2.2)
            opacity = max(0.0, 1.0 - (t**1.6))
            if t >= 1.0:
                phase = "done"
                opacity = 0.0

        elif phase == "done":
            done_elapsed += dt
            if done_elapsed >= hold_end_sec:
                break

        # Micro-rotação bem suave e orgânica do punho (sem tremular em curvas fechadas)
        vx = (hand_x - prev_x) / dt
        vy = (hand_y - prev_y) / dt
        motion_tilt = max(-3.8, min(4.5, vx * 0.0032 + vy * 0.0018))
        organic_sway = math.sin(elapsed * 2.4) * 0.45 + math.cos(elapsed * 1.4) * 0.25
        target_rot = motion_tilt + organic_sway
        damp = 1.0 - math.exp(-5.5 * dt)
        rotation += (target_rot - rotation) * damp
        prev_x, prev_y = hand_x, hand_y

        float_offset_y = 0.0
        if phase == "done":
            float_offset_y = -1.5 + 1.5 * math.cos(done_elapsed * (math.tau / 6.0))

        active_idx = current_stroke_idx if (phase == "drawing" and current_stroke_idx < len(strokes)) else -1
        frames.append(
            FrameState(
                frame_idx=frame_idx,
                time_sec=elapsed,
                completed_count=current_stroke_idx,
                active_idx=active_idx,
                active_progress=current_progress if active_idx >= 0 else 0.0,
                hand_x=hand_x,
                hand_y=hand_y,
                hand_rotation=rotation,
                hand_lift=lift,
                hand_opacity=opacity,
                float_offset_y=float_offset_y,
            )
        )
        frame_idx += 1

    return frames
