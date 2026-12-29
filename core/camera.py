from __future__ import annotations

import logging
import threading
import time
from typing import Optional, Tuple

import cv2
import numpy as np


logger = logging.getLogger(__name__)


class CameraOpenError(RuntimeError):
    pass


class ThreadedCamera:
    def __init__(
        self,
        index: int = 0,
        width: int = 960,
        height: int = 540,
        fps: int = 60,
        warmup_seconds: float = 0.5,
    ) -> None:
        self.index = index
        self.width = width
        self.height = height
        self.fps = fps
        self.warmup_seconds = warmup_seconds

        self._cap: Optional[cv2.VideoCapture] = None
        self._frame: Optional[np.ndarray] = None
        self._seq: int = 0
        self._cond = threading.Condition()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._opened = False
        self._stalled = False

    def _open_capture(self) -> Optional[cv2.VideoCapture]:
        cap = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            logger.debug("CAP_DSHOW falhou, tentando default")
            cap.release()
            cap = cv2.VideoCapture(self.index)
        if not cap.isOpened():
            cap.release()
            return None

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def open(self) -> "ThreadedCamera":
        cap = self._open_capture()
        if cap is None:
            raise CameraOpenError(
                f"Nao foi possivel abrir a webcam (index={self.index}). "
                "Verifique se ela esta conectada e nao ocupada por outro app."
            )

        self._cap = cap
        self._opened = True
        self._stalled = False

        time.sleep(self.warmup_seconds)

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name="CameraCaptureThread",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "Camera %d aberta (%dx%d @ %d fps)",
            self.index, self.width, self.height, self.fps,
        )
        return self

    def close(self) -> None:
        if not self._opened:
            return

        self._stop_event.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

        if self._cap is not None:
            self._cap.release()
            self._cap = None

        self._opened = False
        logger.info("Camera %d fechada", self.index)

    def __enter__(self) -> "ThreadedCamera":
        return self.open()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    _MAX_FAILURES: int = 30
    _REOPEN_INTERVAL_S: float = 1.0

    def _capture_loop(self) -> None:
        consecutive_failures = 0

        while not self._stop_event.is_set():
            cap = self._cap or self._try_reopen()
            if cap is None:
                continue

            ok, frame = cap.read()
            if not ok or frame is None:
                consecutive_failures += 1
                if consecutive_failures >= self._MAX_FAILURES:
                    logger.error(
                        "Webcam falhou %d frames consecutivos — tentando "
                        "reconectar", self._MAX_FAILURES,
                    )
                    self._mark_stalled()
                    consecutive_failures = 0
                    continue
                time.sleep(0.01)
                continue

            consecutive_failures = 0
            with self._cond:
                self._frame = frame
                self._seq += 1
                self._cond.notify_all()

    def _mark_stalled(self) -> None:
        with self._cond:
            self._stalled = True
            self._frame = None
            self._cond.notify_all()
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def _try_reopen(self) -> Optional[cv2.VideoCapture]:
        if self._stop_event.wait(self._REOPEN_INTERVAL_S):
            return None
        cap = self._open_capture()
        if cap is None:
            return None
        if self._stop_event.is_set():
            cap.release()
            return None
        self._cap = cap
        with self._cond:
            self._stalled = False
        logger.info("Webcam %d reconectada", self.index)
        return cap

    def read(self, mirror: bool = True) -> Optional[np.ndarray]:
        with self._cond:
            if self._frame is None:
                return None
            frame = self._frame.copy()

        if mirror:
            frame = cv2.flip(frame, 1)
        return frame

    def read_new(
        self,
        last_seq: int,
        timeout: float,
        mirror: bool = True,
    ) -> Tuple[Optional[np.ndarray], int]:
        with self._cond:
            if self._seq == last_seq or self._frame is None:
                self._cond.wait_for(
                    lambda: (
                        (self._seq != last_seq and self._frame is not None)
                        or self._stop_event.is_set()
                    ),
                    timeout=timeout,
                )
            if self._seq == last_seq or self._frame is None:
                return None, last_seq
            frame = self._frame.copy()
            seq = self._seq

        if mirror:
            frame = cv2.flip(frame, 1)
        return frame, seq

    @property
    def is_stalled(self) -> bool:
        return self._stalled
