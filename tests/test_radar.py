import math

from app.ui import motion, theme
from app.ui.radar import NetworkRadar, layout_hosts


def test_server_at_center():
    assert layout_hosts(["Server", "PC-005"], "Server")["Server"] == (0.0, 0.0)


def test_deterministic():
    names = ["Server"] + [f"MICRO{i:03d}" for i in range(5, 41)]
    assert layout_hosts(names, "Server") == layout_hosts(list(reversed(names)), "Server")


def test_positions_inside_and_spread_for_60_hosts():
    names = ["Server"] + [f"PC{i:03d}" for i in range(60)]
    pos = layout_hosts(names, "Server")
    pts = [(r * math.cos(a), r * math.sin(a)) for n, (a, r) in pos.items() if n != "Server"]
    assert len(pts) == 60
    assert all(0.45 - 1e-9 <= math.hypot(x, y) <= 0.95 + 1e-9 for x, y in pts)
    assert min(math.dist(p, q) for i, p in enumerate(pts) for q in pts[i + 1:]) > 0.04


def test_server_name_case_insensitive():
    assert layout_hosts(["SERVER", "PC1"], "Server")["SERVER"] == (0.0, 0.0)


def test_period_by_level(qapp, monkeypatch):
    r = NetworkRadar()
    monkeypatch.setattr(motion, "level", lambda: motion.REDUCED)
    assert r.period_ms() == 12000
    monkeypatch.setattr(motion, "level", lambda: motion.FULL)
    assert r.period_ms() == 4000
    monkeypatch.setattr(motion, "level", lambda: motion.OFF)
    assert r.period_ms() == 0


def test_running_respects_off(qapp, monkeypatch):
    monkeypatch.setattr(motion, "level", lambda: motion.OFF)
    r = NetworkRadar()
    r.show()
    r.set_running(True)
    assert not r._timer.isActive()


def test_hit_test_finds_nearest_host(qapp):
    r = NetworkRadar()
    r.resize(300, 200)
    r.set_hosts([{"name": "PC1", "ping": True, "winrm": True}], "Server")
    p = r.host_point("PC1")
    assert r.host_at(p) == "PC1"
    assert r.host_at(p + type(p)(40, 40)) is None


def test_radar_repaints_on_theme_change(qapp):
    old = theme.current_name
    try:
        r = NetworkRadar()
        r.resize(300, 200)
        theme.set_theme("matrix")
        a = r.grab().toImage()
        theme.set_theme(next(t for t in theme.THEMES if t != "matrix"))
        b = r.grab().toImage()
        assert a != b
    finally:
        theme.set_theme(old)


def test_painel_feeds_radar(qapp, fake_ctx):
    from app.ui.pages.painel import PainelPage
    page = PainelPage(fake_ctx)
    page.refresh()
    names = {h["name"] for h in fake_ctx.api.hosts_fixture}
    assert names <= set(page.radar._pos)
