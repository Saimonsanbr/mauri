"""mauri — Native AI-first motion graphics engine (Skia + FFmpeg)."""

from mauri.checker import check_scene_geometry, extract_smart_timestamps
from mauri.exporter import export_preview, export_video
from mauri.renderer import SceneRenderer
from mauri.schema import Scene, load_scene

__all__ = [
    "Scene",
    "SceneRenderer",
    "check_scene_geometry",
    "export_preview",
    "export_video",
    "extract_smart_timestamps",
    "load_scene",
]
