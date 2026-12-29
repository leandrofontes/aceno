from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple


THUMB_CHAIN = (1, 2, 3, 4)
INDEX_CHAIN = (5, 6, 7, 8)
MIDDLE_CHAIN = (9, 10, 11, 12)
RING_CHAIN = (13, 14, 15, 16)
PINKY_CHAIN = (17, 18, 19, 20)
FINGER_CHAINS = (THUMB_CHAIN, INDEX_CHAIN, MIDDLE_CHAIN, RING_CHAIN, PINKY_CHAIN)

FINGER_WIDTH_FACTOR = (0.095, 0.075, 0.082, 0.072, 0.060)

FINGER_TIP_TAPER = 0.55

FINGER_KNUCKLE_FACTORS = (0.96, 1.04, 0.88, 0.58)

THUMB_KNUCKLE_FACTORS = (1.12, 1.02, 0.88, 0.68)

PALM_VERTICES = (0, 17, 13, 9, 5, 1)

FINGERTIPS = (4, 8, 12, 16, 20)

PINCH_LEFT = (4, 8)
PINCH_RIGHT = (4, 12)
PINCH_DOUBLE = (8, 12)

_CLOUD_PALM_HOSTS = (0, 5, 9, 13, 17)
_CLOUD_FINGER_HOSTS = tuple(range(1, 21))
_CLOUD_PALM_FRAC = 0.50
_CLOUD_FINGER_FRAC = 0.40

_PINCH_ANCHOR = PINCH_LEFT


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    radius: float


@dataclass(frozen=True)
class Tip:
    x: float
    y: float
    core_radius: float
    halo_radius: float


@dataclass(frozen=True)
class Polygon:
    points: Tuple[Tuple[float, float], ...]
    outline_width: float


@dataclass(frozen=True)
class CloudParticle:
    host_idx: int
    offset_x: float
    offset_y: float
    phase: float
    base_alpha: float


@dataclass(frozen=True)
class HandPrimitives:
    palm: Polygon
    fingers: Tuple[Polygon, ...]
    joints: Tuple[Point, ...]
    tips: Tuple[Tip, ...]
    cursor_marker: Tuple[float, float]
    pinch_left: Tuple[float, float]
    pinch_right: Tuple[float, float]
    pinch_double: Tuple[float, float]


def _empty() -> HandPrimitives:
    return HandPrimitives(
        palm=Polygon(points=(), outline_width=0.0),
        fingers=(),
        joints=(),
        tips=(),
        cursor_marker=(0.0, 0.0),
        pinch_left=(0.0, 0.0),
        pinch_right=(0.0, 0.0),
        pinch_double=(0.0, 0.0),
    )


_cloud_cache: Dict[Tuple[int, int], Tuple[CloudParticle, ...]] = {}


def generate_particle_cloud(
    count: int = 180,
    seed: int = 42,
) -> Tuple[CloudParticle, ...]:
    if count <= 0:
        return ()
    rng = random.Random(seed)
    particles: List[CloudParticle] = []

    palm_n = int(count * _CLOUD_PALM_FRAC)
    finger_n = int(count * _CLOUD_FINGER_FRAC)
    edge_n = count - palm_n - finger_n

    for _ in range(palm_n):
        host = _CLOUD_PALM_HOSTS[rng.randint(0, len(_CLOUD_PALM_HOSTS) - 1)]
        ox = rng.gauss(0.0, 0.06)
        oy = rng.gauss(0.0, 0.07)
        phase = rng.uniform(0.0, 6.283185)
        alpha = rng.uniform(0.45, 0.95)
        particles.append(CloudParticle(host, ox, oy, phase, alpha))

    for _ in range(finger_n):
        host = _CLOUD_FINGER_HOSTS[
            rng.randint(0, len(_CLOUD_FINGER_HOSTS) - 1)
        ]
        ox = rng.gauss(0.0, 0.035)
        oy = rng.gauss(0.0, 0.035)
        phase = rng.uniform(0.0, 6.283185)
        alpha = rng.uniform(0.55, 1.0)
        particles.append(CloudParticle(host, ox, oy, phase, alpha))

    for _ in range(edge_n):
        host = rng.randint(0, 20)
        ox = rng.gauss(0.0, 0.11)
        oy = rng.gauss(0.0, 0.11)
        phase = rng.uniform(0.0, 6.283185)
        alpha = rng.uniform(0.20, 0.50)
        particles.append(CloudParticle(host, ox, oy, phase, alpha))

    return tuple(particles)


def get_particle_cloud(
    count: int = 180,
    seed: int = 42,
) -> Tuple[CloudParticle, ...]:
    key = (count, seed)
    if key not in _cloud_cache:
        _cloud_cache[key] = generate_particle_cloud(count, seed)
    return _cloud_cache[key]


def _tube_polygon(
    joints: Sequence[Tuple[float, float]],
    base_width: float,
    tip_taper: float = FINGER_TIP_TAPER,
    width_factors: Optional[Sequence[float]] = None,
) -> Tuple[Tuple[float, float], ...]:
    n = len(joints)
    if n < 2:
        return ()

    left: List[Tuple[float, float]] = []
    right: List[Tuple[float, float]] = []

    use_factors = (
        width_factors is not None and len(width_factors) == n
    )

    for i in range(n):
        x, y = joints[i]

        if i == 0:
            dx = joints[1][0] - x
            dy = joints[1][1] - y
        elif i == n - 1:
            dx = x - joints[i - 1][0]
            dy = y - joints[i - 1][1]
        else:
            fdx = joints[i + 1][0] - x
            fdy = joints[i + 1][1] - y
            bdx = x - joints[i - 1][0]
            bdy = y - joints[i - 1][1]
            dx = (fdx + bdx) / 2.0
            dy = (fdy + bdy) / 2.0

        length = (dx * dx + dy * dy) ** 0.5
        if length < 1e-6:
            length = 1.0

        px = -dy / length
        py = dx / length

        if use_factors:
            width = base_width * width_factors[i] * 0.5
        else:
            t = i / (n - 1) if n > 1 else 0.0
            width = base_width * (1.0 - t * (1.0 - tip_taper)) * 0.5

        left.append((x + px * width, y + py * width))
        right.append((x - px * width, y - py * width))

    return tuple(left) + tuple(right[::-1])


def compute_hand_primitives(
    landmarks: Sequence[Tuple[float, float, float]],
    center_x: float,
    center_y: float,
    size_px: float,
) -> HandPrimitives:
    if len(landmarks) < 21:
        return _empty()

    xs = [lm[0] for lm in landmarks]
    ys = [lm[1] for lm in landmarks]
    bbox_w = max(max(xs) - min(xs), 1e-6)
    bbox_h = max(max(ys) - min(ys), 1e-6)
    scale = size_px / max(bbox_w, bbox_h)

    pa, pb = _PINCH_ANCHOR
    anchor_x = (landmarks[pa][0] + landmarks[pb][0]) / 2.0
    anchor_y = (landmarks[pa][1] + landmarks[pb][1]) / 2.0

    screen_pts: List[Tuple[float, float, float]] = []
    for lm in landmarks:
        x = center_x + (lm[0] - anchor_x) * scale
        y = center_y + (lm[1] - anchor_y) * scale
        z = lm[2]
        screen_pts.append((x, y, z))

    pts2d = [(p[0], p[1]) for p in screen_pts]

    palm_points = tuple(pts2d[i] for i in PALM_VERTICES)
    palm_outline_w = max(2.0, size_px * 0.012)
    palm = Polygon(points=palm_points, outline_width=palm_outline_w)

    fingers: List[Polygon] = []
    for idx, (chain, w_factor) in enumerate(zip(FINGER_CHAINS, FINGER_WIDTH_FACTOR)):
        joints = [pts2d[i] for i in chain]
        base_width = size_px * w_factor
        factors = THUMB_KNUCKLE_FACTORS if idx == 0 else FINGER_KNUCKLE_FACTORS
        tube = _tube_polygon(joints, base_width, width_factors=factors)
        fingers.append(Polygon(
            points=tube,
            outline_width=max(1.5, size_px * 0.009),
        ))

    base_radius = max(2.0, size_px * 0.018)
    joints_list: List[Point] = []
    for x, y, z in screen_pts:
        depth = 1.0 - max(-0.3, min(0.3, z)) * 0.6
        depth = max(0.75, min(1.25, depth))
        joints_list.append(Point(x=x, y=y, radius=base_radius * depth))

    tip_core_r = base_radius * 2.0
    tip_halo_r = base_radius * 4.5
    tips_list: List[Tip] = []
    for idx in FINGERTIPS:
        x, y, z = screen_pts[idx]
        depth = 1.0 - max(-0.3, min(0.3, z)) * 0.6
        depth = max(0.75, min(1.25, depth))
        tips_list.append(Tip(
            x=x, y=y,
            core_radius=tip_core_r * depth,
            halo_radius=tip_halo_r * depth,
        ))

    cursor_marker = (center_x, center_y)

    def midpoint(a, b):
        return (
            (screen_pts[a][0] + screen_pts[b][0]) / 2.0,
            (screen_pts[a][1] + screen_pts[b][1]) / 2.0,
        )

    pinch_left = midpoint(*PINCH_LEFT)
    pinch_right = midpoint(*PINCH_RIGHT)
    pinch_double = midpoint(*PINCH_DOUBLE)

    return HandPrimitives(
        palm=palm,
        fingers=tuple(fingers),
        joints=tuple(joints_list),
        tips=tuple(tips_list),
        cursor_marker=cursor_marker,
        pinch_left=pinch_left,
        pinch_right=pinch_right,
        pinch_double=pinch_double,
    )
