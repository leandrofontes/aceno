from __future__ import annotations

import pytest

from core.hand_anchor import RobustHandAnchor, _edge_factor


def _hand_at(y: float, x: float = 0.5):
    return [(x, y, 0.0)] * 21


class TestAsymmetricEdgeTaper:
    def test_bottom_landmark_keeps_full_weight(self):
        assert _edge_factor(0.5, 0.97, 0.06, bottom_margin=0.02) == 1.0

    def test_symmetric_behavior_preserved_without_bottom_margin(self):
        assert _edge_factor(0.5, 0.97, 0.06) == pytest.approx(0.5)

    def test_top_edge_still_tapers(self):
        assert _edge_factor(0.5, 0.03, 0.06, bottom_margin=0.02) == pytest.approx(0.5)

    def test_fully_out_still_zero(self):
        assert _edge_factor(0.5, 1.0, 0.06, bottom_margin=0.02) == 0.0

    def test_anchor_tracks_hand_near_bottom(self):
        anchor = RobustHandAnchor()
        result = anchor.compute(_hand_at(0.96))
        assert result.used_landmarks == 21
        assert abs(result.y - 0.96) < 0.01


class TestDownwardCriticalGain:
    def _drive_down(self, ys):
        anchor = RobustHandAnchor()
        last = None
        for y in ys:
            last = anchor.compute(_hand_at(y))
        return last

    def test_downward_motion_extrapolates_past_raw(self):
        result = self._drive_down([0.88, 0.91, 0.94])
        assert result.y > 0.94

    def test_upward_motion_not_boosted(self):
        result = self._drive_down([0.94, 0.91, 0.88])
        assert result.y < 0.90


class TestShapeVoting:
    @staticmethod
    def _spread_hand(cx: float, cy: float):
        pts = []
        for i in range(21):
            dx = (i % 5 - 2) * 0.06
            dy = (i // 5 - 2) * 0.05
            pts.append((cx + dx, cy + dy, 0.0))
        return pts

    def test_anchor_stays_when_side_landmarks_leave_frame(self):
        anchor = RobustHandAnchor()
        for _ in range(10):
            ref = anchor.compute(self._spread_hand(0.5, 0.5))
        cut = [
            (x + 0.6, y, z) if (i % 5) == 4 else (x, y, z)
            for i, (x, y, z) in enumerate(self._spread_hand(0.5, 0.5))
        ]
        res = anchor.compute(cut)
        assert abs(res.x - ref.x) < 0.005

    def test_reset_forgets_shape(self):
        anchor = RobustHandAnchor()
        for _ in range(5):
            anchor.compute(self._spread_hand(0.5, 0.5))
        anchor.reset()
        assert anchor._offsets is None
