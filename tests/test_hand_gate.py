from __future__ import annotations

from core.hand_gate import HandGate
from tests.synthetic_hand import make_hand


def _at(x, y=0.5, size=0.15):
    return make_hand(x, y, size=size)


def _gate(confirm=1):
    return HandGate(confirm_frames=confirm)


def test_hand_nested_in_another_is_dropped():
    real, ghost = _at(0.5, size=0.22), _at(0.5, 0.45, size=0.08)
    assert _gate().filter([real, ghost]) == [real]
    assert _gate().filter([ghost, real]) == [real]


def test_two_real_hands_stay():
    a, b = _at(0.25), _at(0.75)
    assert _gate().filter([a, b]) == [a, b]


def test_new_hand_acts_only_after_confirmation():
    gate = _gate(confirm=3)
    hand = _at(0.5)
    assert gate.filter([hand]) == []
    assert gate.filter([hand]) == []
    assert gate.filter([hand]) == [hand]


def test_brief_detection_never_acts():
    gate = _gate(confirm=3)
    gate.filter([_at(0.5)])
    gate.filter([_at(0.5)])
    for _ in range(10):
        assert gate.filter([]) == []
    assert gate.filter([_at(0.5)]) == []


def test_blink_does_not_require_new_confirmation():
    gate = _gate(confirm=3)
    for _ in range(3):
        gate.filter([_at(0.5)])
    gate.filter([])
    gate.filter([])
    assert gate.filter([_at(0.5)]) != []


def test_moving_hand_keeps_confirmation():
    gate = _gate(confirm=3)
    for i in range(3):
        out = gate.filter([_at(0.3 + i * 0.03)])
    assert out
    assert gate.filter([_at(0.4)]) != []


def test_disable_power_throttling_returns_bool_on_any_platform():
    from core.utils import disable_power_throttling

    assert isinstance(disable_power_throttling(), bool)
