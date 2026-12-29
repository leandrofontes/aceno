from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Optional, Tuple


KIND_CLICK = "click"
KIND_RIGHT_CLICK = "right"
KIND_DOUBLE_CLICK = "double"
KIND_DRAG_START = "drag_start"
KIND_DRAG_END = "drag_end"


@dataclass(frozen=True)
class BurstSnapshot:
    x: float
    y: float
    radius: float
    alpha: float
    width: float
    color_kind: str
    secondary_radius: float = 0.0
    secondary_alpha: float = 0.0


@dataclass
class _Burst:
    x: float
    y: float
    kind: str
    born_at: float
    duration: float
    max_radius: float

    def alive(self, now: float) -> bool:
        return now - self.born_at < self.duration

    def progress(self, now: float) -> float:
        return max(0.0, min(1.0, (now - self.born_at) / self.duration))

    def snapshot(self, now: float) -> BurstSnapshot:
        p = self.progress(now)

        if self.kind in (KIND_RIGHT_CLICK,):
            color = "cyan"
        else:
            color = "red"

        if self.kind == KIND_DRAG_END:
            radius = self.max_radius * (1.0 - p)
            alpha = 1.0 - p
            return BurstSnapshot(
                x=self.x, y=self.y,
                radius=radius, alpha=alpha,
                width=3.0,
                color_kind=color,
            )

        if self.kind == KIND_DRAG_START:
            if p < 0.4:
                grow = p / 0.4
                radius = self.max_radius * grow
                alpha = grow
            else:
                radius = self.max_radius
                alpha = 0.7 + 0.3 * ((p - 0.4) * 6) % 1.0
            return BurstSnapshot(
                x=self.x, y=self.y,
                radius=radius, alpha=alpha,
                width=4.0,
                color_kind=color,
            )

        eased = 1.0 - (1.0 - p) ** 3
        radius = self.max_radius * eased
        alpha = 1.0 - p

        secondary_radius = 0.0
        secondary_alpha = 0.0
        if self.kind == KIND_DOUBLE_CLICK:
            p2 = max(0.0, (p - 0.35) / 0.65) if p >= 0.35 else 0.0
            if p2 > 0.0:
                eased2 = 1.0 - (1.0 - p2) ** 3
                secondary_radius = self.max_radius * 0.9 * eased2
                secondary_alpha = 1.0 - p2

        return BurstSnapshot(
            x=self.x, y=self.y,
            radius=radius, alpha=alpha,
            width=3.0,
            color_kind=color,
            secondary_radius=secondary_radius,
            secondary_alpha=secondary_alpha,
        )


_DEFAULT_DURATION = {
    KIND_CLICK: 0.45,
    KIND_RIGHT_CLICK: 0.45,
    KIND_DOUBLE_CLICK: 0.65,
    KIND_DRAG_START: 0.55,
    KIND_DRAG_END: 0.35,
}

_DEFAULT_MAX_RADIUS = {
    KIND_CLICK: 70.0,
    KIND_RIGHT_CLICK: 70.0,
    KIND_DOUBLE_CLICK: 85.0,
    KIND_DRAG_START: 90.0,
    KIND_DRAG_END: 60.0,
}


class BurstManager:
    def __init__(self) -> None:
        self._bursts: List[_Burst] = []

    def fire(
        self,
        x: float,
        y: float,
        kind: str = KIND_CLICK,
        duration: Optional[float] = None,
        max_radius: Optional[float] = None,
    ) -> None:
        if duration is None:
            duration = _DEFAULT_DURATION.get(kind, 0.4)
        if max_radius is None:
            max_radius = _DEFAULT_MAX_RADIUS.get(kind, 70.0)
        now = time.perf_counter()
        self._bursts.append(_Burst(
            x=x, y=y, kind=kind,
            born_at=now,
            duration=duration,
            max_radius=max_radius,
        ))

    def cleanup(self, now: Optional[float] = None) -> int:
        if now is None:
            now = time.perf_counter()
        before = len(self._bursts)
        self._bursts = [b for b in self._bursts if b.alive(now)]
        return before - len(self._bursts)

    def snapshots(self, now: Optional[float] = None) -> Tuple[BurstSnapshot, ...]:
        if now is None:
            now = time.perf_counter()
        return tuple(b.snapshot(now) for b in self._bursts if b.alive(now))

    def count(self) -> int:
        return len(self._bursts)

    def clear(self) -> None:
        self._bursts.clear()
