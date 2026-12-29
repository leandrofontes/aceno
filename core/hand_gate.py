from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .hand_tracker import HandLandmarks
from .hand_tracker import palm_point as _palm
from .hand_tracker import palm_size as _size

Box = Tuple[float, float, float, float]


def _bbox(hand: HandLandmarks) -> Box:
    xs = [p[0] for p in hand.landmarks]
    ys = [p[1] for p in hand.landmarks]
    return min(xs), min(ys), max(xs), max(ys)


def _inside_fraction(inner: Box, outer: Box) -> float:
    w = min(inner[2], outer[2]) - max(inner[0], outer[0])
    h = min(inner[3], outer[3]) - max(inner[1], outer[1])
    if w <= 0.0 or h <= 0.0:
        return 0.0
    area = max(1e-9, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return w * h / area


@dataclass
class _Track:
    pos: Tuple[float, float]
    frames: int = 1
    missed: int = 0
    first_t: float = 0.0
    seen_t: float = 0.0
    confirmed: bool = False
    seen: bool = True


class HandGate:
    _DUPLICATE_DIST = 0.6
    _NESTED_FRACTION = 0.6
    _MAX_JUMP = 2.5
    _MAX_MISSED = 5

    def __init__(
        self,
        confirm_frames: int = 3,
        *,
        confirm_seconds: float = 0.0,
        memory_seconds: float = 0.0,
    ) -> None:
        self.confirm_frames = max(1, int(confirm_frames))
        self.confirm_seconds = max(0.0, float(confirm_seconds))
        self.memory_seconds = max(0.0, float(memory_seconds))
        self._tracks: List[_Track] = []

    def reset(self) -> None:
        self._tracks = []

    def filter(
        self, hands: Sequence[HandLandmarks], now: float = 0.0,
    ) -> List[HandLandmarks]:
        return self._confirmed(self._drop_repeated(hands), now)

    def _is_confirmed(self, track: _Track, now: float) -> bool:
        if self.confirm_seconds > 0.0:
            track.confirmed |= now - track.first_t >= self.confirm_seconds
            return track.confirmed
        return track.frames >= self.confirm_frames

    def _is_forgotten(self, track: _Track, now: float) -> bool:
        if self.confirm_seconds > 0.0:
            return now - track.seen_t > self.memory_seconds
        return track.missed > self._MAX_MISSED

    def _drop_repeated(self, hands: Sequence[HandLandmarks]) -> List[HandLandmarks]:
        if len(hands) < 2:
            return list(hands)
        ordered = sorted(hands, key=lambda h: (-round(_size(h), 3), -h.score))
        kept: List[HandLandmarks] = []
        for hand in ordered:
            if not any(self._repeats(hand, other) for other in kept):
                kept.append(hand)
        return [h for h in hands if any(h is k for k in kept)]

    def _repeats(self, a: HandLandmarks, b: HandLandmarks) -> bool:
        pa, pb = _palm(a), _palm(b)
        limit = self._DUPLICATE_DIST * max(_size(a), _size(b))
        if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= limit:
            return True
        small, big = (a, b) if _size(a) <= _size(b) else (b, a)
        return _inside_fraction(_bbox(small), _bbox(big)) >= self._NESTED_FRACTION

    def _confirmed(
        self, hands: List[HandLandmarks], now: float,
    ) -> List[HandLandmarks]:
        for existing in self._tracks:
            existing.seen = False
        out = []
        for hand in hands:
            track = self._match(hand)
            if track is None:
                track = _Track(pos=_palm(hand), first_t=now)
                self._tracks.append(track)
            else:
                if track.missed and not track.confirmed:
                    track.first_t = now
                track.pos = _palm(hand)
                track.frames += 1
                track.missed = 0
                track.seen = True
            track.seen_t = now
            if self._is_confirmed(track, now):
                out.append(hand)
        for existing in self._tracks:
            if not existing.seen:
                existing.missed += 1
        self._tracks = [t for t in self._tracks if not self._is_forgotten(t, now)]
        return out

    def _match(self, hand: HandLandmarks) -> Optional[_Track]:
        pos = _palm(hand)
        limit = self._MAX_JUMP * _size(hand)
        best, best_d = None, math.inf
        for track in self._tracks:
            if track.seen:
                continue
            d = math.hypot(pos[0] - track.pos[0], pos[1] - track.pos[1])
            if d <= limit and d < best_d:
                best, best_d = track, d
        return best
