from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from .smoothing import OneEuroSmoother3D

N_LANDMARKS = 21
LM_WRIST = 0
LM_THUMB_TIP = 4
LM_INDEX_MCP = 5
LM_INDEX_TIP = 8
LM_MIDDLE_MCP = 9
LM_PINKY_MCP = 17
PALM_IDX = (0, 5, 9, 13, 17)

HAND_LENGTH_PALMS = 1.9

_PALM_SEGMENTS: Tuple[Tuple[int, int, float], ...] = (
    (LM_WRIST, LM_INDEX_MCP, 0.95),
    (LM_WRIST, LM_MIDDLE_MCP, 1.00),
    (LM_WRIST, LM_PINKY_MCP, 0.85),
    (LM_INDEX_MCP, LM_PINKY_MCP, 0.70),
)

_PINCH_CLOSED = 0.12
_PINCH_OPEN = 0.45


@dataclass(frozen=True)
class PosedHand:
    points: np.ndarray
    palm_px: float
    pinch: float

    @property
    def pinch_point(self) -> Tuple[float, float]:
        a = self.points[LM_THUMB_TIP]
        b = self.points[LM_INDEX_TIP]
        return float((a[0] + b[0]) * 0.5), float((a[1] + b[1]) * 0.5)


def _ema_alpha(dt: float, tau: float) -> float:
    if tau <= 0.0:
        return 1.0
    return 1.0 - math.exp(-max(0.0, dt) / tau)


class HandPoseSlots:
    def __init__(self, hand_size_px: float, frame_aspect: float) -> None:
        self._hand_size_px = hand_size_px
        self._frame_aspect = frame_aspect
        self._solvers: List[HandPoseSolver] = []
        self.posed: List[Optional[PosedHand]] = []
        self.versions: List[int] = []
        self._grow(1)

    def _grow(self, count: int) -> None:
        while len(self._solvers) < count:
            self._solvers.append(HandPoseSolver(
                hand_size_px=self._hand_size_px, frame_aspect=self._frame_aspect,
            ))
            self.posed.append(None)
            self.versions.append(0)

    def update(self, poses: Sequence[Optional[Tuple]]) -> None:
        self._grow(len(poses))
        for i, solver in enumerate(self._solvers):
            pose = poses[i] if i < len(poses) else None
            self.posed[i] = None if pose is None else solver.solve(*pose)
            if self.posed[i] is None:
                solver.reset()
            else:
                self.versions[i] += 1

    def clear(self) -> None:
        self.update(())

    def set_frame_aspect(self, aspect: float) -> None:
        self._frame_aspect = aspect
        for solver in self._solvers:
            solver.set_frame_aspect(aspect)

    @property
    def any_visible(self) -> bool:
        return any(p is not None for p in self.posed)


class HandPoseSolver:
    def __init__(
        self,
        *,
        hand_size_px: float = 180.0,
        frame_aspect: float = 16.0 / 9.0,
        min_cutoff: float = 0.8,
        beta: float = 30.0,
        z_min_cutoff: float = 0.8,
        scale_tau_s: float = 0.4,
        offset_tau_s: float = 0.5,
    ) -> None:
        self.hand_size_px = float(hand_size_px)
        self.frame_aspect = max(0.1, float(frame_aspect))
        self._min_cutoff = float(min_cutoff)
        self._beta = float(beta)
        self._z_min_cutoff = float(z_min_cutoff)
        self._scale_tau = float(scale_tau_s)
        self._offset_tau = float(offset_tau_s)
        self._filters: Optional[List[OneEuroSmoother3D]] = None
        self._palm_len: Optional[float] = None
        self._offset: Optional[np.ndarray] = None
        self._last_t: Optional[float] = None

    def set_frame_aspect(self, aspect: float) -> None:
        aspect = max(0.1, float(aspect))
        if abs(aspect - self.frame_aspect) > 1e-6:
            self.frame_aspect = aspect
            self.reset()

    def reset(self) -> None:
        self._filters = None
        self._palm_len = None
        self._offset = None
        self._last_t = None

    def solve(
        self,
        landmarks: Optional[Sequence[Sequence[float]]],
        cursor_x: float,
        cursor_y: float,
        now: Optional[float] = None,
    ) -> Optional[PosedHand]:
        if landmarks is None or len(landmarks) < N_LANDMARKS:
            self.reset()
            return None
        t = time.perf_counter() if now is None else float(now)
        dt = 0.0 if self._last_t is None else t - self._last_t
        self._last_t = t

        iso = self._smoothed_iso(landmarks, t)

        palm_len = self._estimate_palm_length(iso)
        if self._palm_len is None:
            self._palm_len = palm_len
        else:
            self._palm_len += _ema_alpha(dt, self._scale_tau) * (palm_len - self._palm_len)
        palm = max(1e-6, self._palm_len)
        scale = self.hand_size_px / (HAND_LENGTH_PALMS * palm)

        center = iso[list(PALM_IDX), :2].mean(axis=0)
        pinch_mid = (iso[LM_THUMB_TIP, :2] + iso[LM_INDEX_TIP, :2]) * 0.5
        offset = pinch_mid - center
        if self._offset is None:
            self._offset = offset
        else:
            self._offset = self._offset + _ema_alpha(dt, self._offset_tau) * (offset - self._offset)

        pts = np.empty((N_LANDMARKS, 3), dtype=np.float32)
        pts[:, 0] = cursor_x + (iso[:, 0] - center[0] - self._offset[0]) * scale
        pts[:, 1] = cursor_y + (iso[:, 1] - center[1] - self._offset[1]) * scale
        pts[:, 2] = (iso[:, 2] - iso[LM_WRIST, 2]) * scale

        d = float(np.linalg.norm(iso[LM_THUMB_TIP] - iso[LM_INDEX_TIP])) / palm
        pinch = 1.0 - min(1.0, max(0.0, (d - _PINCH_CLOSED) / (_PINCH_OPEN - _PINCH_CLOSED)))

        return PosedHand(points=pts, palm_px=palm * scale, pinch=pinch)

    def _smoothed_iso(self, landmarks: Sequence[Sequence[float]], t: float) -> np.ndarray:
        if self._filters is None:
            self._filters = [
                OneEuroSmoother3D(
                    freq=30.0,
                    min_cutoff=self._min_cutoff,
                    beta=self._beta,
                    d_cutoff=1.0,
                    z_min_cutoff=self._z_min_cutoff,
                )
                for _ in range(N_LANDMARKS)
            ]
        a = self.frame_aspect
        out = np.empty((N_LANDMARKS, 3), dtype=np.float64)
        for i in range(N_LANDMARKS):
            lm = landmarks[i]
            z = float(lm[2]) if len(lm) > 2 else 0.0
            out[i] = self._filters[i](float(lm[0]) * a, float(lm[1]), z * a, t)
        return out

    @staticmethod
    def _estimate_palm_length(iso: np.ndarray) -> float:
        total = 0.0
        for a, b, ratio in _PALM_SEGMENTS:
            total += float(np.linalg.norm(iso[a] - iso[b])) / ratio
        return total / len(_PALM_SEGMENTS)
