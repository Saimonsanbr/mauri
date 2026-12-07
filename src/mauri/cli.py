"""CLI entrypoint for mauri — designed for AI agents and humans alike."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from pydantic import ValidationError

from mauri.checker import check_scene_geometry
from mauri.exporter import export_preview, export_video
from mauri.fonts import list_bundled_fonts
from mauri.schema import Scene, load_scene
from mauri.svg_assets import list_builtin_icons
from mauri.themes import PRESETS


def _load_or_fail(scene_path: str) -> tuple[Scene, Path]:
    try:
        return load_scene(scene_path)
    except ValidationError as exc:
        click.echo("Validation failed:", err=True)
        for err in exc.errors():
            loc = ".".join(str(x) for x in err["loc"])
            click.echo(f"  - {loc}: {err['msg']}", err=True)
        sys.exit(1)
    except Exception as exc:
        click.echo(f"Error loading {scene_path}: {exc}", err=True)
        sys.exit(1)


@click.group()
@click.version_option("0.1.0", prog_name="mauri")
def main() -> None:
    """mauri — Native AI-first motion graphics engine (Skia + FFmpeg)."""


@main.command()
@click.argument("scene_file", type=click.Path(exists=True))
def validate(scene_file: str) -> None:
    """Validate scene YAML/JSON syntax and schema."""
    scene, _ = _load_or_fail(scene_file)
    click.echo(
        f"OK: {scene_file} ({scene.video.width}x{scene.video.height} @ {scene.video.fps}fps, "
        f"{scene.video.duration:.2f}s, {len(scene.elements)} elements)"
    )


@main.command()
@click.argument("scene_file", type=click.Path(exists=True))
@click.option("--json-out", "as_json", is_flag=True, help="Output issues as JSON.")
@click.option("--safe-margin", default=0.04, show_default=True, help="Outer safe-area margin ratio.")
def check(scene_file: str, as_json: bool, safe_margin: float) -> None:
    """Run deterministic geometry and timeline checks (clipping, safe-area, overlaps)."""
    scene, base_dir = _load_or_fail(scene_file)
    issues = check_scene_geometry(scene, base_dir=base_dir, safe_margin=safe_margin)

    if as_json:
        payload = [
            {
                "severity": i.severity,
                "code": i.code,
                "timestamp": i.timestamp,
                "elements": i.elements,
                "message": i.message,
            }
            for i in issues
        ]
        click.echo(json.dumps({"ok": not any(i.severity == "error" for i in issues), "issues": payload}, indent=2))
    else:
        if not issues:
            click.echo(f"OK: no geometry or timeline issues detected in {scene_file}.")
        else:
            for i in issues:
                tag = "ERROR" if i.severity == "error" else "WARN "
                click.echo(f"[{tag}] ({i.code}) {i.message}")

    if any(i.severity == "error" for i in issues):
        sys.exit(2)


@main.command()
@click.argument("scene_file", type=click.Path(exists=True))
@click.option("-o", "--output", default="preview.png", show_default=True, help="Output PNG path.")
@click.option("--frames", default=6, show_default=True, type=int, help="Number of frames in contact sheet.")
@click.option("--from", "t_from", default=None, type=float, help="Start time in seconds.")
@click.option("--to", "t_to", default=None, type=float, help="End time in seconds.")
@click.option("--at", default=None, type=str, help="Comma-separated exact timestamps (e.g. 0.5,2.0,4.5).")
@click.option("--smart/--uniform", default=True, show_default=True, help="Pick smart timeline keyframes vs uniform.")
@click.option("--debug-boxes", is_flag=True, help="Overlay bounding boxes and safe-area guides.")
@click.option("--tile-width", default=640, show_default=True, type=int, help="Tile width in contact sheet.")
def preview(
    scene_file: str,
    output: str,
    frames: int,
    t_from: float | None,
    t_to: float | None,
    at: str | None,
    smart: bool,
    debug_boxes: bool,
    tile_width: int,
) -> None:
    """Render a fast contact-sheet PNG (or single frame) to visually verify the animation."""
    scene, base_dir = _load_or_fail(scene_file)
    ts_list = [float(x.strip()) for x in at.split(",") if x.strip()] if at else None
    out_p, used_ts, elapsed = export_preview(
        scene,
        output_path=output,
        base_dir=base_dir,
        frames=frames,
        t_from=t_from,
        t_to=t_to,
        timestamps=ts_list,
        smart=smart,
        debug_boxes=debug_boxes,
        tile_width=tile_width,
    )
    ts_str = ", ".join(f"{t:.2f}s" for t in used_ts)
    click.echo(f"Preview saved: {out_p} ({len(used_ts)} frames: [{ts_str}]) in {elapsed:.2f}s")


@main.command()
@click.argument("scene_file", type=click.Path(exists=True))
@click.option("-o", "--output", default="output.mp4", show_default=True, help="Output video path (.mp4, .mov, .webm).")
@click.option("--from", "t_from", default=None, type=float, help="Start time in seconds (partial render).")
@click.option("--to", "t_to", default=None, type=float, help="End time in seconds (partial render).")
@click.option("--alpha", is_flag=True, help="Export with alpha transparency (ProRes 4444 .mov or VP9 .webm).")
@click.option("--audio", "audio_path", default=None, type=click.Path(exists=True), help="Optional audio track to mux into the final video.")
@click.option("--workers", default=None, type=int, help="Parallel worker count.")
@click.option("--debug-boxes", is_flag=True, help="Overlay bounding boxes and safe-area guides.")
def render(
    scene_file: str,
    output: str,
    t_from: float | None,
    t_to: float | None,
    alpha: bool,
    audio_path: str | None,
    workers: int | None,
    debug_boxes: bool,
) -> None:
    """Render the scene (or a time slice) to video via parallel Skia + FFmpeg."""
    scene, base_dir = _load_or_fail(scene_file)
    stats = export_video(
        scene,
        output_path=output,
        base_dir=base_dir,
        t_from=t_from,
        t_to=t_to,
        alpha=alpha,
        workers=workers,
        debug_boxes=debug_boxes,
        audio_path=audio_path,
    )
    click.echo(
        f"Rendered: {stats['output']} | {stats['frames']} frames ({stats['duration']}s @ {stats['fps']}fps) "
        f"in {stats['elapsed_sec']}s ({stats['render_fps']} fps, {stats['realtime_x']}x realtime, {stats['workers']} workers)"
    )


@main.command()
@click.option("--full", is_flag=True, help="Print full JSON Schema.")
def schema(full: bool) -> None:
    """Print available presets, bundled fonts, built-in icons, and JSON Schema for AI agents."""
    if full:
        click.echo(json.dumps(Scene.model_json_schema(), indent=2))
        return
    summary = {
        "themes": sorted(PRESETS.keys()),
        "fonts": list_bundled_fonts(),
        "builtin_icons": list_builtin_icons(),
        "element_types": [
            "text",
            "rich_text",
            "shape",
            "svg",
            "card",
            "tag",
            "pictogram_grid",
            "radial_layout",
            "badge_row",
            "image",
        ],
        "commands": ["validate", "check", "preview", "render", "schema"],
    }
    click.echo(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
