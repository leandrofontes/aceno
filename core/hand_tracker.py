from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np


logger = logging.getLogger(__name__)


MODEL_PATH = Path(__file__).resolve().parent / "models" / "hand_landmarker.task"

LM_WRIST = 0
LM_MIDDLE_MCP = 9
LM_THUMB_TIP = 4
LM_INDEX_TIP = 8
LM_MIDDLE_TIP = 12
LM_RING_TIP = 16
LM_PINKY_TIP = 20

FINGER_TIPS = (LM_INDEX_TIP, LM_MIDDLE_TIP, LM_RING_TIP, LM_PINKY_TIP)
FINGER_PIPS = (6, 10, 14, 18)

_FINGER_CHAINS: Tuple[Tuple[int, ...], ...] = (
    (0, 1, 2, 3, 4),
    (5, 6, 7, 8),
    (9, 10, 11, 12),
    (13, 14, 15, 16),
    (17, 18, 19, 20),
)
_PALM_CONNECTIONS: Tuple[Tuple[int, int], ...] = (
    (0, 5), (5, 9), (9, 13), (13, 17), (0, 17),
)
_FINGER_COLORS_BGR: Tuple[Tuple[int, int, int], ...] = (
    (180, 229, 255),
    (128, 64, 128),
    (0, 204, 255),
    (48, 255, 48),
    (192, 101, 21),
)
_PALM_COLOR_BGR = (128, 128, 128)
_JOINT_COLOR_BGR = (48, 48, 255)

_SWAP_HANDEDNESS = {"Left": "Right", "Right": "Left"}


@dataclass(frozen=True)
class HandLandmarks:
    landmarks: Tuple[Tuple[float, float, float], ...]
    handedness: str
    score: float

    @property
    def wrist(self) -> Tuple[float, float]:
        return self.landmarks[LM_WRIST][0], self.landmarks[LM_WRIST][1]

    def fingers_up(self) -> List[bool]:
        lm = self.landmarks

        if self.handedness.lower().startswith("r"):
            thumb_up = lm[LM_THUMB_TIP][0] < lm[3][0]
        else:
            thumb_up = lm[LM_THUMB_TIP][0] > lm[3][0]

        result = [thumb_up]
        for tip, pip in zip(FINGER_TIPS, FINGER_PIPS):
            result.append(lm[tip][1] < lm[pip][1])
        return result


def palm_point(hand: HandLandmarks) -> Tuple[float, float]:
    lm = hand.landmarks[LM_MIDDLE_MCP]
    return lm[0], lm[1]


def palm_size(hand: HandLandmarks) -> float:
    a, b = hand.landmarks[LM_WRIST], hand.landmarks[LM_MIDDLE_MCP]
    return max(1e-3, math.hypot(a[0] - b[0], a[1] - b[1]))


class HandTracker:
    def __init__(
        self,
        max_num_hands: int = 1,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.6,
        model_complexity: int = 1,
        model_path: Optional[Path] = None,
    ) -> None:
        path = Path(model_path) if model_path is not None else MODEL_PATH
        self._model_path = path
        self._min_detection_confidence = min_detection_confidence
        self._min_tracking_confidence = min_tracking_confidence
        self._max_num_hands = max_num_hands
        self._landmarker = self._create_landmarker(max_num_hands)
        self._t0 = time.monotonic()
        self._last_ts_ms = -1
        logger.info(
            "HandTracker inicializado (max_hands=%d, model=%s)",
            max_num_hands, path.name,
        )
        if model_complexity != 1:
            logger.debug(
                "model_complexity=%d ignorado: Tasks API usa modelo unico",
                model_complexity,
            )

    def _create_landmarker(self, max_num_hands: int):
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python import vision as mp_vision

        model_bytes = self._model_path.read_bytes()
        options = mp_vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=model_bytes),
            running_mode=mp_vision.RunningMode.VIDEO,
            num_hands=max_num_hands,
            min_hand_detection_confidence=self._min_detection_confidence,
            min_hand_presence_confidence=self._min_tracking_confidence,
            min_tracking_confidence=self._min_tracking_confidence,
        )
        try:
            return mp_vision.HandLandmarker.create_from_options(options)
        except OSError as e:
            if "libEGL" in str(e) or "libGLES" in str(e):
                raise RuntimeError(
                    f"{e}\nO MediaPipe precisa do libEGL. No Ubuntu/Debian: "
                    "sudo apt install libegl1 libgles2"
                ) from e
            raise

    def set_max_hands(self, max_num_hands: int) -> None:
        if max_num_hands == self._max_num_hands:
            return
        new = self._create_landmarker(max_num_hands)
        old = self._landmarker
        self._landmarker = new
        self._max_num_hands = max_num_hands
        old.close()
        logger.info("HandTracker: max_hands=%d", max_num_hands)

    def _next_timestamp_ms(self) -> int:
        ts = int((time.monotonic() - self._t0) * 1000)
        if ts <= self._last_ts_ms:
            ts = self._last_ts_ms + 1
        self._last_ts_ms = ts
        return ts

    def process(self, frame_rgb: np.ndarray) -> List[HandLandmarks]:
        import mediapipe as mp

        image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=np.ascontiguousarray(frame_rgb),
        )
        result = self._landmarker.detect_for_video(image, self._next_timestamp_ms())
        return self._result_to_hands(result)

    def process_with_raw(self, frame_rgb: np.ndarray):
        hands = self.process(frame_rgb)
        return hands, hands

    @staticmethod
    def _result_to_hands(result) -> List[HandLandmarks]:
        if not result.hand_landmarks:
            return []
        out: List[HandLandmarks] = []
        handedness_list = result.handedness or []
        for i, hand_lms in enumerate(result.hand_landmarks):
            handedness = "Right"
            score = 0.0
            if i < len(handedness_list) and handedness_list[i]:
                cat = handedness_list[i][0]
                label = cat.category_name or cat.display_name or ""
                handedness = _SWAP_HANDEDNESS.get(label, handedness)
                score = float(cat.score)
            landmarks_tuple = tuple(
                (float(lm.x), float(lm.y), float(lm.z)) for lm in hand_lms
            )
            out.append(
                HandLandmarks(
                    landmarks=landmarks_tuple,
                    handedness=handedness,
                    score=score,
                )
            )
        return out

    def draw(self, frame_bgr: np.ndarray, hands: Optional[List[HandLandmarks]] = None) -> None:
        if not hands:
            return
        import cv2

        h, w = frame_bgr.shape[:2]
        for hand in hands:
            pts = [(int(x * w), int(y * h)) for x, y, _z in hand.landmarks]
            for a, b in _PALM_CONNECTIONS:
                cv2.line(frame_bgr, pts[a], pts[b], _PALM_COLOR_BGR, 2, cv2.LINE_AA)
            for chain, color in zip(_FINGER_CHAINS, _FINGER_COLORS_BGR):
                for a, b in zip(chain, chain[1:]):
                    cv2.line(frame_bgr, pts[a], pts[b], color, 2, cv2.LINE_AA)
            for p in pts:
                cv2.circle(frame_bgr, p, 3, _JOINT_COLOR_BGR, -1, cv2.LINE_AA)

    def close(self) -> None:
        try:
            self._landmarker.close()
        except Exception as e:
            logger.warning("Erro ao fechar MediaPipe: %s", e)
