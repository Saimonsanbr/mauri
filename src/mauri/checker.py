"""Smart timeline keyframe picker and deterministic geometry checker for AI agents."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mauri.renderer import BBox, SceneRenderer
from mauri.schema import (
    BadgeRowElement,
    PictogramGridElement,
    RadialLayoutElement,
    Scene,
)


@dataclass
class CheckIssue:
    severity: str  # "error" | "warning"
    code: str
    timestamp: float
    elements: list[str]
    message: str


def extract_smart_timestamps(
    scene: Scene,
    count: int = 6,
    t_from: float | None = None,
    t_to: float | None = None,
) -> list[float]:
    """Select the most informative timestamps in the timeline (starts, mid-transitions, state peaks, end)."""
    dur = scene.video.duration
    lo = max(0.0, t_from if t_from is not None else 0.0)
    hi = min(dur, t_to if t_to is not None else dur)
    if hi <= lo:
        return [round(lo, 3)]

    candidates: set[float] = {lo, hi}
    for el in scene.elements:
        if el.enter is not None:
            candidates.add(el.enter.start + el.enter.duration * 0.5)
            candidates.add(el.enter.start + el.enter.duration)
        if el.exit is not None:
            candidates.add(el.exit.start)
            candidates.add(el.exit.start + el.exit.duration * 0.5)
        for st in el.states:
            candidates.add(st.at + st.duration)
        if isinstance(el, PictogramGridElement) and el.highlight is not None:
            hl = el.highlight
            n = len(hl.indices)
            if n > 0:
                candidates.add(hl.start + hl.duration * 0.5)
                candidates.add(hl.start + (n * 0.5) * hl.stagger)
                candidates.add(hl.start + (n - 1) * hl.stagger + hl.duration)
        if isinstance(el, RadialLayoutElement):
            base = el.enter.start if el.enter else 0.0
            n = len(el.items)
            if n > 0:
                candidates.add(base + el.item_duration)
                candidates.add(base + (n // 2) * el.stagger + el.item_duration)
                candidates.add(base + (n - 1) * el.stagger + el.item_duration)
            if el.center_item is not None:
                cs = el.center_start if el.center_start is not None else (base + n * el.stagger)
                candidates.add(cs + el.item_duration)
        if isinstance(el, BadgeRowElement):
            base = el.enter.start if el.enter else 0.0
            n = len(el.items)
            if n > 0:
                candidates.add(base + (n - 1) * el.stagger + el.item_duration)
            for item in el.items:
                for st in item.states:
                    candidates.add(st.at + st.duration)

    # Filter to [lo, hi] and sort
    pts = sorted(p for p in candidates if lo - 1e-6 <= p <= hi + 1e-6)
    pts = [round(max(lo, min(hi, p)), 3) for p in pts]

    # Deduplicate points that are very close
    min_gap = (hi - lo) / max(1, count * 2.5)
    filtered: list[float] = []
    for p in pts:
        if not filtered or (p - filtered[-1]) >= min_gap:
            filtered.append(p)
    if filtered[-1] != round(hi, 3):
        filtered[-1] = round(hi, 3)

    # If fewer than count, blend in evenly spaced samples
    if len(filtered) < count:
        for i in range(count):
            t_even = round(lo + (hi - lo) * (i / max(1, count - 1)), 3)
            filtered.append(t_even)
        filtered = sorted(set(filtered))

    # Downsample evenly if too many
    if len(filtered) > count:
        idxs = [round(i * (len(filtered) - 1) / (count - 1)) for i in range(count)]
        filtered = [filtered[i] for i in idxs]

    return filtered


def _boxes_overlap(a: BBox, b: BBox, pad: float = 0.0) -> bool:
    if not (a.visible and b.visible):
        return False
    return not (
        a.right - pad <= b.left
        or b.right - pad <= a.left
        or a.bottom - pad <= b.top
        or b.bottom - pad <= a.top
    )


def check_scene_geometry(
    scene: Scene,
    base_dir: str | Path = "",
    safe_margin: float = 0.04,
) -> list[CheckIssue]:
    """Deterministically inspect scene layout at smart timestamps for clipping, safe-area violations, and overlaps."""
    issues: list[CheckIssue] = []
    dur = scene.video.duration
    w, h = scene.video.width, scene.video.height
    mx, my = w * safe_margin, h * safe_margin

    # 1. Timeline sanity checks
    for el in scene.elements:
        if el.enter is not None and el.enter.start >= dur:
            issues.append(
                CheckIssue(
                    severity="error",
                    code="enter_after_duration",
                    timestamp=el.enter.start,
                    elements=[el.id],
                    message=f"Element '{el.id}' enters at {el.enter.start:.2f}s, which is >= video duration ({dur:.2f}s).",
                )
            )
        for st in el.states:
            if st.at >= dur:
                issues.append(
                    CheckIssue(
                        severity="warning",
                        code="state_after_duration",
                        timestamp=st.at,
                        elements=[el.id],
                        message=f"Element '{el.id}' has a state change at {st.at:.2f}s >= duration ({dur:.2f}s).",
                    )
                )

    # 2. Geometric checks at smart timestamps
    renderer = SceneRenderer(scene, base_dir=base_dir)
    timestamps = extract_smart_timestamps(scene, count=8)
    ignore_map = {el.id: el.ignore_overlap for el in scene.elements}

    reported_keys: set[tuple[str, tuple[str, ...]]] = set()

    for t in timestamps:
        _, bboxes = renderer.render_frame(t, debug_boxes=False, collect_bboxes=True)
        for b in bboxes:
            if not b.visible:
                continue
            # Out of canvas bounds
            if b.left < 0 or b.top < 0 or b.right > w or b.bottom > h:
                key = ("out_of_bounds", (b.element_id,))
                if key not in reported_keys:
                    reported_keys.add(key)
                    issues.append(
                        CheckIssue(
                            severity="error",
                            code="out_of_bounds",
                            timestamp=t,
                            elements=[b.element_id],
                            message=(
                                f"Element '{b.element_id}' clips outside canvas {w}x{h} at t={t:.2f}s "
                                f"(box=[{b.left:.0f}, {b.top:.0f}, {b.right:.0f}, {b.bottom:.0f}])."
                            ),
                        )
                    )
            # Safe margin warning
            elif b.left < mx or b.top < my or b.right > (w - mx) or b.bottom > (h - my):
                key = ("safe_area", (b.element_id,))
                if key not in reported_keys:
                    reported_keys.add(key)
                    issues.append(
                        CheckIssue(
                            severity="warning",
                            code="safe_area",
                            timestamp=t,
                            elements=[b.element_id],
                            message=(
                                f"Element '{b.element_id}' enters outer {int(safe_margin*100)}% safe margin at t={t:.2f}s."
                            ),
                        )
                    )

        # Pairwise overlap check
        for i in range(len(bboxes)):
            for j in range(i + 1, len(bboxes)):
                a, b = bboxes[i], bboxes[j]
                if ignore_map.get(a.element_id) or ignore_map.get(b.element_id):
                    continue
                if _boxes_overlap(a, b, pad=4.0):
                    pair = tuple(sorted([a.element_id, b.element_id]))
                    key = ("overlap", pair)
                    if key not in reported_keys:
                        reported_keys.add(key)
                        issues.append(
                            CheckIssue(
                                severity="warning",
                                code="overlap",
                                timestamp=t,
                                elements=list(pair),
                                message=f"Elements '{pair[0]}' and '{pair[1]}' overlap at t={t:.2f}s (set ignore_overlap: true if intentional).",
                            )
                        )

    return issues
