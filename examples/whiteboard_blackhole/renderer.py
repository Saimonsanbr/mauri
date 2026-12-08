"""Motor de renderização nativo 2D com Google Skia (sem navegador/Chromium).

Renderiza o esboço vetorial com textura orgânica de grafite/nanquim e compõe
a mão fotorrealista recortada em PNG transparente com sombra projetada dinâmica.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import skia

from .geometry import VIEWBOX_HEIGHT, VIEWBOX_WIDTH, StrokeSpec
from .timeline import FrameState, build_skia_path


@dataclass(slots=True)
class RenderConfig:
    width: int = 1920
    height: int = 1080
    transparent_bg: bool = False
    show_hand: bool = True
    paper_grain: bool = True
    hand_image_path: Path | None = None
    hand_meta_path: Path | None = None
    # Altura alvo da mão + antebraço longo em unidades do viewBox (800x550)
    hand_target_height: float = 560.0


class SkiaSketchRenderer:
    """Mantém caches de Paths, Paints, fundo pré-assado e imagem da mão por worker."""

    def __init__(self, strokes: list[StrokeSpec], config: RenderConfig) -> None:
        self.strokes = strokes
        self.config = config

        # Escala aspect-preserving para centralizar o viewBox 800x550 na resolução de saída
        margin_scale = 0.94
        sx = (config.width * margin_scale) / VIEWBOX_WIDTH
        sy = (config.height * margin_scale) / VIEWBOX_HEIGHT
        self.scale = min(sx, sy)
        self.offset_x = (config.width - VIEWBOX_WIDTH * self.scale) * 0.5
        self.offset_y = (config.height - VIEWBOX_HEIGHT * self.scale) * 0.5

        # Pré-compila todos os Paths (já com textura orgânica pré-assada) e PathMeasures do Skia
        self.paths: list[skia.Path] = []
        self.measures: list[skia.PathMeasure] = []
        for idx, spec in enumerate(strokes):
            p = build_skia_path(spec, seed_offset=idx)
            self.paths.append(p)
            self.measures.append(skia.PathMeasure(p, False))

        def make_paint(width: float, color: int, alpha: int) -> skia.Paint:
            paint = skia.Paint(
                AntiAlias=True,
                Style=skia.Paint.kStroke_Style,
                StrokeWidth=width,
                StrokeCap=skia.Paint.kRound_Cap,
                StrokeJoin=skia.Paint.kRound_Join,
                Color=color,
            )
            paint.setAlphaf(alpha / 255.0)
            return paint

        self.paints = {
            "thin": make_paint(1.3, skia.ColorSetRGB(0x22, 0x22, 0x22), int(255 * 0.85)),
            "medium": make_paint(1.9, skia.ColorSetRGB(0x22, 0x22, 0x22), int(255 * 0.95)),
            "scribble": make_paint(2.2, skia.ColorSetRGB(0x18, 0x18, 0x18), 255),
        }

        # Pré-assa o fundo (papel sutil ou branco puro) uma única vez por worker
        self.bg_image: skia.Image | None = None
        if not config.transparent_bg:
            self.bg_image = self._bake_background(config.width, config.height, config.paper_grain)

        # Carrega a imagem fotorrealista da mão + metadados da ponta da caneta
        self.hand_image: skia.Image | None = None
        self.hand_tip_x = 0.0
        self.hand_tip_y = 0.0
        self.hand_scale = 1.0

        if config.show_hand and config.hand_image_path and config.hand_image_path.exists():
            self.hand_image = skia.Image.open(str(config.hand_image_path))
            if config.hand_meta_path and config.hand_meta_path.exists():
                meta = json.loads(config.hand_meta_path.read_text(encoding="utf-8"))
                self.hand_tip_x = float(meta["tip_x"])
                self.hand_tip_y = float(meta["tip_y"])
                img_h = float(meta["height"])
            else:
                img_h = float(self.hand_image.height())
            self.hand_scale = config.hand_target_height / max(1.0, img_h)

        # Superfície reutilizável por frame (zero alocação repetida)
        self.surface = skia.Surface(config.width, config.height)

    @staticmethod
    def _bake_background(width: int, height: int, paper_grain: bool) -> skia.Image:
        if not paper_grain:
            surf = skia.Surface(width, height)
            surf.getCanvas().clear(skia.ColorWHITE)
            return surf.makeImageSnapshot()

        # Textura muito sutil de papel branco editorial (#FDFDFB com micro-grão)
        rng = np.random.default_rng(7)
        noise = rng.integers(-3, 4, size=(height, width, 1), dtype=np.int16)
        base = np.full((height, width, 4), [252, 252, 250, 255], dtype=np.int16)
        base[:, :, :3] = np.clip(base[:, :, :3] + noise, 240, 255)
        rgba = base.astype(np.uint8)
        return skia.Image.fromarray(rgba, colorType=skia.ColorType.kRGBA_8888_ColorType)

    def render_frame_rgba(self, state: FrameState) -> bytes:
        canvas = self.surface.getCanvas()
        if self.config.transparent_bg:
            canvas.clear(skia.ColorTRANSPARENT)
        elif self.bg_image is not None:
            canvas.drawImage(self.bg_image, 0, 0)
        else:
            canvas.clear(skia.ColorWHITE)

        canvas.save()
        canvas.translate(self.offset_x, self.offset_y + state.float_offset_y * self.scale)
        canvas.scale(self.scale, self.scale)

        # 1. Desenha todos os traços já concluídos
        for idx in range(state.completed_count):
            canvas.drawPath(self.paths[idx], self.paints[self.strokes[idx].style])

        # 2. Desenha o trecho parcial do traço ativo (via PathMeasure.getSegment)
        if state.active_idx >= 0 and state.active_progress > 0.0:
            partial = skia.Path()
            self.measures[state.active_idx].getSegment(0.0, state.active_progress, partial, True)
            canvas.drawPath(partial, self.paints[self.strokes[state.active_idx].style])

        # 3. Compõe a mão fotorrealista + sombra projetada realista no papel
        if self.config.show_hand and self.hand_image is not None and state.hand_opacity > 0.005:
            self._draw_hand(canvas, state)

        canvas.restore()

        img = self.surface.makeImageSnapshot()
        return img.tobytes()

    def _draw_hand(self, canvas: skia.Canvas, state: FrameState) -> None:
        assert self.hand_image is not None
        lift = state.hand_lift
        opacity = state.hand_opacity

        canvas.save()
        # Âncora exata na ponta da caneta
        canvas.translate(state.hand_x, state.hand_y)
        canvas.rotate(state.hand_rotation)

        # Sombra projetada suave (afasta e difunde quando a caneta levanta)
        shadow_dx = 6.0 + lift * 15.0
        shadow_dy = 10.0 + lift * 19.0
        shadow_blur = 6.0 + lift * 8.5
        shadow_alpha = max(0.04, (0.24 - lift * 0.09) * opacity)

        shadow_paint = skia.Paint(AntiAlias=True)
        shadow_paint.setColorFilter(
            skia.ColorFilters.Blend(skia.ColorSetARGB(int(shadow_alpha * 255), 28, 25, 23), skia.BlendMode.kSrcIn)
        )
        shadow_paint.setImageFilter(skia.ImageFilters.Blur(shadow_blur, shadow_blur))

        canvas.save()
        canvas.translate(shadow_dx, shadow_dy)
        canvas.scale(self.hand_scale, self.hand_scale)
        canvas.translate(-self.hand_tip_x, -self.hand_tip_y)
        canvas.drawImage(
            self.hand_image,
            0,
            0,
            skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear),
            shadow_paint,
        )
        canvas.restore()

        # Mão principal com leve elevação e aumento de escala quando levantada
        lift_x = lift * 3.5
        lift_y = -lift * 9.5
        lift_scale = 1.0 + lift * 0.032

        hand_paint = skia.Paint(AntiAlias=True)
        hand_paint.setAlphaf(opacity)

        canvas.save()
        canvas.translate(lift_x, lift_y)
        canvas.scale(self.hand_scale * lift_scale, self.hand_scale * lift_scale)
        canvas.translate(-self.hand_tip_x, -self.hand_tip_y)
        canvas.drawImage(
            self.hand_image,
            0,
            0,
            skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear),
            hand_paint,
        )
        canvas.restore()

        canvas.restore()
