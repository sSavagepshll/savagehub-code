from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from app.ui import motion, splash
from app.ui.pages.painel import PainelPage
from app.ui.splash import BootSplash, run_with_splash

import pytest


@pytest.fixture(autouse=True)
def _full_motion(monkeypatch):
    monkeypatch.setattr(motion, "level", lambda: motion.FULL)


def test_off_level_opens_directly(monkeypatch, fake_ctx):
    monkeypatch.setattr(motion, "level", lambda: motion.OFF)
    opened = []
    run_with_splash(fake_ctx, lambda: opened.append(1))
    assert opened == [1]


def test_finish_is_idempotent(qapp, fake_ctx):
    calls = []
    s = BootSplash(fake_ctx, lambda: calls.append(1))
    s.start()
    s.finish()
    s.finish()
    assert calls == [1]


def test_hosts_saved_on_ctx(qapp, fake_ctx):
    s = BootSplash(fake_ctx, lambda: None)
    s.start()
    assert fake_ctx.boot_hosts == fake_ctx.api.hosts_fixture
    s.finish()


def test_escape_skips(qapp, fake_ctx):
    calls = []
    s = BootSplash(fake_ctx, lambda: calls.append(1))
    s.start()
    QTest.keyClick(s, Qt.Key_Escape)
    assert calls == [1]


def test_splash_failure_still_opens_app(monkeypatch, fake_ctx):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(motion, "level", lambda: motion.FULL)
    monkeypatch.setattr(splash, "BootSplash", boom)
    opened = []
    run_with_splash(fake_ctx, lambda: opened.append(1))
    assert opened == [1]


def test_runs_at_100hz(qapp, fake_ctx):
    s = BootSplash(fake_ctx, lambda: None)
    assert s._timer.interval() == 10
    assert s._timer.timerType() == Qt.PreciseTimer


def test_logo_font_prefers_bahnschrift(qapp, monkeypatch):
    monkeypatch.setattr(splash.QFontDatabase, "families", staticmethod(lambda *a: ["Arial", "Bahnschrift SemiBold SemiConden"]))
    assert splash.logo_family() == "Bahnschrift SemiBold SemiConden"


def test_logo_font_falls_back_to_theme(qapp, monkeypatch):
    monkeypatch.setattr(splash.QFontDatabase, "families", staticmethod(lambda *a: ["Arial"]))
    assert splash.logo_family() == splash.theme.head_family()


def test_logo_sprites_cached(qapp, fake_ctx):
    s = BootSplash(fake_ctx, lambda: None)
    a = s._logo_sprites(80)
    assert s._logo_sprites(80) is a and len(a) == len(splash.LOGO)
    assert s._logo_sprites(96) is not a


def test_rain_steps_offscreen(qapp):
    from app.ui.matrix import MatrixRain
    r = MatrixRain()
    r.resize(200, 200)
    r.set_active(True)
    r.step()
    heads = [c["head"] for c in r._cols]
    r.step()
    assert heads and [c["head"] for c in r._cols] != heads


def test_rain_glyphs_prerendered_once(qapp):
    from PySide6.QtGui import QPainter, QPixmap
    from app.ui.matrix import MatrixRain
    r = MatrixRain()
    r.resize(400, 300)
    r.set_active(True)
    pm = QPixmap(400, 300)
    for _ in range(3):
        r.step()
        p = QPainter(pm)
        r.paint_on(p)
        p.end()
    cache = dict(r._glyph_cache)
    assert cache and len(cache) <= 2 * len(set(__import__("app.ui.matrix", fromlist=["GLYPHS"]).GLYPHS))
    p = QPainter(pm)
    r.paint_on(p)
    p.end()
    assert all(r._glyph_cache[k] is v for k, v in cache.items())


def test_dirty_rects_smaller_than_screen(qapp, fake_ctx):
    s = BootSplash(fake_ctx, lambda: None)
    s.resize(1920, 1080)
    area = sum(r.width() * r.height() for r in s.dirty_rects())
    assert 0 < area < 1920 * 1080 * 0.75
    assert all(s.rect().contains(r) for r in s.dirty_rects())


def test_single_widget_no_front_layer(qapp, fake_ctx):
    s = BootSplash(fake_ctx, lambda: None)
    assert s.findChildren(QWidget) == []


def test_painel_ignores_missing_boot_hosts(qapp, fake_ctx):
    fake_ctx.boot_hosts = None
    PainelPage(fake_ctx).refresh()
    assert fake_ctx.api.calls["test_hosts"] == 1


def test_painel_uses_boot_hosts_once(qapp, fake_ctx):
    fake_ctx.boot_hosts = fake_ctx.api.hosts_fixture
    page = PainelPage(fake_ctx)
    page.refresh()
    assert fake_ctx.api.calls["test_hosts"] == 0 and fake_ctx.boot_hosts is None
    page.refresh()
    assert fake_ctx.api.calls["test_hosts"] == 1
