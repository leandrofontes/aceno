from __future__ import annotations

import math
import time
from typing import Protocol, Tuple


class Smoother(Protocol):
    def __call__(self, x: float, y: float) -> Tuple[float, float]:
        ...

    def reset(self) -> None:
        ...


class EMASmoother:
    def __init__(self, alpha: float = 0.5) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError(f"alpha deve estar em (0, 1], got {alpha}")
        self.alpha = alpha
        self._prev_x: float | None = None
        self._prev_y: float | None = None

    def __call__(self, x: float, y: float) -> Tuple[float, float]:
        if self._prev_x is None:
            self._prev_x = float(x)
            self._prev_y = float(y)
            return self._prev_x, self._prev_y

        sx = self.alpha * x + (1.0 - self.alpha) * self._prev_x
        sy = self.alpha * y + (1.0 - self.alpha) * self._prev_y
        self._prev_x = sx
        self._prev_y = sy
        return sx, sy

    def reset(self) -> None:
        self._prev_x = None
        self._prev_y = None


def _smoothing_factor(t_e: float, cutoff: float) -> float:
    r = 2.0 * math.pi * cutoff * t_e
    return r / (r + 1.0)


def _exponential_smoothing(alpha: float, x: float, x_prev: float) -> float:
    return alpha * x + (1.0 - alpha) * x_prev


class _OneEuroAxis:
    def __init__(
        self,
        freq: float = 60.0,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        d_cutoff: float = 1.0,
    ) -> None:
        self.freq = freq
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self._x_prev: float | None = None
        self._dx_prev: float = 0.0
        self._t_prev: float | None = None

    def __call__(self, x: float, t: float | None = None) -> float:
        if t is None:
            t = time.perf_counter()

        if self._x_prev is None or self._t_prev is None:
            self._x_prev = x
            self._t_prev = t
            self._dx_prev = 0.0
            return x

        t_e = t - self._t_prev
        if t_e <= 0:
            t_e = 1.0 / self.freq

        a_d = _smoothing_factor(t_e, self.d_cutoff)
        dx = (x - self._x_prev) / t_e
        dx_hat = _exponential_smoothing(a_d, dx, self._dx_prev)

        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = _smoothing_factor(t_e, cutoff)
        x_hat = _exponential_smoothing(a, x, self._x_prev)

        self._x_prev = x_hat
        self._dx_prev = dx_hat
        self._t_prev = t

        return x_hat

    def reset(self) -> None:
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None


class OneEuroSmoother2D:
    def __init__(
        self,
        freq: float = 60.0,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        d_cutoff: float = 1.0,
    ) -> None:
        self._fx = _OneEuroAxis(freq, min_cutoff, beta, d_cutoff)
        self._fy = _OneEuroAxis(freq, min_cutoff, beta, d_cutoff)

    def __call__(self, x: float, y: float) -> Tuple[float, float]:
        t = time.perf_counter()
        return self._fx(x, t), self._fy(y, t)

    def reset(self) -> None:
        self._fx.reset()
        self._fy.reset()


class OneEuroSmoother3D:
    def __init__(
        self,
        freq: float = 60.0,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        d_cutoff: float = 1.0,
        z_min_cutoff: float | None = None,
    ) -> None:
        self._fx = _OneEuroAxis(freq, min_cutoff, beta, d_cutoff)
        self._fy = _OneEuroAxis(freq, min_cutoff, beta, d_cutoff)
        self._fz = _OneEuroAxis(
            freq,
            min_cutoff if z_min_cutoff is None else z_min_cutoff,
            beta,
            d_cutoff,
        )

    def __call__(
        self, x: float, y: float, z: float, t: float | None = None,
    ) -> Tuple[float, float, float]:
        if t is None:
            t = time.perf_counter()
        return self._fx(x, t), self._fy(y, t), self._fz(z, t)

    def reset(self) -> None:
        self._fx.reset()
        self._fy.reset()
        self._fz.reset()


def make_smoother(
    strategy: str,
    *,
    alpha: float = 0.5,
    freq: float = 60.0,
    min_cutoff: float = 1.0,
    beta: float = 0.007,
    d_cutoff: float = 1.0,
) -> Smoother:
    s = strategy.lower().strip()
    if s == "ema":
        return EMASmoother(alpha=alpha)
    if s in ("one_euro", "oneeuro", "1euro"):
        return OneEuroSmoother2D(
            freq=freq,
            min_cutoff=min_cutoff,
            beta=beta,
            d_cutoff=d_cutoff,
        )
    raise ValueError(f"Estrategia desconhecida: {strategy!r}")
