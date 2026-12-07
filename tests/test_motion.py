from app.ui import motion


def test_env_wins():
    assert motion.decide("1", "completo", False) == motion.OFF


def test_pref_completo():
    assert motion.decide("", "completo", True) == motion.FULL


def test_pref_reduzido():
    assert motion.decide("", "reduzido", False) == motion.REDUCED


def test_rdp_default_reduced():
    assert motion.decide("", None, True) == motion.REDUCED


def test_default_full():
    assert motion.decide("", None, False) == motion.FULL


def test_env_true_yes():
    assert motion.decide("yes", None, False) == motion.OFF


def test_set_preference_emits_and_changes_level(qapp, monkeypatch):
    monkeypatch.delenv("SAVAGEHUB_NO_ANIM", raising=False)
    got = []
    motion.notifier.changed.connect(got.append)
    try:
        motion.set_preference("reduzido")
        assert motion.level() == motion.REDUCED and got[-1] == motion.REDUCED
        motion.set_preference("completo")
        assert motion.level() == motion.FULL
    finally:
        motion.notifier.changed.disconnect(got.append)


def test_timers_stop_when_hidden(qapp, demo_window, monkeypatch):
    from app.ui.radar import NetworkRadar
    from app.ui.widgets import TrendChart
    monkeypatch.setattr(motion, "level", lambda: motion.FULL)
    demo_window.set_animations_running(True)
    radar = demo_window.findChild(NetworkRadar)
    demo_window.set_animations_running(False)
    assert not radar._timer.isActive()
    assert not any(c.pulse_running() for c in demo_window.findChildren(TrendChart))
    assert not demo_window.rain._timer.isActive()


def test_minimize_pauses(qapp, demo_window):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QWindowStateChangeEvent
    demo_window.setWindowState(Qt.WindowMinimized)
    demo_window.changeEvent(QWindowStateChangeEvent(Qt.WindowNoState))
    assert demo_window._anim_on is False


def test_config_combo_sets_preference(qapp, fake_ctx, monkeypatch):
    monkeypatch.delenv("SAVAGEHUB_NO_ANIM", raising=False)
    from app.ui.pages.configuracoes import ConfiguracoesPage
    page = ConfiguracoesPage(fake_ctx)
    page.anim_combo.setCurrentIndex(page.anim_combo.findData("reduzido"))
    assert motion.preference() == "reduzido" and motion.level() == motion.REDUCED
