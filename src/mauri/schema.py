"""Declarative Pydantic schema for mauri motion graphics scenes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal, Union

import yaml
from pydantic import BaseModel, Field, model_validator


AnchorType = Literal[
    "center",
    "top_left",
    "top_center",
    "top_right",
    "left_center",
    "right_center",
    "bottom_left",
    "bottom_center",
    "bottom_right",
]

EasingType = Literal[
    "linear",
    "ease_out_cubic",
    "ease_in_cubic",
    "ease_in_out_cubic",
    "ease_out_expo",
    "ease_out_back",
    "spring",
]

EffectType = Literal[
    "none",
    "fade",
    "fade_up",
    "fade_down",
    "slide_left",
    "slide_right",
    "pop",
    "scale",
    "swing",
    "draw",
]


class VideoConfig(BaseModel):
    width: int = Field(default=1920, ge=64, le=7680)
    height: int = Field(default=1080, ge=64, le=4320)
    fps: int = Field(default=60, ge=1, le=120)
    duration: float = Field(default=5.0, gt=0.0, le=600.0)


class GridConfig(BaseModel):
    enabled: bool = True
    spacing: int = Field(default=36, ge=8, le=400)
    color: str | None = None
    opacity: float | None = Field(default=None, ge=0.0, le=1.0)
    stroke_width: float = Field(default=1.0, gt=0.0, le=10.0)


class GrainConfig(BaseModel):
    enabled: bool = True
    intensity: float | None = Field(default=None, ge=0.0, le=0.5)
    seed: int = 42


class VignetteConfig(BaseModel):
    enabled: bool = True
    strength: float | None = Field(default=None, ge=0.0, le=1.0)


class ScanlinesConfig(BaseModel):
    enabled: bool = False
    spacing: int = Field(default=6, ge=2, le=60)
    color: str = "#000000"
    opacity: float = Field(default=0.045, ge=0.0, le=0.5)
    stroke_width: float = Field(default=1.0, gt=0.0, le=6.0)


class ThemeConfig(BaseModel):
    preset: Literal["paper_light", "paper_dark_red", "paper_dark", "transparent"] = "paper_light"
    background: str | None = None
    grid: GridConfig = Field(default_factory=GridConfig)
    scanlines: ScanlinesConfig = Field(default_factory=ScanlinesConfig)
    grain: GrainConfig = Field(default_factory=GrainConfig)
    vignette: VignetteConfig = Field(default_factory=VignetteConfig)


class CameraConfig(BaseModel):
    motion: Literal["static", "slow_zoom_in", "slow_zoom_out", "pan"] = "slow_zoom_in"
    amount: float = Field(default=0.04, ge=0.0, le=0.5)
    pan_x: float = 0.0
    pan_y: float = 0.0


class ShadowConfig(BaseModel):
    enabled: bool = True
    dx: float = 0.0
    dy: float = 8.0
    blur: float = 16.0
    color: str = "#000000"
    opacity: float = Field(default=0.18, ge=0.0, le=1.0)


class TransitionConfig(BaseModel):
    effect: EffectType = "fade_up"
    start: float = Field(default=0.0, ge=0.0)
    duration: float = Field(default=0.45, ge=0.0)
    easing: EasingType = "ease_out_cubic"
    distance: float = 36.0
    angle: float = -22.0  # used by swing


class StateChange(BaseModel):
    at: float = Field(ge=0.0)
    duration: float = Field(default=0.35, ge=0.0)
    easing: EasingType = "ease_out_cubic"
    color: str | None = None
    bg_color: str | None = None
    text_color: str | None = None
    opacity: float | None = Field(default=None, ge=0.0, le=1.0)
    scale: float | None = Field(default=None, gt=0.0)
    rotation: float | None = None
    dx: float | None = None
    dy: float | None = None
    strike_through: bool | None = None
    strike_color: str | None = None


class BaseElement(BaseModel):
    id: str
    x: float = 0.5  # <= 1.0 treated as normalized ratio (unless pixel_coords=True)
    y: float = 0.5
    pixel_coords: bool = False
    anchor: AnchorType = "center"
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    scale: float = Field(default=1.0, gt=0.0)
    rotation: float = 0.0  # degrees
    pivot: tuple[float, float] | None = None  # relative to element box (0..1, 0..1)
    shadow: bool | ShadowConfig = False
    enter: TransitionConfig | None = None
    exit: TransitionConfig | None = None
    states: list[StateChange] = Field(default_factory=list)
    ignore_overlap: bool = False

    def resolved_shadow(self) -> ShadowConfig | None:
        if isinstance(self.shadow, bool):
            return ShadowConfig() if self.shadow else None
        return self.shadow if self.shadow.enabled else None


class TextSegment(BaseModel):
    text: str
    color: str = "#1A1A1A"
    font: str | None = None
    size: float | None = None


class TextElement(BaseElement):
    type: Literal["text"] = "text"
    content: str
    font: str = "Montserrat-SemiBold"
    size: float = Field(default=32.0, gt=0.0)
    color: str = "#1A1A1A"
    letter_spacing: float = 0.0
    max_width: float | None = None
    line_height: float = 1.2
    align: Literal["left", "center", "right"] = "left"


class RichTextElement(BaseElement):
    type: Literal["rich_text"] = "rich_text"
    segments: list[TextSegment]
    font: str = "Oswald-Bold"
    size: float = Field(default=120.0, gt=0.0)
    letter_spacing: float = 0.0


class ShapeElement(BaseElement):
    type: Literal["shape"] = "shape"
    shape: Literal["rect", "circle", "line", "arrow"] = "rect"
    width: float = 200.0
    height: float = 100.0
    radius: float = 16.0
    fill: str | None = "#D32F2F"
    stroke: str | None = None
    stroke_width: float = 3.0


class SvgElement(BaseElement):
    type: Literal["svg"] = "svg"
    src: str  # e.g. "builtin:shirt_hanger" or path to .svg
    width: float = 300.0
    height: float | None = None
    tint: str | None = None


class CardElement(BaseElement):
    type: Literal["card"] = "card"
    width: float = 170.0
    height: float = 170.0
    radius: float = 28.0
    bg_color: str = "#F5F4F0"
    border_color: str | None = None
    border_width: float = 0.0
    icon: str | None = None
    icon_size: float = 110.0
    icon_tint: str | None = None
    label: str | None = None
    label_font: str = "Montserrat-Bold"
    label_size: float = 24.0
    label_color: str = "#1A1A1A"


class TagElement(BaseElement):
    type: Literal["tag"] = "tag"
    width: float = 190.0
    height: float = 104.0
    radius: float = 10.0
    bg_color: str = "#1C1C1E"
    hole_side: Literal["left", "right"] = "left"
    hole_color: str = "#F2F1EC"
    lines: list[TextSegment] = Field(default_factory=list)
    font: str = "Oswald-Bold"
    font_size: float = 38.0
    line_height: float = 1.05


class PictogramHighlight(BaseModel):
    indices: list[int] = Field(default_factory=list)
    color: str = "#D32F2F"
    start: float = 0.6
    stagger: float = 0.12
    duration: float = 0.35
    easing: EasingType = "ease_out_cubic"
    pop_scale: float = 1.08


class PictogramGridElement(BaseElement):
    type: Literal["pictogram_grid"] = "pictogram_grid"
    rows: int = Field(default=3, ge=1, le=20)
    cols: int = Field(default=10, ge=1, le=30)
    gap: tuple[float, float] = (18.0, 22.0)
    icon: str = "builtin:woman"
    icon_size: float = 72.0
    color: str = "#B6B3AC"
    highlight: PictogramHighlight | None = None


class RadialCardItem(BaseModel):
    icon: str | None = None
    icon_size: float = 108.0
    icon_tint: str | None = None
    bg_color: str = "#F5F4F0"
    opacity: float = 1.0
    label: str | None = None
    label_color: str = "#1A1A1A"


class RadialLayoutElement(BaseElement):
    type: Literal["radial_layout"] = "radial_layout"
    radius_orbit: float = 290.0
    start_angle: float = -90.0  # top
    card_size: float = 175.0
    card_radius: float = 30.0
    stagger: float = 0.28
    item_duration: float = 0.45
    item_easing: EasingType = "ease_out_back"
    items: list[RadialCardItem] = Field(default_factory=list)
    center_item: RadialCardItem | None = None
    center_start: float | None = None


class BadgeItem(BaseModel):
    label: str
    states: list[StateChange] = Field(default_factory=list)


class BadgeRowElement(BaseElement):
    type: Literal["badge_row"] = "badge_row"
    items: list[BadgeItem]
    gap: float = 18.0
    badge_width: float = 84.0
    badge_height: float = 84.0
    radius: float = 14.0
    bg_color: str = "#FAF9F6"
    border_color: str = "#D5D3CC"
    border_width: float = 1.5
    text_color: str = "#1A1A1A"
    font: str = "Montserrat-Bold"
    font_size: float = 28.0
    stagger: float = 0.12
    item_duration: float = 0.35
    item_easing: EasingType = "ease_out_back"


class ImageElement(BaseElement):
    type: Literal["image"] = "image"
    src: str
    width: float = 300.0
    height: float | None = None
    radius: float = 0.0


SceneElement = Annotated[
    Union[
        TextElement,
        RichTextElement,
        ShapeElement,
        SvgElement,
        CardElement,
        TagElement,
        PictogramGridElement,
        RadialLayoutElement,
        BadgeRowElement,
        ImageElement,
    ],
    Field(discriminator="type"),
]


class Scene(BaseModel):
    video: VideoConfig = Field(default_factory=VideoConfig)
    theme: ThemeConfig = Field(default_factory=ThemeConfig)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    elements: list[SceneElement] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_ids(self) -> "Scene":
        seen: set[str] = set()
        for el in self.elements:
            if el.id in seen:
                raise ValueError(f"Duplicate element id: {el.id!r}")
            seen.add(el.id)
        return self


def load_scene(path: str | Path) -> tuple[Scene, Path]:
    p = Path(path).resolve()
    raw = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        data = json.loads(raw)
    else:
        data = yaml.safe_load(raw)
    scene = Scene.model_validate(data)
    return scene, p.parent
