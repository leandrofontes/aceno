from __future__ import annotations

import sys
import time
from collections import deque


def map_range(
    value: float,
    in_min: float,
    in_max: float,
    out_min: float,
    out_max: float,
) -> float:
    in_range = in_max - in_min
    if in_range == 0:
        return out_min
    proportion = (value - in_min) / in_range
    return out_min + proportion * (out_max - out_min)


def clamp(value: float, low: float, high: float) -> float:
    if value < low:
        return low
    if value > high:
        return high
    return value


def disable_power_throttling() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        class _ThrottlingState(ctypes.Structure):
            _fields_ = [
                ("Version", ctypes.c_ulong),
                ("ControlMask", ctypes.c_ulong),
                ("StateMask", ctypes.c_ulong),
            ]

        process_power_throttling = 4
        execution_speed = 1
        state = _ThrottlingState(1, execution_speed, 0)
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetProcessInformation.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong,
        ]
        return bool(kernel32.SetProcessInformation(
            kernel32.GetCurrentProcess(), process_power_throttling,
            ctypes.byref(state), ctypes.sizeof(state),
        ))
    except Exception:
        return False


class FPSCounter:
    def __init__(self, window: int = 30) -> None:
        self._timestamps: deque[float] = deque(maxlen=window)
        self._window = window

    def tick(self) -> None:
        self._timestamps.append(time.perf_counter())

    @property
    def value(self) -> float:
        if len(self._timestamps) < 2:
            return 0.0
        elapsed = self._timestamps[-1] - self._timestamps[0]
        if elapsed <= 0:
            return 0.0
        return (len(self._timestamps) - 1) / elapsed

    def reset(self) -> None:
        self._timestamps.clear()
