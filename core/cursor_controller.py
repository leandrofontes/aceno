from __future__ import annotations

import logging
import time
from typing import Optional, Tuple

import pyautogui

from .utils import clamp, map_range


logger = logging.getLogger(__name__)


class CursorController:
    _CATCH_UP_FACTOR: float = 0.5
    _CATCH_UP_DONE_PX: int = 4

    def __init__(
        self,
        screen_margin_percentage: float = 0.10,
        dead_zone_pixels: int = 3,
        failsafe: bool = False,
        pyautogui_pause: float = 0.0,
        double_click_interval: float = 0.10,
        click_freeze_seconds: float = 0.12,
        drag_precision_factor: float = 0.55,
        screen_margin_x: Optional[float] = None,
        screen_margin_top: Optional[float] = None,
        screen_margin_bottom: Optional[float] = None,
        y_bottom_boost_enabled: bool = False,
        y_bottom_boost_knee: float = 0.72,
        y_bottom_boost_power: float = 1.6,
        edge_snap_px: int = 0,
        edge_creep_enabled: bool = False,
        edge_creep_band_px: int = 72,
        edge_creep_delay_s: float = 0.15,
        edge_creep_rate_px_s: float = 320.0,
        bottom_reach_enabled: bool = False,
        bottom_reach_band_px: int = 120,
        bottom_reach_max_gain: float = 3.0,
        bottom_reach_max_extra_px: int = 60,
    ) -> None:
        if not 0.0 <= screen_margin_percentage < 0.5:
            raise ValueError(
                "screen_margin_percentage deve estar em [0, 0.5)"
            )
        mx = screen_margin_x if screen_margin_x is not None else screen_margin_percentage
        mt = screen_margin_top if screen_margin_top is not None else screen_margin_percentage
        mb = screen_margin_bottom if screen_margin_bottom is not None else screen_margin_percentage
        for name, val in (("x", mx), ("top", mt), ("bottom", mb)):
            if not 0.0 <= val < 0.5:
                raise ValueError(f"screen_margin_{name} deve estar em [0, 0.5)")

        self.area = (mx, mt, 1.0 - mx, 1.0 - mb)

        pyautogui.FAILSAFE = failsafe
        pyautogui.PAUSE = pyautogui_pause

        self.screen_margin = screen_margin_percentage
        self.screen_margin_x = float(mx)
        self.screen_margin_top = float(mt)
        self.screen_margin_bottom = float(mb)
        self.dead_zone = max(0, dead_zone_pixels)
        self.double_click_interval = double_click_interval
        self.click_freeze_seconds = max(0.0, float(click_freeze_seconds))
        self.drag_precision_factor = max(0.1, min(1.0, float(drag_precision_factor)))

        self.y_bottom_boost_enabled = bool(y_bottom_boost_enabled)
        self.y_bottom_boost_knee = min(0.95, max(0.0, float(y_bottom_boost_knee)))
        self.y_bottom_boost_power = max(1.0, float(y_bottom_boost_power))
        self.edge_snap_px = max(0, int(edge_snap_px))
        self.edge_creep_enabled = bool(edge_creep_enabled)
        self.edge_creep_band_px = max(1, int(edge_creep_band_px))
        self.edge_creep_delay_s = max(0.0, float(edge_creep_delay_s))
        self.edge_creep_rate_px_s = max(0.0, float(edge_creep_rate_px_s))

        self.bottom_reach_enabled = bool(bottom_reach_enabled)
        self.bottom_reach_band_px = max(1, int(bottom_reach_band_px))
        self.bottom_reach_max_gain = max(1.0, float(bottom_reach_max_gain))
        self.bottom_reach_max_extra_px = max(0, int(bottom_reach_max_extra_px))
        self._bottom_reach_eps_px = 1

        self.screen_width, self.screen_height = pyautogui.size()
        self._last_x: Optional[int] = None
        self._last_y: Optional[int] = None
        self._dragging = False
        self.drives_os_cursor: bool = True

        self._frozen_until: float = 0.0
        self._catching_up: bool = False

        self._creep_offset: float = 0.0
        self._creep_entered_at: Optional[float] = None
        self._creep_last_t: Optional[float] = None
        self._last_raw_y: Optional[int] = None

        logger.info(
            "CursorController iniciado | tela=%dx%d | margin x=%.2f top=%.2f bot=%.2f | dead_zone=%dpx",
            self.screen_width, self.screen_height,
            self.screen_margin_x, self.screen_margin_top,
            self.screen_margin_bottom, self.dead_zone,
        )

    def set_area(self, left: float, top: float, right: float, bottom: float) -> None:
        if right - left < 0.05 or bottom - top < 0.05:
            raise ValueError("area pequena demais")
        self.area = (float(left), float(top), float(right), float(bottom))

    def map_to_screen(self, nx: float, ny: float) -> Tuple[int, int]:
        left, top, right, base = self.area
        x_pixel = map_range(nx, left, right, 0, self.screen_width - 1)

        ty = map_range(ny, top, base, 0.0, 1.0)
        ty = clamp(ty, 0.0, 1.0)
        if self.y_bottom_boost_enabled:
            ty = self._boost_bottom(ty)
        y_pixel = ty * (self.screen_height - 1)

        x_pixel = clamp(x_pixel, 0, self.screen_width - 1)
        y_pixel = clamp(y_pixel, 0, self.screen_height - 1)
        return int(x_pixel), int(y_pixel)

    def _boost_bottom(self, ty: float) -> float:
        knee = self.y_bottom_boost_knee
        if ty <= knee or knee >= 1.0:
            return ty
        u = (ty - knee) / (1.0 - knee)
        eased = 1.0 - (1.0 - u) ** self.y_bottom_boost_power
        return knee + (1.0 - knee) * eased

    def move(self, nx: float, ny: float) -> None:
        if self._frozen_until > 0.0 and time.perf_counter() < self._frozen_until:
            self._catching_up = True
            return

        x, y = self.map_to_screen(nx, ny)

        if self._last_x is not None and self._last_y is not None:
            factor = None
            if self._dragging:
                factor = self.drag_precision_factor
            elif self._catching_up:
                gap = max(abs(x - self._last_x), abs(y - self._last_y))
                if gap <= self._CATCH_UP_DONE_PX:
                    self._catching_up = False
                else:
                    factor = self._CATCH_UP_FACTOR
            if factor is not None:
                x = int(round(self._last_x + (x - self._last_x) * factor))
                y = int(round(self._last_y + (y - self._last_y) * factor))

        y = self._apply_bottom_reach(y)

        if self._last_x is not None and self._last_y is not None:
            if abs(x - self._last_x) < self.dead_zone and \
               abs(y - self._last_y) < self.dead_zone:
                return

        if self.drives_os_cursor:
            try:
                pyautogui.moveTo(x, y, _pause=False)
            except Exception as e:
                logger.warning("Falha ao mover cursor: %s", e)
                return

        self._last_x = x
        self._last_y = y

    def _apply_bottom_reach(self, y: int) -> int:
        bottom = self.screen_height - 1
        prev_raw = self._last_raw_y
        moving_down = prev_raw is None or y >= prev_raw - 3
        self._last_raw_y = y

        if not moving_down:
            self._reset_creep()
            return y

        if self.edge_snap_px > 0 and y >= bottom - self.edge_snap_px:
            self._reset_creep()
            return bottom

        if self.bottom_reach_enabled and prev_raw is not None:
            raw_dy = y - prev_raw
            if raw_dy <= self._bottom_reach_eps_px:
                return y
            band = self.bottom_reach_band_px
            prox = (y - (bottom - band)) / band
            if prox <= 0.0:
                return y
            if prox > 1.0:
                prox = 1.0
            ramp = prox * prox * (3.0 - 2.0 * prox)
            extra = (self.bottom_reach_max_gain - 1.0) * ramp * raw_dy
            if extra > self.bottom_reach_max_extra_px:
                extra = float(self.bottom_reach_max_extra_px)
            y_assisted = y + int(round(extra))
            return bottom if y_assisted > bottom else y_assisted

        if not self.edge_creep_enabled:
            return y
        in_band = y >= self.screen_height - self.edge_creep_band_px
        if not in_band:
            self._reset_creep()
            return y

        now = time.perf_counter()
        if self._creep_entered_at is None:
            self._creep_entered_at = now
            self._creep_last_t = now
            return y
        if now - self._creep_entered_at < self.edge_creep_delay_s:
            self._creep_last_t = now
            return y

        dt = now - (self._creep_last_t or now)
        self._creep_last_t = now
        self._creep_offset += self.edge_creep_rate_px_s * dt
        return min(bottom, int(round(y + self._creep_offset)))

    def _reset_creep(self) -> None:
        self._creep_offset = 0.0
        self._creep_entered_at = None
        self._creep_last_t = None

    def freeze(self, duration_seconds: float) -> None:
        if duration_seconds <= 0.0:
            return
        target = time.perf_counter() + duration_seconds
        if target > self._frozen_until:
            self._frozen_until = target

    def unfreeze(self) -> None:
        if self._frozen_until > 0.0:
            self._frozen_until = 0.0
            self._catching_up = True

    def is_frozen(self) -> bool:
        return (
            self._frozen_until > 0.0
            and time.perf_counter() < self._frozen_until
        )

    def click(self) -> None:
        self.freeze(self.click_freeze_seconds)
        try:
            pyautogui.click(_pause=False)
            logger.debug("CLICK executado")
        except Exception as e:
            logger.warning("Falha ao clicar: %s", e)

    def click_at(self, x: int, y: int) -> None:
        try:
            x_clamped = clamp(int(x), 0, self.screen_width - 1)
            y_clamped = clamp(int(y), 0, self.screen_height - 1)
            pyautogui.click(x=x_clamped, y=y_clamped, _pause=False)
            self._last_x = x_clamped
            self._last_y = y_clamped
            logger.debug("CLICK_AT (%s, %s)", x_clamped, y_clamped)
        except Exception as e:
            logger.warning("Falha em click_at(%s, %s): %s", x, y, e)

    def double_click_at(self, x: int, y: int) -> None:
        try:
            x_clamped = clamp(int(x), 0, self.screen_width - 1)
            y_clamped = clamp(int(y), 0, self.screen_height - 1)
            pyautogui.moveTo(x_clamped, y_clamped, _pause=False)
            pyautogui.click(_pause=False)
            time.sleep(self.double_click_interval)
            pyautogui.click(_pause=False)
            self._last_x = x_clamped
            self._last_y = y_clamped
            logger.debug("DOUBLE_CLICK_AT (%s, %s)", x_clamped, y_clamped)
        except Exception as e:
            logger.warning("Falha em double_click_at: %s", e)

    def right_click(self) -> None:
        self.freeze(self.click_freeze_seconds)
        try:
            pyautogui.rightClick(_pause=False)
            logger.debug("RIGHT_CLICK executado")
        except Exception as e:
            logger.warning("Falha em right_click: %s", e)

    def right_click_at(self, x: int, y: int) -> None:
        try:
            x_clamped = clamp(int(x), 0, self.screen_width - 1)
            y_clamped = clamp(int(y), 0, self.screen_height - 1)
            pyautogui.rightClick(x=x_clamped, y=y_clamped, _pause=False)
            self._last_x = x_clamped
            self._last_y = y_clamped
            logger.debug("RIGHT_CLICK_AT (%s, %s)", x_clamped, y_clamped)
        except Exception as e:
            logger.warning("Falha em right_click_at: %s", e)

    def drag_start(self) -> None:
        if self._dragging:
            return
        self.freeze(self.click_freeze_seconds)
        try:
            pyautogui.mouseDown(_pause=False)
            self._dragging = True
            logger.debug("DRAG_START")
        except Exception as e:
            logger.warning("Falha em drag_start: %s", e)

    def drag_start_at(self, x: int, y: int) -> None:
        if self._dragging:
            return
        try:
            x_clamped = clamp(int(x), 0, self.screen_width - 1)
            y_clamped = clamp(int(y), 0, self.screen_height - 1)
            pyautogui.mouseDown(x=x_clamped, y=y_clamped, _pause=False)
            self._dragging = True
            self._last_x = x_clamped
            self._last_y = y_clamped
            logger.debug("DRAG_START_AT (%s, %s)", x_clamped, y_clamped)
        except Exception as e:
            logger.warning("Falha em drag_start_at: %s", e)

    def drag_end(self) -> None:
        if not self._dragging:
            return
        self.freeze(self.click_freeze_seconds)
        try:
            pyautogui.mouseUp(_pause=False)
            self._dragging = False
            logger.debug("DRAG_END")
        except Exception as e:
            logger.warning("Falha em drag_end: %s", e)

    def scroll(self, amount: int) -> None:
        try:
            pyautogui.scroll(amount, _pause=False)
        except Exception as e:
            logger.warning("Falha em scroll: %s", e)

    @property
    def is_dragging(self) -> bool:
        return self._dragging

    @property
    def last_position(self) -> Tuple[Optional[int], Optional[int]]:
        return self._last_x, self._last_y

    def force_release(self) -> None:
        if self._dragging:
            try:
                pyautogui.mouseUp(_pause=False)
            except Exception as e:
                logger.debug("force_release mouseUp falhou: %s", e)
            self._dragging = False
