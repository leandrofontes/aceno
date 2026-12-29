from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, List, Optional, Sequence, Tuple


_ANATOMY_WEIGHTS: Tuple[float, ...] = (
    0.55,
    0.25, 0.30, 0.35, 0.55,
    1.00, 0.55, 0.45, 0.70,
    1.00, 0.60, 0.50, 0.70,
    0.95, 0.55, 0.45, 0.65,
    0.85, 0.45, 0.40, 0.55,
)
_ANATOMY_SUM_MAX: float = sum(_ANATOMY_WEIGHTS)


@dataclass
class _LandmarkHistory:
    xs: Deque[float] = field(default_factory=lambda: deque(maxlen=8))
    ys: Deque[float] = field(default_factory=lambda: deque(maxlen=8))


@dataclass(frozen=True)
class AnchorResult:
    x: float
    y: float
    confidence: float
    used_landmarks: int


class RobustHandAnchor:
    _EDGE_MARGIN: float = 0.06
    _EDGE_MARGIN_BOTTOM: float = 0.02
    _STAB_WINDOW: int = 8
    _STAB_SCALE: float = 220.0
    _HYSTERESIS_BLEND: float = 0.35
    _CONFIDENCE_DROP_RATIO: float = 0.5
    _CONFIDENCE_FLOOR: float = 0.40
    _RESET_AFTER_LOST_FRAMES: int = 8

    _EDGE_EXTRAPOLATION_ENABLED: bool = True
    _EDGE_VELOCITY_GAIN: float = 2.2
    _EDGE_PROXIMITY: float = 0.30
    _EDGE_CRITICAL_PROXIMITY: float = 0.08
    _EDGE_CRITICAL_GAIN: float = 1.0
    _EDGE_CRITICAL_GAIN_DOWN: float = 1.4
    _EDGE_GAIN_SCALE: float = 0.25

    _SHAPE_VOTING: bool = True
    _OFFSET_ALPHA: float = 0.5

    def __init__(
        self,
        *,
        edge_margin: Optional[float] = None,
        stability_window: Optional[int] = None,
        hysteresis_blend: Optional[float] = None,
    ) -> None:
        self._edge_margin = (
            float(edge_margin) if edge_margin is not None else self._EDGE_MARGIN
        )
        self._stab_window = (
            int(stability_window) if stability_window is not None
            else self._STAB_WINDOW
        )
        self._hyst_alpha = (
            float(hysteresis_blend) if hysteresis_blend is not None
            else self._HYSTERESIS_BLEND
        )

        self._histories: Optional[List[_LandmarkHistory]] = None
        self._last_anchor: Optional[Tuple[float, float]] = None
        self._last_confidence: float = 0.0
        self._lost_frames: int = 0
        self._last_velocity: Tuple[float, float] = (0.0, 0.0)
        self._offsets: Optional[List[Optional[Tuple[float, float]]]] = None

    def compute(
        self,
        landmarks: Optional[Sequence[Tuple[float, float, float]]],
    ) -> AnchorResult:
        if landmarks is None or len(landmarks) < 21:
            self._lost_frames += 1
            if self._lost_frames >= self._RESET_AFTER_LOST_FRAMES:
                self.reset()
                return AnchorResult(0.5, 0.5, 0.0, 0)
            if self._last_anchor is not None:
                lx, ly = self._last_anchor
                return AnchorResult(lx, ly, 0.0, 0)
            return AnchorResult(0.5, 0.5, 0.0, 0)

        self._lost_frames = 0

        n = len(landmarks)
        if self._histories is None or len(self._histories) != n:
            self._histories = [_LandmarkHistory() for _ in range(n)]

        margin = self._edge_margin
        sum_wx = 0.0
        sum_wy = 0.0
        sum_w = 0.0
        used = 0
        offsets = self._offsets if self._SHAPE_VOTING else None
        if offsets is not None and len(offsets) != n:
            offsets = self._offsets = None
        vote_wx = 0.0
        vote_wy = 0.0
        vote_w = 0.0
        inside: List[int] = []

        for i in range(n):
            lm = landmarks[i]
            x = float(lm[0])
            y = float(lm[1])

            hist = self._histories[i]
            hist.xs.append(x)
            hist.ys.append(y)

            w_anat = _ANATOMY_WEIGHTS[i] if i < len(_ANATOMY_WEIGHTS) else 0.4

            edge_factor = _edge_factor(
                x, y, margin, bottom_margin=self._EDGE_MARGIN_BOTTOM,
            )
            if edge_factor <= 0.0:
                continue

            stab_factor = _stability_factor(
                hist.xs, hist.ys, scale=self._STAB_SCALE,
            )

            w = w_anat * edge_factor * stab_factor
            if w <= 1e-6:
                continue

            sum_wx += w * x
            sum_wy += w * y
            sum_w += w
            used += 1
            if edge_factor >= 1.0:
                inside.append(i)
            if offsets is not None:
                off = offsets[i]
                if off is not None:
                    vote_wx += w * (x - off[0])
                    vote_wy += w * (y - off[1])
                    vote_w += w

        if sum_w <= 1e-6:
            if self._last_anchor is not None:
                lx, ly = self._last_anchor
                return AnchorResult(lx, ly, 0.0, 0)
            return AnchorResult(0.5, 0.5, 0.0, 0)

        if vote_w >= 0.5 * sum_w:
            ax = vote_wx / vote_w
            ay = vote_wy / vote_w
        else:
            ax = sum_wx / sum_w
            ay = sum_wy / sum_w
        if self._SHAPE_VOTING:
            self._learn_offsets(landmarks, inside, ax, ay)

        confidence = min(1.0, sum_w / max(1e-6, _ANATOMY_SUM_MAX * 0.4))

        if (
            self._last_anchor is not None
            and confidence < self._last_confidence * self._CONFIDENCE_DROP_RATIO
            and confidence < self._CONFIDENCE_FLOOR
        ):
            lx, ly = self._last_anchor
            a = self._hyst_alpha
            ax = a * ax + (1.0 - a) * lx
            ay = a * ay + (1.0 - a) * ly

        if self._EDGE_EXTRAPOLATION_ENABLED and self._last_anchor is not None:
            edge_dx = min(ax, 1.0 - ax)
            edge_dy = min(ay, 1.0 - ay)
            in_critical = (
                edge_dx < self._EDGE_CRITICAL_PROXIMITY
                or edge_dy < self._EDGE_CRITICAL_PROXIMITY
            )
            in_normal = (
                edge_dx < self._EDGE_PROXIMITY
                or edge_dy < self._EDGE_PROXIMITY
            )
            should_extrapolate = in_critical or (in_normal and confidence < 0.7)
            if should_extrapolate:
                vx, vy = self._last_velocity
                going_to_edge_x = (vx < 0 and ax < 0.5) or (vx > 0 and ax > 0.5)
                going_to_edge_y = (vy < 0 and ay < 0.5) or (vy > 0 and ay > 0.5)
                k = self._EDGE_GAIN_SCALE
                if in_critical:
                    gain_x = self._EDGE_CRITICAL_GAIN * k
                    gain_y = k * (
                        self._EDGE_CRITICAL_GAIN_DOWN if vy > 0
                        else self._EDGE_CRITICAL_GAIN
                    )
                else:
                    gain_x = gain_y = (
                        self._EDGE_VELOCITY_GAIN * (1.0 - confidence) * k
                    )
                if going_to_edge_x:
                    ax += vx * gain_x
                if going_to_edge_y:
                    ay += vy * gain_y
                ax = 0.0 if ax < 0.0 else (1.0 if ax > 1.0 else ax)
                ay = 0.0 if ay < 0.0 else (1.0 if ay > 1.0 else ay)

        if self._last_anchor is not None:
            lx, ly = self._last_anchor
            new_vx = ax - lx
            new_vy = ay - ly
            self._last_velocity = (
                0.6 * self._last_velocity[0] + 0.4 * new_vx,
                0.6 * self._last_velocity[1] + 0.4 * new_vy,
            )

        self._last_anchor = (ax, ay)
        self._last_confidence = confidence
        return AnchorResult(ax, ay, confidence, used)

    def reset(self) -> None:
        self._histories = None
        self._last_anchor = None
        self._last_confidence = 0.0
        self._lost_frames = 0
        self._last_velocity = (0.0, 0.0)
        self._offsets = None

    def _learn_offsets(
        self,
        landmarks: Sequence[Tuple[float, float, float]],
        inside: List[int],
        ax: float,
        ay: float,
    ) -> None:
        n = len(landmarks)
        if self._offsets is None:
            self._offsets = [None] * n
        offsets = self._offsets
        a = self._OFFSET_ALPHA
        for i in inside:
            dx = float(landmarks[i][0]) - ax
            dy = float(landmarks[i][1]) - ay
            prev = offsets[i]
            if prev is None:
                offsets[i] = (dx, dy)
            else:
                offsets[i] = (prev[0] + a * (dx - prev[0]), prev[1] + a * (dy - prev[1]))
        sw = mx = my = 0.0
        for i, off in enumerate(offsets):
            if off is not None:
                wa = _ANATOMY_WEIGHTS[i] if i < len(_ANATOMY_WEIGHTS) else 0.4
                sw += wa
                mx += wa * off[0]
                my += wa * off[1]
        if sw > 0.0 and len(inside) == n:
            mx /= sw
            my /= sw
            for i, off in enumerate(offsets):
                if off is not None:
                    offsets[i] = (off[0] - mx, off[1] - my)


def _edge_factor(
    x: float,
    y: float,
    margin: float,
    bottom_margin: Optional[float] = None,
) -> float:
    if margin <= 0.0:
        return 1.0
    bm = bottom_margin if bottom_margin is not None else margin
    fx = min(x, 1.0 - x) / margin
    fy = min(y / margin, (1.0 - y) / max(bm, 1e-6))
    fx = 0.0 if fx < 0.0 else (1.0 if fx > 1.0 else fx)
    fy = 0.0 if fy < 0.0 else (1.0 if fy > 1.0 else fy)
    return fx * fy


def _stability_factor(
    xs: Deque[float],
    ys: Deque[float],
    *,
    scale: float,
) -> float:
    n = len(xs)
    if n < 2:
        return 1.0
    mx = sum(xs) / n
    my = sum(ys) / n
    ssd = 0.0
    for hx, hy in zip(xs, ys):
        dx = hx - mx
        dy = hy - my
        ssd += dx * dx + dy * dy
    var = ssd / n
    return 1.0 / (1.0 + scale * var)
