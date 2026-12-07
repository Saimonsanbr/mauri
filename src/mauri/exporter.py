"""Fast parallel video exporter (multiprocessing -> FFmpeg pipe) and smart contact-sheet previewer."""

from __future__ import annotations

import math
import multiprocessing as mp
import os
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import skia

from mauri.checker import extract_smart_timestamps
from mauri.fonts import make_font
from mauri.renderer import SceneRenderer
from mauri.schema import Scene

# Per-worker cached renderer (avoids re-baking background on every frame!)
_WORKER_RENDERER: SceneRenderer | None = None


def _init_worker(scene_json: str, base_dir: str) -> None:
    global _WORKER_RENDERER
    scene = Scene.model_validate_json(scene_json)
    _WORKER_RENDERER = SceneRenderer(scene, base_dir=base_dir)


def _render_frame_bytes(frame_args: tuple[float, bool]) -> bytes:
    assert _WORKER_RENDERER is not None
    t, debug_boxes = frame_args
    surface, _ = _WORKER_RENDERER.render_frame(t, debug_boxes=debug_boxes)
    img = surface.makeImageSnapshot()
    return img.tobytes()


def export_preview(
    scene: Scene,
    output_path: str | Path,
    base_dir: str | Path = "",
    frames: int = 6,
    t_from: float | None = None,
    t_to: float | None = None,
    timestamps: list[float] | None = None,
    smart: bool = True,
    debug_boxes: bool = False,
    tile_width: int = 640,
) -> tuple[Path, list[float], float]:
    """Render a contact-sheet PNG (or single high-res frame if 1 timestamp) in milliseconds."""
    t0 = time.perf_counter()
    if timestamps:
        ts_list = [max(0.0, min(scene.video.duration, t)) for t in timestamps]
    elif smart:
        ts_list = extract_smart_timestamps(scene, count=frames, t_from=t_from, t_to=t_to)
    else:
        lo = max(0.0, t_from if t_from is not None else 0.0)
        hi = min(scene.video.duration, t_to if t_to is not None else scene.video.duration)
        if frames <= 1:
            ts_list = [round(lo, 3)]
        else:
            ts_list = [round(lo + (hi - lo) * (i / (frames - 1)), 3) for i in range(frames)]

    renderer = SceneRenderer(scene, base_dir=base_dir)
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    # Single frame -> save full resolution directly
    if len(ts_list) == 1:
        surf, _ = renderer.render_frame(ts_list[0], debug_boxes=debug_boxes)
        img = surf.makeImageSnapshot()
        img.save(str(out_p), skia.kPNG)
        return out_p, ts_list, time.perf_counter() - t0

    # Multi-frame contact sheet
    n = len(ts_list)
    cols = min(3, n)
    rows = math.ceil(n / cols)
    aspect = scene.video.height / scene.video.width
    tile_w = tile_width
    tile_h = int(round(tile_w * aspect))
    pad = 12
    sheet_w = cols * tile_w + (cols + 1) * pad
    sheet_h = rows * tile_h + (rows + 1) * pad

    sheet = skia.Surface(sheet_w, sheet_h)
    sc = sheet.getCanvas()
    sc.clear(skia.ColorSetARGB(255, 22, 23, 27))

    label_font = make_font("Montserrat-Bold", 18)
    pill_paint = skia.Paint(Color=skia.ColorSetARGB(195, 15, 16, 20), AntiAlias=True)
    text_paint = skia.Paint(Color=skia.ColorWHITE, AntiAlias=True)
    border_paint = skia.Paint(
        Color=skia.ColorSetARGB(90, 255, 255, 255),
        Style=skia.Paint.kStroke_Style,
        StrokeWidth=1.0,
    )

    for idx, ts in enumerate(ts_list):
        surf, _ = renderer.render_frame(ts, debug_boxes=debug_boxes)
        frame_img = surf.makeImageSnapshot()
        r = idx // cols
        c = idx % cols
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + pad)
        dst = skia.Rect.MakeXYWH(x, y, tile_w, tile_h)
        sc.drawImageRect(frame_img, dst, skia.SamplingOptions(skia.FilterMode.kLinear))
        sc.drawRect(dst, border_paint)

        # Stamp timestamp pill
        tag = f"t={ts:.2f}s"
        tw = float(label_font.measureText(tag))
        pill = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x + 10, y + 10, tw + 18, 28), 6, 6)
        sc.drawRRect(pill, pill_paint)
        sc.drawString(tag, x + 19, y + 30, label_font, text_paint)

    sheet.makeImageSnapshot().save(str(out_p), skia.kPNG)
    return out_p, ts_list, time.perf_counter() - t0


def export_video(
    scene: Scene,
    output_path: str | Path,
    base_dir: str | Path = "",
    t_from: float | None = None,
    t_to: float | None = None,
    alpha: bool = False,
    workers: int | None = None,
    debug_boxes: bool = False,
    audio_path: str | Path | None = None,
) -> dict[str, Any]:
    """Render frames in parallel and pipe raw RGBA directly to FFmpeg (VideoToolbox or Alpha)."""
    t0 = time.perf_counter()
    fps = scene.video.fps
    lo = max(0.0, t_from if t_from is not None else 0.0)
    hi = min(scene.video.duration, t_to if t_to is not None else scene.video.duration)
    if hi <= lo:
        raise ValueError(f"Invalid render range: from={lo}s to={hi}s")

    total_frames = max(1, int(round((hi - lo) * fps)))
    frame_args = [(lo + i / fps, debug_boxes) for i in range(total_frames)]

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    # Build FFmpeg command
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{scene.video.width}x{scene.video.height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
    ]

    if audio_path is not None:
        if lo > 0.0:
            cmd += ["-ss", f"{lo:.3f}"]
        cmd += ["-i", str(audio_path)]

    if alpha:
        if out_p.suffix.lower() == ".webm":
            cmd += ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24"]
        else:
            cmd += ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    else:
        # Use Apple Silicon VideoToolbox hardware acceleration for blazing-fast MP4 encoding
        cmd += [
            "-c:v",
            "h264_videotoolbox",
            "-b:v",
            "12M",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
        ]

    if audio_path is not None:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]

    cmd.append(str(out_p))

    n_workers = workers or max(1, min(os.cpu_count() or 4, 8))
    scene_json = scene.model_dump_json()

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    try:
        if n_workers == 1 or total_frames < 12:
            renderer = SceneRenderer(scene, base_dir=base_dir)
            for t_val, dbg in frame_args:
                surf, _ = renderer.render_frame(t_val, debug_boxes=dbg)
                proc.stdin.write(surf.makeImageSnapshot().tobytes())
        else:
            ctx = mp.get_context("spawn")
            with ProcessPoolExecutor(
                max_workers=n_workers,
                mp_context=ctx,
                initializer=_init_worker,
                initargs=(scene_json, str(base_dir)),
            ) as pool:
                chunk = max(1, min(8, total_frames // (n_workers * 4)))
                for raw_bytes in pool.map(_render_frame_bytes, frame_args, chunksize=chunk):
                    proc.stdin.write(raw_bytes)
    finally:
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg exited with code {ret}: {stderr.strip()}")

    elapsed = time.perf_counter() - t0
    return {
        "output": str(out_p),
        "frames": total_frames,
        "duration": round(hi - lo, 3),
        "fps": fps,
        "elapsed_sec": round(elapsed, 2),
        "render_fps": round(total_frames / max(0.001, elapsed), 1),
        "realtime_x": round((hi - lo) / max(0.001, elapsed), 2),
        "workers": n_workers,
    }
