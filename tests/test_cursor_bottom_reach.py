from __future__ import annotations

import sys
import time
from unittest.mock import MagicMock

SCREEN_W, SCREEN_H = 1920, 1080


def _plain_y(ny, margin_top=0.04, margin_bottom=0.08):
    from core.utils import clamp, map_range
    ty = clamp(map_range(ny, margin_top, 1.0 - margin_bottom, 0.0, 1.0), 0.0, 1.0)
    return int(ty * (SCREEN_H - 1))


def _make_cursor(monkeypatch, **kwargs):
    mock = MagicMock()
    mock.size = MagicMock(return_value=(SCREEN_W, SCREEN_H))
    monkeypatch.setitem(sys.modules, "pyautogui", mock)
    from importlib import reload
    import core.cursor_controller as cc
    reload(cc)
    defaults = dict(
        screen_margin_x=0.08,
        screen_margin_top=0.04,
        screen_margin_bottom=0.08,
        dead_zone_pixels=0,
    )
    defaults.update(kwargs)
    return cc.CursorController(**defaults), mock


class TestYBottomBoost:
    def test_disabled_keeps_linear_mapping(self, monkeypatch):
        cursor, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=False)
        _, y = cursor.map_to_screen(0.5, (0.04 + 0.92) / 2)
        assert abs(y - (SCREEN_H - 1) / 2) <= 1

    def test_above_knee_stays_linear(self, monkeypatch):
        on, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=True,
                             y_bottom_boost_knee=0.72)
        off, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=False)
        ny_mid = 0.04 + 0.5 * (0.92 - 0.04)
        assert on.map_to_screen(0.5, ny_mid)[1] == off.map_to_screen(0.5, ny_mid)[1]

    def test_below_knee_reaches_further_down(self, monkeypatch):
        on, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=True,
                             y_bottom_boost_knee=0.72,
                             y_bottom_boost_power=1.6)
        off, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=False)
        ny = 0.04 + 0.86 * (0.92 - 0.04)
        assert on.map_to_screen(0.5, ny)[1] > off.map_to_screen(0.5, ny)[1]

    def test_extremes_are_preserved(self, monkeypatch):
        cursor, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=True)
        assert cursor.map_to_screen(0.5, 0.04)[1] == 0
        assert cursor.map_to_screen(0.5, 0.92)[1] == SCREEN_H - 1

    def test_curve_is_monotonic(self, monkeypatch):
        cursor, _ = _make_cursor(monkeypatch, y_bottom_boost_enabled=True)
        ys = [cursor.map_to_screen(0.5, 0.04 + t * 0.88)[1]
              for t in (0.0, 0.2, 0.4, 0.6, 0.72, 0.8, 0.9, 1.0)]
        assert ys == sorted(ys)


class TestEdgeSnap:
    def test_snaps_to_bottom_when_moving_down_in_zone(self, monkeypatch):
        cursor, mock = _make_cursor(monkeypatch, edge_snap_px=36,
                                    y_bottom_boost_enabled=False)
        cursor.move(0.5, 0.80)
        y_before = mock.moveTo.call_args.args[1]
        assert y_before < SCREEN_H - 1 - 36
        cursor.move(0.5, 0.90)
        y_after = mock.moveTo.call_args.args[1]
        assert y_after == SCREEN_H - 1

    def test_no_snap_when_moving_up(self, monkeypatch):
        cursor, mock = _make_cursor(monkeypatch, edge_snap_px=36,
                                    y_bottom_boost_enabled=False)
        cursor.move(0.5, 0.92)
        cursor.move(0.5, 0.895)
        y = mock.moveTo.call_args.args[1]
        assert y < SCREEN_H - 1

    def test_snap_disabled_with_zero_px(self, monkeypatch):
        cursor, mock = _make_cursor(monkeypatch, edge_snap_px=0,
                                    y_bottom_boost_enabled=False)
        cursor.move(0.5, 0.916)
        y = mock.moveTo.call_args.args[1]
        assert y < SCREEN_H - 1


class TestBorderCreep:
    def test_creep_pushes_down_after_delay(self, monkeypatch):
        cursor, mock = _make_cursor(
            monkeypatch,
            edge_snap_px=0,
            edge_creep_enabled=True,
            edge_creep_band_px=120,
            edge_creep_delay_s=0.05,
            edge_creep_rate_px_s=400.0,
            y_bottom_boost_enabled=False,
        )
        ny = 0.905
        cursor.move(0.5, ny)
        y0 = mock.moveTo.call_args.args[1]
        time.sleep(0.08)
        cursor.move(0.5, ny)
        time.sleep(0.05)
        cursor.move(0.5, ny)
        y1 = mock.moveTo.call_args.args[1]
        assert y1 > y0

    def test_creep_resets_on_move_up(self, monkeypatch):
        cursor, mock = _make_cursor(
            monkeypatch,
            edge_snap_px=0,
            edge_creep_enabled=True,
            edge_creep_band_px=120,
            edge_creep_delay_s=0.01,
            edge_creep_rate_px_s=400.0,
            y_bottom_boost_enabled=False,
        )
        ny = 0.905
        cursor.move(0.5, ny)
        time.sleep(0.05)
        cursor.move(0.5, ny)
        cursor.move(0.5, 0.60)
        assert cursor._creep_entered_at is None
        assert cursor._creep_offset == 0.0

    def test_creep_never_passes_bottom(self, monkeypatch):
        cursor, mock = _make_cursor(
            monkeypatch,
            edge_snap_px=0,
            edge_creep_enabled=True,
            edge_creep_band_px=120,
            edge_creep_delay_s=0.0,
            edge_creep_rate_px_s=100000.0,
            y_bottom_boost_enabled=False,
        )
        ny = 0.905
        for _ in range(4):
            cursor.move(0.5, ny)
            time.sleep(0.02)
        y = mock.moveTo.call_args.args[1]
        assert y == SCREEN_H - 1

    def test_creep_disabled_is_inert(self, monkeypatch):
        cursor, mock = _make_cursor(
            monkeypatch,
            edge_snap_px=0,
            edge_creep_enabled=False,
            y_bottom_boost_enabled=False,
        )
        ny = 0.905
        cursor.move(0.5, ny)
        y0 = mock.moveTo.call_args.args[1]
        time.sleep(0.2)
        cursor.move(0.5, ny)
        y1 = mock.moveTo.call_args.args[1]
        assert y1 == y0


class TestBottomReachAssist:
    def _assist(self, monkeypatch, **kwargs):
        opts = dict(
            edge_snap_px=0,
            edge_creep_enabled=False,
            y_bottom_boost_enabled=False,
            bottom_reach_enabled=True,
            bottom_reach_band_px=120,
            bottom_reach_max_gain=3.0,
            bottom_reach_max_extra_px=60,
        )
        opts.update(kwargs)
        return _make_cursor(monkeypatch, **opts)

    def _descend(self, cursor, mock, start=0.50, stop=0.905, step=0.006):
        ys = []
        ny = start
        while ny < stop:
            ny = min(stop, ny + step)
            cursor.move(0.5, ny)
            ys.append(mock.moveTo.call_args.args[1])
        return ys

    def test_reaches_bottom_on_steady_descent(self, monkeypatch):
        cursor, mock = self._assist(monkeypatch)
        ys = self._descend(cursor, mock, stop=0.92)
        assert ys[-1] == SCREEN_H - 1

    def test_reaches_further_than_plain_mapping(self, monkeypatch):
        assisted, m1 = self._assist(monkeypatch)
        ya = self._descend(assisted, m1, stop=0.89)[-1]
        plain, m2 = _make_cursor(
            monkeypatch, edge_snap_px=0, edge_creep_enabled=False,
            y_bottom_boost_enabled=False, bottom_reach_enabled=False,
        )
        yp = self._descend(plain, m2, stop=0.89)[-1]
        assert ya > yp

    def test_descent_is_monotonic_and_has_no_teleport(self, monkeypatch):
        cursor, mock = self._assist(monkeypatch)
        ys = self._descend(cursor, mock, stop=0.92)
        steps = [b - a for a, b in zip(ys, ys[1:])]
        assert all(s >= 0 for s in steps)
        assert max(steps) < 20

    def test_still_cursor_does_not_move(self, monkeypatch):
        cursor, mock = self._assist(monkeypatch)
        cursor.move(0.5, 0.88)
        y0 = mock.moveTo.call_args.args[1]
        for _ in range(120):
            cursor.move(0.5, 0.88)
        assert mock.moveTo.call_args.args[1] == y0

    def test_moving_up_cancels_immediately(self, monkeypatch):
        cursor, mock = self._assist(monkeypatch)
        self._descend(cursor, mock, stop=0.90)
        y_down = mock.moveTo.call_args.args[1]
        cursor.move(0.5, 0.86)
        assert mock.moveTo.call_args.args[1] < y_down

    def test_no_assist_above_the_band(self, monkeypatch):
        cursor, mock = self._assist(monkeypatch)
        cursor.move(0.5, 0.50)
        assert mock.moveTo.call_args.args[1] == _plain_y(0.50)

    def test_extra_push_is_capped(self, monkeypatch):
        cursor, mock = self._assist(
            monkeypatch, bottom_reach_max_extra_px=40, bottom_reach_max_gain=5.0,
        )
        cursor.move(0.5, 0.86)
        cursor.move(0.5, 0.905)
        y1 = mock.moveTo.call_args.args[1]
        extra = y1 - _plain_y(0.905)
        assert 0 <= extra <= 40

    def test_disabled_matches_plain_mapping(self, monkeypatch):
        off, m1 = _make_cursor(
            monkeypatch, edge_snap_px=0, edge_creep_enabled=False,
            y_bottom_boost_enabled=False, bottom_reach_enabled=False,
        )
        ny, ys, expected = 0.50, [], []
        while ny < 0.905:
            ny += 0.006
            off.move(0.5, ny)
            ys.append(m1.moveTo.call_args.args[1])
            expected.append(_plain_y(ny))
        assert ys == expected
