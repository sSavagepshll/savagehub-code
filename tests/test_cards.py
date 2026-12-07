import pytest

from app.ui import fx, motion
from datetime import datetime, timedelta

from app.ui.widgets import StatCard, TrendChart


@pytest.fixture(autouse=True)
def _full_motion(monkeypatch):
    monkeypatch.setattr(motion, "level", lambda: motion.FULL)


def test_change_kind():
    assert StatCard.change_kind(None, 3) == "first"
    assert StatCard.change_kind("--", 3) == "first"
    assert StatCard.change_kind(3, 3) == "same"
    assert StatCard.change_kind(3, 4) == "changed"


def test_direction(qapp):
    up, down = StatCard("Online", better="up"), StatCard("Offline", better="down")
    up.set(5)
    down.set(2)
    assert up._kind_for(6) == "better" and up._kind_for(4) == "worse"
    assert down._kind_for(3) == "worse" and down._kind_for(1) == "better"


def test_no_flip_on_first_load(qapp, monkeypatch):
    flips = []
    monkeypatch.setattr(fx, "flip_card", lambda w, ms=450: flips.append(w))
    c = StatCard("x")
    c.set(4)
    assert flips == []
    c.set(5)
    assert flips == [c]
    c.set(5)
    assert flips == [c]


def test_worse_flashes_border(qapp, monkeypatch):
    monkeypatch.setattr(fx, "flip_card", lambda w, ms=450: None)
    c = StatCard("Offline", better="down")
    c.set(1)
    c.set(3)
    assert c._state == "bad"


def test_tilt_inactive_when_reduced(qapp, monkeypatch):
    monkeypatch.setattr(motion, "level", lambda: motion.REDUCED)
    c = StatCard("x")
    t = fx.Tilt3D(c)
    assert not t.active()


def test_tilt_active_when_full(qapp):
    c = StatCard("x")
    assert fx.Tilt3D(c).active()



def test_replay_on_new_data(qapp, monkeypatch):
    ch = TrendChart("CPU")
    calls = []
    monkeypatch.setattr(ch, "replay", lambda: calls.append(1))
    p1 = [(datetime.now() - timedelta(minutes=5), 10.0)]
    ch.set_points(p1)
    ch.set_points(list(p1))
    ch.set_points(p1 + [(datetime.now(), 20.0)])
    assert calls == [1, 1]


def test_pulse_off_when_reduced(qapp, monkeypatch):
    monkeypatch.setattr(motion, "level", lambda: motion.REDUCED)
    ch = TrendChart("CPU")
    ch.show()
    ch.set_points([(datetime.now(), 10.0)])
    assert not ch.pulse_running()
    ch.close()


def test_pulse_runs_only_when_visible(qapp):
    ch = TrendChart("CPU")
    ch.set_points([(datetime.now(), 10.0)])
    assert not ch.pulse_running()
    ch.show()
    assert ch.pulse_running()
    ch.hide()
    assert not ch.pulse_running()


def test_pulse_needs_data(qapp):
    ch = TrendChart("CPU")
    ch.show()
    assert not ch.pulse_running()
    ch.close()
