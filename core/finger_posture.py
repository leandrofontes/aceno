from __future__ import annotations

from typing import Sequence, Tuple


FINGER_CHAIN_THUMB:  Tuple[int, int, int, int] = (1, 2, 3, 4)
FINGER_CHAIN_INDEX:  Tuple[int, int, int, int] = (5, 6, 7, 8)
FINGER_CHAIN_MIDDLE: Tuple[int, int, int, int] = (9, 10, 11, 12)
FINGER_CHAIN_RING:   Tuple[int, int, int, int] = (13, 14, 15, 16)
FINGER_CHAIN_PINKY:  Tuple[int, int, int, int] = (17, 18, 19, 20)


def _dist(p1, p2) -> float:
    dx = p1[0] - p2[0]
    dy = p1[1] - p2[1]
    return (dx * dx + dy * dy) ** 0.5


def finger_extension(
    landmarks: Sequence[Tuple[float, float, float]],
    chain: Tuple[int, int, int, int],
) -> float:
    mcp, pip, dip, tip = chain
    p_mcp = landmarks[mcp]
    p_pip = landmarks[pip]
    p_dip = landmarks[dip]
    p_tip = landmarks[tip]

    segment_sum = _dist(p_mcp, p_pip) + _dist(p_pip, p_dip) + _dist(p_dip, p_tip)
    if segment_sum <= 1e-9:
        return 0.0

    direct = _dist(p_mcp, p_tip)
    ratio = direct / segment_sum
    return 0.0 if ratio < 0.0 else (1.0 if ratio > 1.0 else ratio)


def thumb_extension(
    landmarks: Sequence[Tuple[float, float, float]],
) -> float:
    return finger_extension(landmarks, FINGER_CHAIN_THUMB)
