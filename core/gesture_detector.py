from __future__ import annotations

import logging
import math
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Deque, List, Optional, Tuple

from .finger_posture import (
    FINGER_CHAIN_INDEX,
    FINGER_CHAIN_MIDDLE,
    FINGER_CHAIN_PINKY,
    FINGER_CHAIN_RING,
    finger_extension,
)
from .hand_anchor import RobustHandAnchor
from .hand_tracker import HandLandmarks


logger = logging.getLogger(__name__)


LM_WRIST = 0
LM_THUMB_TIP = 4
LM_INDEX_TIP = 8
LM_MIDDLE_TIP = 12
LM_MIDDLE_MCP = 9

LM_PINCH_MIDPOINT = -1

LM_ROBUST_HAND = -2


class Gesture(Enum):
    NONE = "none"
    MOVE = "move"
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    DRAG_START = "drag_start"
    DRAG_END = "drag_end"
    PAUSE = "pause"


class HandShape(Enum):
    UNKNOWN = "unknown"
    OPEN_HAND = "open_hand"
    PINCH = "pinch"
    PINCH_MIDDLE = "pinch_middle"
    PEACE = "peace"
    FIST = "fist"
    OTHER = "other"


@dataclass
class GestureEvent:
    gesture: Gesture
    position: Optional[Tuple[float, float]] = None
    timestamp: float = field(default_factory=time.perf_counter)


def _distance_2d(p1, p2) -> float:
    dx = p1[0] - p2[0]
    dy = p1[1] - p2[1]
    return math.sqrt(dx * dx + dy * dy)


_PINCH_Z_WEIGHT: float = 1.0


def _pinch_distance(p1, p2, z_weight: float = _PINCH_Z_WEIGHT) -> float:
    dx = p1[0] - p2[0]
    dy = p1[1] - p2[1]
    dz = (p1[2] - p2[2]) * z_weight
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def with_aspect(hand: HandLandmarks, aspect: float) -> HandLandmarks:
    if aspect == 1.0:
        return hand
    return HandLandmarks(
        landmarks=tuple((x * aspect, y, z) for x, y, z in hand.landmarks),
        handedness=hand.handedness,
        score=hand.score,
    )


def compute_hand_size(hand: HandLandmarks) -> float:
    lm = hand.landmarks
    return _distance_2d(lm[LM_WRIST], lm[LM_MIDDLE_MCP])


def get_anchor_position(
    hand: HandLandmarks,
    anchor_landmark: int = LM_MIDDLE_MCP,
    *,
    robust_anchor: "Optional[RobustHandAnchor]" = None,
):
    if anchor_landmark == LM_ROBUST_HAND:
        if robust_anchor is not None:
            res = robust_anchor.compute(hand.landmarks)
            return (res.x, res.y)
        anchor_landmark = LM_PINCH_MIDPOINT

    if anchor_landmark == LM_PINCH_MIDPOINT:
        lm_t = hand.landmarks[LM_THUMB_TIP]
        lm_i = hand.landmarks[LM_INDEX_TIP]
        return ((lm_t[0] + lm_i[0]) * 0.5, (lm_t[1] + lm_i[1]) * 0.5)
    lm = hand.landmarks[anchor_landmark]
    return (lm[0], lm[1])


def compute_dpi_multiplier(hand_size, reference_size, min_mult, max_mult, enabled=True):
    if not enabled or reference_size <= 0:
        return 1.0
    ratio = hand_size / reference_size
    if ratio >= 1.0:
        t = min(1.0, (ratio - 1.0) / 0.5)
        return 1.0 + (max_mult - 1.0) * t
    else:
        t = max(0.0, (ratio - 0.5) / 0.5)
        return min_mult + (1.0 - min_mult) * t


def apply_dpi_to_position(pos, dpi_mult, center=(0.5, 0.5)):
    if dpi_mult == 1.0:
        return pos
    dx = (pos[0] - center[0]) * dpi_mult
    dy = (pos[1] - center[1]) * dpi_mult
    return (
        max(0.0, min(1.0, center[0] + dx)),
        max(0.0, min(1.0, center[1] + dy)),
    )


def _fingers_open_enough(lm, chains, minimum: float) -> bool:
    if minimum <= 0.0:
        return True
    total = sum(finger_extension(lm, chain) for chain in chains)
    return total / len(chains) >= minimum


def classify_shape(
    hand: HandLandmarks,
    pinch_threshold: float,
    pinch_middle_threshold: float = 0.0,
    pinch_middle_index_guard: float = 0.0,
    *,
    pinch_middle_index_extension_min: float = 0.88,
    pinch_middle_middle_extension_max: float = 0.92,
    pinch_open_fingers_min: float = 0.0,
    pinch_middle_open_fingers_min: Optional[float] = None,
) -> HandShape:
    lm = hand.landmarks
    dist_thumb_index = _pinch_distance(lm[LM_THUMB_TIP], lm[LM_INDEX_TIP])

    if pinch_middle_threshold > 0:
        dist_thumb_middle = _pinch_distance(lm[LM_THUMB_TIP], lm[LM_MIDDLE_TIP])
        if dist_thumb_middle < pinch_middle_threshold:
            index_ext = finger_extension(lm, FINGER_CHAIN_INDEX)
            middle_ext = finger_extension(lm, FINGER_CHAIN_MIDDLE)
            posture_intentional = (
                index_ext >= pinch_middle_index_extension_min
                and middle_ext <= pinch_middle_middle_extension_max
                and _fingers_open_enough(
                    lm, (FINGER_CHAIN_RING, FINGER_CHAIN_PINKY),
                    (pinch_open_fingers_min if pinch_middle_open_fingers_min is None
                     else pinch_middle_open_fingers_min),
                )
            )

            if posture_intentional:
                middle_clearly_closer = (
                    dist_thumb_middle < dist_thumb_index * 0.55
                )
                if (
                    dist_thumb_index > pinch_middle_index_guard
                    or middle_clearly_closer
                ):
                    return HandShape.PINCH_MIDDLE

    if dist_thumb_index < pinch_threshold and _fingers_open_enough(
        lm, (FINGER_CHAIN_MIDDLE, FINGER_CHAIN_RING, FINGER_CHAIN_PINKY),
        pinch_open_fingers_min,
    ):
        return HandShape.PINCH

    fingers = hand.fingers_up()
    _thumb, index, middle, ring, pinky = fingers

    if not index and not middle and not ring and not pinky:
        return HandShape.FIST

    if index and middle and ring and pinky:
        return HandShape.OPEN_HAND

    if index and middle and not ring and not pinky:
        return HandShape.PEACE

    return HandShape.OTHER


def apply_velocity_curve_smooth(
    delta: Tuple[float, float],
    velocity: float,
    tremor_threshold: float,
    precision_zone: float,
    fast_threshold: float,
    slow_factor: float,
    fast_factor: float,
) -> Tuple[float, float]:
    if velocity < tremor_threshold:
        return (0.0, 0.0)

    factor: float

    if velocity < precision_zone:
        t = (velocity - tremor_threshold) / max(1e-9, precision_zone - tremor_threshold)
        s = 3 * t * t - 2 * t * t * t
        factor = slow_factor + (1.0 - slow_factor) * s

    elif velocity < fast_threshold:
        factor = 1.0

    else:
        upper = fast_threshold * 2.0
        t = min(1.0, (velocity - fast_threshold) / max(1e-9, upper - fast_threshold))
        s = 3 * t * t - 2 * t * t * t
        factor = 1.0 + (fast_factor - 1.0) * s

    return (delta[0] * factor, delta[1] * factor)


class GestureDetector:
    def __init__(
        self,
        anchor_landmark: int = LM_MIDDLE_MCP,
        pinch_threshold: float = 0.075,
        pinch_threshold_floor: float = 0.045,
        pinch_middle_threshold: float = 0.075,
        pinch_middle_index_guard: float = 0.110,
        pinch_min_hold_seconds: float = 0.015,
        pinch_adaptive: bool = True,
        dpi_adaptive_enabled: bool = True,
        hand_size_reference: float = 0.22,
        dpi_min: float = 0.7,
        dpi_max: float = 1.4,
        dpi_fixed: float = 0.85,
        drag_hold_seconds: float = 3.0,
        click_cooldown: float = 0.25,
        double_click_cooldown: float = 2.5,
        double_click_window: float = 0.35,
        debounce_frames: int = 2,
        exit_frames: int = 3,
        position_hold_frames: int = 3,
        aim_assist_enabled: bool = True,
        aim_assist_slowdown_factor: float = 0.40,
        aim_assist_trigger_shapes: Tuple[str, ...] = ("peace", "pinch"),
        aim_assist_pre_activation: bool = True,
        aim_assist_pre_pinch_threshold: float = 0.12,
        aim_assist_holdover_seconds: float = 0.30,
        sticky_targeting_enabled: bool = True,
        sticky_deceleration_threshold: float = 0.7,
        sticky_friction_factor: float = 0.75,
        sticky_min_velocity: float = 0.005,
        velocity_curve_enabled: bool = True,
        velocity_tremor_threshold: float = 0.003,
        velocity_precision_zone: float = 0.025,
        velocity_fast_threshold: float = 0.12,
        velocity_slow_factor: float = 0.55,
        velocity_fast_factor: float = 1.15,
        pinch_dual_detection: bool = False,
        pinch_velocity_threshold: float = 0.008,
        pinch_middle_index_extension_min: float = 0.88,
        pinch_middle_middle_extension_max: float = 0.92,
        followthrough_frames: int = 6,
        followthrough_damping: float = 0.82,
        pinch_release_ratio: float = 1.0,
        pinch_open_fingers_min: float = 0.0,
        pinch_middle_open_fingers_min: Optional[float] = None,
        pinch_rearm_seconds: float = 0.0,
        dpi_size_smoothing_s: float = 0.0,
        aspect: float = 1.0,
        debounce_seconds: float = 0.0,
        exit_seconds: float = 0.0,
        position_hold_seconds: float = 0.0,
        followthrough_seconds: float = 0.0,
    ) -> None:
        self.aspect = float(aspect)
        self.debounce_seconds = max(0.0, float(debounce_seconds))
        self.exit_seconds = max(0.0, float(exit_seconds))
        self.position_hold_seconds = max(0.0, float(position_hold_seconds))
        self.followthrough_seconds = max(0.0, float(followthrough_seconds))
        self._candidate_since: float = 0.0
        self._hand_lost_at: float = 0.0
        self.anchor_landmark = anchor_landmark
        self.pinch_threshold = pinch_threshold
        self.pinch_threshold_floor = pinch_threshold_floor
        self.pinch_middle_threshold = pinch_middle_threshold
        self.pinch_middle_index_guard = pinch_middle_index_guard
        self.pinch_min_hold_seconds = pinch_min_hold_seconds
        self.pinch_adaptive = pinch_adaptive
        self.dpi_adaptive_enabled = dpi_adaptive_enabled
        self.hand_size_reference = hand_size_reference
        self.dpi_min = dpi_min
        self.dpi_max = dpi_max
        self.dpi_fixed = dpi_fixed
        self.drag_hold_seconds = drag_hold_seconds
        self.click_cooldown = click_cooldown
        self.double_click_cooldown = double_click_cooldown
        self.debounce_frames = max(1, debounce_frames)
        self.exit_frames = max(self.debounce_frames, exit_frames)
        self.position_hold_frames = max(0, position_hold_frames)

        self.aim_assist_enabled = aim_assist_enabled
        self.aim_assist_slowdown_factor = aim_assist_slowdown_factor
        self.aim_assist_trigger_shapes = tuple(aim_assist_trigger_shapes)
        self.aim_assist_pre_activation = aim_assist_pre_activation
        self.aim_assist_pre_pinch_threshold = aim_assist_pre_pinch_threshold
        self.aim_assist_holdover_seconds = aim_assist_holdover_seconds

        self.sticky_targeting_enabled = sticky_targeting_enabled
        self.sticky_deceleration_threshold = sticky_deceleration_threshold
        self.sticky_friction_factor = sticky_friction_factor
        self.sticky_min_velocity = sticky_min_velocity

        self.velocity_curve_enabled = velocity_curve_enabled
        self.velocity_tremor_threshold = velocity_tremor_threshold
        self.velocity_precision_zone = velocity_precision_zone
        self.velocity_fast_threshold = velocity_fast_threshold
        self.velocity_slow_factor = velocity_slow_factor
        self.velocity_fast_factor = velocity_fast_factor

        self.pinch_dual_detection = pinch_dual_detection
        self.pinch_velocity_threshold = pinch_velocity_threshold

        self.pinch_middle_index_extension_min = float(
            pinch_middle_index_extension_min
        )
        self.pinch_middle_middle_extension_max = float(
            pinch_middle_middle_extension_max
        )
        self.pinch_release_ratio = max(1.0, float(pinch_release_ratio))
        self.pinch_open_fingers_min = max(0.0, float(pinch_open_fingers_min))
        self.pinch_middle_open_fingers_min = pinch_middle_open_fingers_min
        self.pinch_rearm_seconds = max(0.0, float(pinch_rearm_seconds))
        self.dpi_size_smoothing_s = max(0.0, float(dpi_size_smoothing_s))
        self._dpi_hand_size: Optional[float] = None
        self._dpi_size_t: float = 0.0

        self._robust_anchor: RobustHandAnchor = RobustHandAnchor()

        self._candidate_shape: HandShape = HandShape.UNKNOWN
        self._candidate_count: int = 0
        self._confirmed_shape: HandShape = HandShape.UNKNOWN

        self._pinch_started_at: Optional[float] = None
        self._drag_active: bool = False
        self._last_click_time: float = 0.0
        self._last_right_click_time: float = 0.0
        self._pinch_middle_started_at: Optional[float] = None
        self._previous_raw_shape: HandShape = HandShape.UNKNOWN
        self._pinch_open_since: Optional[float] = None
        self._click_already_fired: bool = False
        self._right_click_already_fired: bool = False
        self._last_double_click_time: float = 0.0

        self._peace_started_at: Optional[float] = None
        self.PEACE_MIN_HOLD_SECONDS: float = 0.04

        self._hand_lost_frames: int = 0

        self._last_smoothed_pos: Optional[Tuple[float, float]] = None
        self._last_velocity: float = 0.0
        self._last_velocity_vec: Tuple[float, float] = (0.0, 0.0)
        self._velocity_history: Deque[float] = deque(maxlen=5)

        self.followthrough_frames: int = max(0, int(followthrough_frames))
        self.followthrough_damping: float = max(
            0.0, min(0.99, float(followthrough_damping))
        )
        self._followthrough_consumed: int = 0
        self._followthrough_velocity: Tuple[float, float] = (0.0, 0.0)

        self._aim_assist_last_active_at: float = 0.0

        self._pinch_dist_history: Deque[Tuple[float, float]] = deque(maxlen=3)

        self._last_hand_size: float = 0.0
        self._last_dpi: float = 1.0
        self._last_pinch_dist: float = 0.0
        self._last_event_gesture: Gesture = Gesture.NONE
        self._last_anchor: Optional[Tuple[float, float]] = None
        self._aim_assist_active: bool = False
        self._sticky_active: bool = False

    def reset(self) -> None:
        self._candidate_shape = HandShape.UNKNOWN
        self._candidate_count = 0
        self._confirmed_shape = HandShape.UNKNOWN
        self._pinch_started_at = None
        self._pinch_middle_started_at = None
        self._peace_started_at = None
        self._velocity_history.clear()
        self._pinch_dist_history.clear()
        self._followthrough_consumed = 0
        self._followthrough_velocity = (0.0, 0.0)
        self._last_velocity_vec = (0.0, 0.0)
        self._previous_raw_shape = HandShape.UNKNOWN
        self._pinch_open_since = None
        self._click_already_fired = False
        self._right_click_already_fired = False
        self._drag_active = False
        self._dpi_hand_size = None
        self._robust_anchor.reset()

    def _update_dpi_hand_size(self, now: float) -> None:
        size = self._last_hand_size
        tau = self.dpi_size_smoothing_s
        if self._dpi_hand_size is None or tau <= 0.0:
            self._dpi_hand_size = size
        else:
            dt = max(0.0, now - self._dpi_size_t)
            alpha = 1.0 - math.exp(-dt / tau)
            self._dpi_hand_size += alpha * (size - self._dpi_hand_size)
        self._dpi_size_t = now

    def _is_aim_assist_active(self, shape: HandShape, hand: HandLandmarks, now: float) -> bool:
        if not self.aim_assist_enabled:
            return False

        if shape.value in self.aim_assist_trigger_shapes:
            self._aim_assist_last_active_at = now
            return True

        if self.aim_assist_pre_activation:
            pinch_dist = _pinch_distance(
                hand.landmarks[LM_THUMB_TIP],
                hand.landmarks[LM_INDEX_TIP],
            )
            limit = self.aim_assist_pre_pinch_threshold
            if self.aspect != 1.0 and self.hand_size_reference > 0:
                limit *= min(1.0, self._last_hand_size / self.hand_size_reference)
            if self.pinch_threshold < pinch_dist < limit:
                self._aim_assist_last_active_at = now
                return True

        if (now - self._aim_assist_last_active_at) <= self.aim_assist_holdover_seconds:
            return True

        return False

    def _compute_sticky_friction(self, current_velocity: float) -> float:
        if not self.sticky_targeting_enabled:
            self._sticky_active = False
            return 1.0

        if current_velocity < self.sticky_min_velocity:
            self._sticky_active = False
            return 1.0

        if len(self._velocity_history) < 3:
            self._sticky_active = False
            return 1.0

        recent = list(self._velocity_history)[-3:]
        avg_recent = sum(recent) / len(recent)

        if avg_recent < 1e-6:
            self._sticky_active = False
            return 1.0

        ratio = current_velocity / avg_recent

        if ratio < self.sticky_deceleration_threshold:
            self._sticky_active = True
            return self.sticky_friction_factor

        self._sticky_active = False
        return 1.0

    def _apply_precision_pipeline(
        self,
        target_pos: Tuple[float, float],
        is_aim_assist: bool,
    ) -> Tuple[float, float]:
        if self._last_smoothed_pos is None:
            self._last_smoothed_pos = target_pos
            self._last_velocity = 0.0
            self._velocity_history.append(0.0)
            return target_pos

        dx = target_pos[0] - self._last_smoothed_pos[0]
        dy = target_pos[1] - self._last_smoothed_pos[1]
        velocity = math.sqrt(dx * dx + dy * dy)

        self._velocity_history.append(velocity)
        self._last_velocity = velocity
        self._last_velocity_vec = (dx, dy)

        if self.velocity_curve_enabled:
            dx, dy = apply_velocity_curve_smooth(
                (dx, dy), velocity,
                self.velocity_tremor_threshold,
                self.velocity_precision_zone,
                self.velocity_fast_threshold,
                self.velocity_slow_factor,
                self.velocity_fast_factor,
            )

        sticky_factor = self._compute_sticky_friction(velocity)
        dx *= sticky_factor
        dy *= sticky_factor

        if is_aim_assist:
            dx *= self.aim_assist_slowdown_factor
            dy *= self.aim_assist_slowdown_factor

        new_pos = (
            max(0.0, min(1.0, self._last_smoothed_pos[0] + dx)),
            max(0.0, min(1.0, self._last_smoothed_pos[1] + dy)),
        )
        self._last_smoothed_pos = new_pos
        return new_pos

    def _classify_shape_dual(
        self,
        hand: HandLandmarks,
        effective_pinch_threshold: float,
        now: float,
        *,
        effective_pinch_middle_threshold: Optional[float] = None,
        effective_pinch_middle_index_guard: Optional[float] = None,
        pinch_open_fingers_min: float = 0.0,
        pinch_middle_open_fingers_min: Optional[float] = None,
    ) -> HandShape:
        pinch_dist = _pinch_distance(
            hand.landmarks[LM_THUMB_TIP],
            hand.landmarks[LM_INDEX_TIP],
        )
        self._pinch_dist_history.append((now, pinch_dist))

        mid_th = (
            effective_pinch_middle_threshold
            if effective_pinch_middle_threshold is not None
            else self.pinch_middle_threshold
        )
        mid_guard = (
            effective_pinch_middle_index_guard
            if effective_pinch_middle_index_guard is not None
            else self.pinch_middle_index_guard
        )

        raw_shape = classify_shape(
            hand,
            effective_pinch_threshold,
            pinch_middle_threshold=mid_th,
            pinch_middle_index_guard=mid_guard,
            pinch_middle_index_extension_min=(
                self.pinch_middle_index_extension_min
            ),
            pinch_middle_middle_extension_max=(
                self.pinch_middle_middle_extension_max
            ),
            pinch_open_fingers_min=pinch_open_fingers_min,
            pinch_middle_open_fingers_min=pinch_middle_open_fingers_min,
        )

        if not self.pinch_dual_detection:
            return raw_shape

        if raw_shape != HandShape.PINCH:
            return raw_shape

        if len(self._pinch_dist_history) >= 2:
            (t_prev, d_prev) = self._pinch_dist_history[-2]
            dt = max(1e-6, now - t_prev)
            d_velocity = (pinch_dist - d_prev) / dt

            if d_velocity > self.pinch_velocity_threshold:
                if self._confirmed_shape == HandShape.PINCH:
                    return HandShape.PINCH
                return HandShape.OTHER

        return HandShape.PINCH

    def _lost_phase(self, now: float) -> str:
        if self.position_hold_seconds > 0.0:
            gone = now - self._hand_lost_at
            if gone < self.position_hold_seconds:
                return "hold"
            limit = self.position_hold_seconds + self.followthrough_seconds
            return "follow" if gone < limit else "lost"
        if self._hand_lost_frames <= self.position_hold_frames:
            return "hold"
        limit = self.position_hold_frames + self.followthrough_frames
        return "follow" if self._hand_lost_frames <= limit else "lost"

    def update(
        self, hand: Optional[HandLandmarks], now: Optional[float] = None,
    ) -> List[GestureEvent]:
        events: List[GestureEvent] = []
        if now is None:
            now = time.perf_counter()

        self._last_anchor = None
        if hand is None:
            if self._hand_lost_frames == 0:
                self._hand_lost_at = now
            self._hand_lost_frames += 1
            phase = self._lost_phase(now)

            if phase == "hold":
                return events

            if phase == "follow":
                if self._followthrough_consumed == 0:
                    self._followthrough_velocity = self._last_velocity_vec
                if self._last_smoothed_pos is not None:
                    fx, fy = self._followthrough_velocity
                    nx = max(0.0, min(1.0, self._last_smoothed_pos[0] + fx))
                    ny = max(0.0, min(1.0, self._last_smoothed_pos[1] + fy))
                    self._last_smoothed_pos = (nx, ny)
                    self._followthrough_velocity = (
                        fx * self.followthrough_damping,
                        fy * self.followthrough_damping,
                    )
                    self._followthrough_consumed += 1
                    events.append(GestureEvent(Gesture.MOVE, (nx, ny), now))
                return events

            if self._drag_active:
                events.append(GestureEvent(Gesture.DRAG_END, None, now))
                self._drag_active = False
            self.reset()
            self._last_event_gesture = Gesture.PAUSE
            self._aim_assist_active = False
            self._sticky_active = False
            return events

        self._hand_lost_frames = 0
        self._followthrough_consumed = 0
        self._followthrough_velocity = (0.0, 0.0)
        shape_hand = with_aspect(hand, self.aspect)
        self._last_hand_size = compute_hand_size(shape_hand)
        self._update_dpi_hand_size(now)

        effective_pinch_threshold = self.pinch_threshold
        effective_pinch_middle_threshold = self.pinch_middle_threshold
        effective_pinch_middle_index_guard = self.pinch_middle_index_guard
        if self.pinch_adaptive and self.hand_size_reference > 0:
            scale = self._last_hand_size / self.hand_size_reference
            scale_clamped = max(0.5, min(2.0, scale))
            effective_pinch_threshold = max(
                self.pinch_threshold_floor,
                self.pinch_threshold * scale_clamped,
            )
            effective_pinch_middle_threshold = max(
                self.pinch_threshold_floor,
                self.pinch_middle_threshold * scale_clamped,
            )
            effective_pinch_middle_index_guard = (
                self.pinch_middle_index_guard * scale_clamped
            )

        if self._previous_raw_shape == HandShape.PINCH:
            effective_pinch_threshold *= self.pinch_release_ratio
        elif self._previous_raw_shape == HandShape.PINCH_MIDDLE:
            effective_pinch_middle_threshold *= self.pinch_release_ratio

        self._last_pinch_dist = _pinch_distance(
            shape_hand.landmarks[LM_THUMB_TIP],
            shape_hand.landmarks[LM_INDEX_TIP],
        )

        already_pinching = self._previous_raw_shape in (
            HandShape.PINCH, HandShape.PINCH_MIDDLE,
        )
        raw_shape = self._classify_shape_dual(
            shape_hand, effective_pinch_threshold, now,
            effective_pinch_middle_threshold=effective_pinch_middle_threshold,
            effective_pinch_middle_index_guard=effective_pinch_middle_index_guard,
            pinch_middle_open_fingers_min=(
                0.0 if already_pinching else self.pinch_middle_open_fingers_min
            ),
            pinch_open_fingers_min=(
                0.0 if already_pinching else self.pinch_open_fingers_min
            ),
        )

        anchor_now = get_anchor_position(hand, self.anchor_landmark, robust_anchor=self._robust_anchor)
        self._last_anchor = anchor_now

        edge_pinch = (
            self._previous_raw_shape != HandShape.PINCH
            and raw_shape == HandShape.PINCH
        )
        if raw_shape == HandShape.PINCH:
            opened_at = self._pinch_open_since
            if opened_at is not None and now - opened_at < self.pinch_rearm_seconds:
                edge_pinch = False
            self._pinch_open_since = None
        elif self._pinch_open_since is None:
            self._pinch_open_since = now
        edge_pinch_middle = (
            self._previous_raw_shape != HandShape.PINCH_MIDDLE
            and raw_shape == HandShape.PINCH_MIDDLE
        )

        self._previous_raw_shape = raw_shape

        if edge_pinch and not self._drag_active:
            if (now - self._last_click_time) >= self.click_cooldown:
                self._last_click_time = now
                self._click_already_fired = True
                self._pinch_started_at = now
                logger.info("CLICK 🤏 (press-to-click)")
                events.append(GestureEvent(Gesture.CLICK, anchor_now, now))

        if edge_pinch_middle:
            if (now - self._last_right_click_time) >= self.click_cooldown:
                self._last_right_click_time = now
                self._right_click_already_fired = True
                self._pinch_middle_started_at = now
                logger.info("RIGHT_CLICK 👉 (press-to-click)")
                events.append(GestureEvent(Gesture.RIGHT_CLICK, anchor_now, now))

        if raw_shape == self._confirmed_shape:
            self._candidate_shape = raw_shape
            self._candidate_count = 0
            confirmed_now = self._confirmed_shape
        else:
            if raw_shape == self._candidate_shape:
                self._candidate_count += 1
            else:
                self._candidate_shape = raw_shape
                self._candidate_count = 1
                self._candidate_since = now

            if self._confirmed_shape in (HandShape.UNKNOWN, HandShape.OTHER):
                threshold = self.debounce_frames
                seconds = self.debounce_seconds
            else:
                threshold = self.exit_frames
                seconds = self.exit_seconds

            if seconds > 0.0:
                settled = now - self._candidate_since >= seconds
            else:
                settled = self._candidate_count >= threshold
            if settled:
                confirmed_now = self._candidate_shape
            else:
                confirmed_now = self._confirmed_shape

        self._aim_assist_active = self._is_aim_assist_active(confirmed_now, shape_hand, now)

        cursor_moves_in_open_hand = (confirmed_now == HandShape.OPEN_HAND)
        cursor_moves_in_pinch_drag = (
            confirmed_now == HandShape.PINCH and self._drag_active
        )

        if cursor_moves_in_open_hand or cursor_moves_in_pinch_drag:
            anchor = anchor_now
            dpi_adaptive = compute_dpi_multiplier(
                self._dpi_hand_size,
                self.hand_size_reference,
                self.dpi_min,
                self.dpi_max,
                self.dpi_adaptive_enabled,
            )
            total_dpi = dpi_adaptive * self.dpi_fixed
            self._last_dpi = total_dpi
            target_pos = apply_dpi_to_position(anchor, total_dpi)

            is_aim = self._aim_assist_active or cursor_moves_in_pinch_drag
            final_pos = self._apply_precision_pipeline(target_pos, is_aim)

            events.append(GestureEvent(Gesture.MOVE, final_pos, now))
        else:
            if confirmed_now in (HandShape.PEACE, HandShape.FIST):
                anchor = anchor_now
                dpi_adaptive = compute_dpi_multiplier(
                    self._dpi_hand_size,
                    self.hand_size_reference,
                    self.dpi_min,
                    self.dpi_max,
                    self.dpi_adaptive_enabled,
                )
                total_dpi = dpi_adaptive * self.dpi_fixed
                self._last_smoothed_pos = apply_dpi_to_position(anchor, total_dpi)
                self._last_velocity = 0.0
                self._sticky_active = False

        previous_shape = self._confirmed_shape
        action_event = self._process_action(
            shape=confirmed_now,
            previous_shape=previous_shape,
            anchor=anchor_now,
            now=now,
        )
        if action_event is not None:
            events.append(action_event)
            self._last_event_gesture = action_event.gesture
        elif confirmed_now == HandShape.OPEN_HAND:
            self._last_event_gesture = Gesture.MOVE
        elif confirmed_now == HandShape.FIST:
            self._last_event_gesture = Gesture.PAUSE
        elif confirmed_now == HandShape.PEACE:
            self._last_event_gesture = Gesture.PAUSE

        self._confirmed_shape = confirmed_now
        return events

    def _process_action(self, shape, previous_shape, anchor, now):
        event = None

        if previous_shape == HandShape.PEACE and shape != HandShape.PEACE:
            peace_duration = 0.0
            if self._peace_started_at is not None:
                peace_duration = now - self._peace_started_at
            self._peace_started_at = None

            if peace_duration >= self.PEACE_MIN_HOLD_SECONDS:
                if (now - self._last_double_click_time) >= self.double_click_cooldown:
                    self._last_double_click_time = now
                    logger.info("DOUBLE_CLICK ✌️ disparado (duration: %.2fs)", peace_duration)
                    event = GestureEvent(Gesture.DOUBLE_CLICK, anchor, now)

            if event is not None:
                if shape == HandShape.PINCH:
                    self._pinch_started_at = now
                return event

        if previous_shape == HandShape.PINCH and shape != HandShape.PINCH:
            if self._drag_active:
                self._drag_active = False
                self._pinch_started_at = None
                self._click_already_fired = False
                return GestureEvent(Gesture.DRAG_END, anchor, now)

            self._pinch_started_at = None
            self._click_already_fired = False
            return None

        if previous_shape == HandShape.PINCH_MIDDLE and shape != HandShape.PINCH_MIDDLE:
            self._pinch_middle_started_at = None
            self._right_click_already_fired = False
            return None

        if shape == HandShape.PEACE:
            if self._peace_started_at is None:
                self._peace_started_at = now
            return None

        if shape == HandShape.PINCH:
            if self._pinch_started_at is None:
                self._pinch_started_at = now

            held_for = now - self._pinch_started_at

            if held_for >= self.drag_hold_seconds and not self._drag_active:
                self._drag_active = True
                return GestureEvent(Gesture.DRAG_START, anchor, now)

            return None

        if shape == HandShape.PINCH_MIDDLE:
            if self._pinch_middle_started_at is None:
                self._pinch_middle_started_at = now
            return None

        return None

    @property
    def anchor(self) -> Optional[Tuple[float, float]]:
        return self._last_anchor

    @property
    def current_shape(self) -> HandShape:
        return self._confirmed_shape

    @property
    def raw_shape(self) -> HandShape:
        return self._previous_raw_shape

    @property
    def is_dragging(self) -> bool:
        return self._drag_active

    def is_gesture_held(self) -> bool:
        return (
            self._drag_active
            or self._pinch_started_at is not None
            or self._pinch_middle_started_at is not None
            or self._previous_raw_shape
            in (HandShape.PINCH, HandShape.PINCH_MIDDLE)
        )

    @property
    def hand_size(self) -> float:
        return self._last_hand_size

    @property
    def dpi_multiplier(self) -> float:
        return self._last_dpi

    def drag_progress_at(self, now: float) -> float:
        if self._drag_active:
            return 1.0
        if self._pinch_started_at is None:
            return 0.0
        held = now - self._pinch_started_at
        return min(1.0, held / max(0.01, self.drag_hold_seconds))

    @property
    def is_frozen(self) -> bool:
        return self._confirmed_shape in (
            HandShape.PEACE, HandShape.FIST, HandShape.PINCH_MIDDLE,
            HandShape.UNKNOWN, HandShape.OTHER,
        )

    @property
    def velocity(self) -> float:
        return self._last_velocity
