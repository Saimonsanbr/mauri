"""Recorte chroma-key (#00FF00) com despill e detecção automática da ponta da caneta.

Uso:
    uv run python scripts/cutout_hand.py assets/hand_raw.png assets/hand.png
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def cutout_chroma_green(
    input_path: Path,
    output_path: Path,
    meta_path: Path | None = None,
) -> dict:
    img = Image.open(input_path).convert("RGBA")
    arr = np.asarray(img, dtype=np.float32)

    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]

    # Quanto o verde excede o maior entre vermelho e azul (chroma-key)
    max_rb = np.maximum(r, b)
    green_excess = g - max_rb

    # Também considera saturação verde em relação ao brilho para bordas suaves
    # Pixels claramente verdes (fundo) -> alpha 0; pele/caneta -> alpha 1
    low_thresh = 18.0
    high_thresh = 58.0
    alpha = 1.0 - np.clip((green_excess - low_thresh) / (high_thresh - low_thresh), 0.0, 1.0)

    # Remove pixels muito escuros/verdes residuais apenas quando g domina claramente
    strong_green = (g > 110.0) & (green_excess > 42.0)
    alpha[strong_green] = 0.0

    # Despill: limita o canal verde nas bordas semitransparentes para remover halo verde
    despill_g = np.minimum(g, max_rb + 6.0)
    spill_mask = green_excess > 6.0
    g_clean = np.where(spill_mask, despill_g, g)

    # Suaviza levemente a borda do alpha (anti-aliasing limpo)
    alpha_img = Image.fromarray(np.clip(alpha * 255.0, 0, 255).astype(np.uint8), mode="L")
    alpha_img = alpha_img.filter(ImageFilter.GaussianBlur(radius=0.6))
    alpha_smooth = np.asarray(alpha_img, dtype=np.float32) / 255.0

    # Elimina ruído quase transparente no fundo
    alpha_smooth[alpha_smooth < 0.04] = 0.0

    out = np.zeros_like(arr, dtype=np.uint8)
    out[:, :, 0] = np.clip(r, 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(g_clean, 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(b, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(alpha_smooth * 255.0, 0, 255).astype(np.uint8)

    # Tight crop mantendo margem inferior/direita original para o antebraço não cortar
    ys, xs = np.where(out[:, :, 3] > 20)
    if len(xs) == 0:
        raise RuntimeError("Nenhum pixel opaco encontrado após chroma-key.")

    x_min = max(0, int(xs.min()) - 4)
    y_min = max(0, int(ys.min()) - 4)
    x_max = min(out.shape[1], int(xs.max()) + 4)
    y_max = min(out.shape[0], int(ys.max()) + 4)

    cropped = out[y_min:y_max, x_min:x_max]
    Image.fromarray(cropped, mode="RGBA").save(output_path)

    # Detecta automaticamente a ponta da caneta (pixel opaco mais à esquerda: menor x)
    c_ys, c_xs = np.where(cropped[:, :, 3] > 120)
    min_x = int(c_xs.min())
    tip_mask = c_xs <= min_x + 2
    tip_x = float(min_x)
    tip_y = float(np.median(c_ys[tip_mask]))

    meta = {
        "width": int(cropped.shape[1]),
        "height": int(cropped.shape[0]),
        "tip_x": tip_x,
        "tip_y": tip_y,
    }
    if meta_path is not None:
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    return meta


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Uso: cutout_hand.py <input.png> <output.png> [meta.json]")
        sys.exit(1)
    inp = Path(sys.argv[1])
    outp = Path(sys.argv[2])
    metap = Path(sys.argv[3]) if len(sys.argv) > 3 else outp.with_name("hand_meta.json")
    info = cutout_chroma_green(inp, outp, metap)
    print(json.dumps(info, indent=2))
