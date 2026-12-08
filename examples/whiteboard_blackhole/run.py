"""CLI autocontido para rodar o exemplo experimental `whiteboard_blackhole` usando o ambiente do mauri.

Uso (a partir da raiz do repositório mauri):
    uv run python examples/whiteboard_blackhole/run.py preview -o out/preview_whiteboard.png --frames 6
    uv run python examples/whiteboard_blackhole/run.py render -o out/whiteboard_blackhole.mp4 --speed 1.3
"""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

# Permite executar diretamente via `python examples/whiteboard_blackhole/run.py`
_EXAMPLE_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _EXAMPLE_DIR.parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from examples.whiteboard_blackhole.geometry import StrokeSpec, build_all_strokes
from examples.whiteboard_blackhole.renderer import RenderConfig, SkiaSketchRenderer
from examples.whiteboard_blackhole.timeline import FrameState, build_timeline

_WORKER_RENDERER: SkiaSketchRenderer | None = None


def _init_worker(strokes: list[StrokeSpec], config: RenderConfig) -> None:
    global _WORKER_RENDERER
    _WORKER_RENDERER = SkiaSketchRenderer(strokes, config)


def _render_chunk(states: list[FrameState]) -> list[bytes]:
    assert _WORKER_RENDERER is not None
    return [_WORKER_RENDERER.render_frame_rgba(s) for s in states]


def _make_config(args: argparse.Namespace) -> RenderConfig:
    assets_dir = _EXAMPLE_DIR / "assets"
    hand_path = Path(args.hand) if getattr(args, "hand", None) else assets_dir / "hand.png"
    meta_path = hand_path.with_name("hand_meta.json")
    return RenderConfig(
        width=args.width,
        height=args.height,
        transparent_bg=getattr(args, "alpha", False),
        show_hand=not getattr(args, "no_hand", False),
        paper_grain=not getattr(args, "no_grain", False),
        hand_image_path=hand_path,
        hand_meta_path=meta_path,
        hand_target_height=getattr(args, "hand_size", 560.0),
    )


def _supports_videotoolbox() -> bool:
    if platform.system() != "Darwin":
        return False
    probe = subprocess.run(
        [
            "ffmpeg",
            "-loglevel", "error",
            "-f", "lavfi",
            "-i", "color=c=black:s=64x64:d=0.05",
            "-frames:v", "1",
            "-c:v", "h264_videotoolbox",
            "-f", "null",
            "-",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return probe.returncode == 0


def cmd_preview(args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    strokes = build_all_strokes()
    timeline = build_timeline(strokes, fps=args.fps, speed=args.speed, hold_end_sec=0.8)
    config = _make_config(args)
    renderer = SkiaSketchRenderer(strokes, config)

    n = max(1, args.frames)
    indices = [int(round(i * (len(timeline) - 1) / max(1, n - 1))) for i in range(n)]
    cols = min(3, n)
    rows = (n + cols - 1) // cols

    tile_w = 640
    tile_h = int(round(tile_w * (config.height / config.width)))
    pad = 12
    sheet = Image.new("RGB", (cols * tile_w + (cols + 1) * pad, rows * tile_h + (rows + 1) * pad), (24, 24, 27))
    draw = ImageDraw.Draw(sheet)

    for pos, f_idx in enumerate(indices):
        state = timeline[f_idx]
        rgba = renderer.render_frame_rgba(state)
        frame_img = Image.frombytes("RGBA", (config.width, config.height), rgba).convert("RGB")
        thumb = frame_img.resize((tile_w, tile_h), Image.Resampling.LANCZOS)

        r = pos // cols
        c = pos % cols
        x0 = pad + c * (tile_w + pad)
        y0 = pad + r * (tile_h + pad)
        sheet.paste(thumb, (x0, y0))

        label = f"t={state.time_sec:.2f}s  (frame {state.frame_idx}/{len(timeline) - 1})"
        draw.rectangle([x0 + 8, y0 + 8, x0 + 235, y0 + 30], fill=(18, 18, 20))
        draw.text((x0 + 14, y0 + 13), label, fill=(245, 245, 245))

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    dt = time.perf_counter() - t0
    print(
        f"Preview salvo em {out_path} ({n} frames de {len(timeline)} totais, "
        f"duração {timeline[-1].time_sec:.2f}s) em {dt:.2f}s"
    )


def cmd_render(args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    strokes = build_all_strokes()
    timeline = build_timeline(strokes, fps=args.fps, speed=args.speed, hold_end_sec=args.hold_end)
    config = _make_config(args)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    workers = args.workers or min(8, os.cpu_count() or 4)
    total_frames = len(timeline)
    duration = timeline[-1].time_sec if timeline else 0.0

    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-loglevel", "error",
        "-f", "rawvideo",
        "-pix_fmt", "rgba",
        "-s", f"{config.width}x{config.height}",
        "-r", str(args.fps),
        "-i", "-",
    ]

    if config.transparent_bg:
        ffmpeg_cmd += [
            "-c:v", "prores_ks",
            "-profile:v", "4444",
            "-pix_fmt", "yuva444p10le",
            str(out_path),
        ]
    else:
        if not args.software_encode and _supports_videotoolbox():
            ffmpeg_cmd += [
                "-c:v", "h264_videotoolbox",
                "-b:v", "12M",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_path),
            ]
        else:
            ffmpeg_cmd += [
                "-c:v", "libx264",
                "-crf", "17",
                "-preset", "fast",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                str(out_path),
            ]

    print(
        f"Renderizando {total_frames} frames ({duration:.2f}s @ {args.fps}fps, "
        f"{config.width}x{config.height}) com {workers} workers Skia -> FFmpeg..."
    )

    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    chunk_size = max(1, min(16, total_frames // max(1, workers * 2)))
    chunks = [timeline[i : i + chunk_size] for i in range(0, total_frames, chunk_size)]

    try:
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_init_worker,
            initargs=(strokes, config),
        ) as pool:
            for chunk_bytes in pool.map(_render_chunk, chunks):
                for raw in chunk_bytes:
                    proc.stdin.write(raw)
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg falhou com código {ret}")
    except Exception:
        proc.kill()
        proc.wait()
        raise

    elapsed = time.perf_counter() - t0
    fps_speed = total_frames / max(0.001, elapsed)
    print(f"Concluído: {out_path} em {elapsed:.2f}s ({fps_speed:.1f} fps de renderização)")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="whiteboard-blackhole",
        description="Exemplo experimental de whiteboard/esboço à mão em Python + Skia + FFmpeg.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("-o", "--output", required=True, help="Arquivo de saída (.png ou .mp4/.mov)")
        p.add_argument("--width", type=int, default=1920)
        p.add_argument("--height", type=int, default=1080)
        p.add_argument("--fps", type=int, default=60)
        p.add_argument("--speed", type=float, default=1.3, help="Multiplicador de velocidade (ex: 1.0, 1.3, 1.8)")
        p.add_argument("--no-hand", action="store_true", help="Oculta a mão")
        p.add_argument("--no-grain", action="store_true", help="Fundo branco puro sem grão sutil de papel")
        p.add_argument("--hand", type=str, default=None, help="Caminho customizado para o PNG da mão")
        p.add_argument("--hand-size", type=float, default=560.0, help="Altura da mão + antebraço no viewBox")

    p_prev = sub.add_parser("preview", help="Gera contact-sheet PNG rápido (~1s) para inspeção visual")
    add_common(p_prev)
    p_prev.add_argument("--frames", type=int, default=6, help="Número de frames no contact-sheet")
    p_prev.set_defaults(func=cmd_preview)

    p_ren = sub.add_parser("render", help="Renderiza o vídeo completo via Skia paralelo + FFmpeg")
    add_common(p_ren)
    p_ren.add_argument("--workers", type=int, default=None, help="Número de workers CPU")
    p_ren.add_argument("--hold-end", type=float, default=1.5, help="Segundos de pausa suave ao final")
    p_ren.add_argument("--alpha", action="store_true", help="Exporta com fundo transparente (ProRes 4444 .mov)")
    p_ren.add_argument("--software-encode", action="store_true", help="Força libx264 em vez de VideoToolbox")
    p_ren.set_defaults(func=cmd_render)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
