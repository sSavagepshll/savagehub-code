import collections
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

HOSTS = [{"name": "Server", "ping": True, "winrm": True},
         {"name": "PC-005", "ping": True, "winrm": True},
         {"name": "PC-014", "ping": False, "winrm": False}]


_QAPP = None


def pytest_configure(config):
    """Cria a QApplication (com widgets) antes de qualquer teste. Se um teste criasse antes um
    QCoreApplication (ex.: test_core), widgets criados depois derrubariam o processo."""
    global _QAPP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    _QAPP = QApplication.instance() or QApplication([])


@pytest.fixture(scope="session")
def qapp():
    return _QAPP


class _SyncRunner:
    """AsyncRunner que executa na hora (testes)."""

    def submit(self, fn, *args, on_success=None, on_error=None, on_finished=None):
        try:
            res = fn(*args)
        except Exception as e:  # noqa: BLE001
            if on_error:
                on_error(e)
        else:
            if on_success:
                on_success(res)
        finally:
            if on_finished:
                on_finished()


class _FakeApi:
    def __init__(self):
        self.calls = collections.Counter()
        self.hosts_fixture = [dict(h) for h in HOSTS]

    def test_hosts(self, names=None):
        self.calls["test_hosts"] += 1
        return [dict(h) for h in self.hosts_fixture]

    def services_status(self):
        self.calls["services_status"] += 1
        return [{"name": "NfeService_B", "status": "Running", "start_type": "Automatic", "monitor": True}]

    def server_health(self):
        self.calls["server_health"] += 1
        return {"uptime_s": 3600, "cpu_pct": 10.0, "mem_total_gb": 64.0, "mem_free_gb": 32.0,
                "disks": [{"unit": "C:", "total_gb": 100.0, "free_gb": 50.0}], "top": []}


class _FakeStore:
    def has(self, scope):
        return False

    def default_user(self, scope):
        return "Server\\Administrator"


class _FakeStoreDb:
    def incidents(self, state=None, limit=200):
        return []

    def metrics(self, hours=24):
        return []

    def count_open(self):
        return {"crit": 0, "warn": 0}


@pytest.fixture
def fake_ctx(qapp):
    from app.core.config import load_config
    from app.ui.context import AppContext
    return AppContext(_FakeApi(), _SyncRunner(), _FakeStore(), load_config(), demo=True,
                      operator="TESTE\\ti", store_db=_FakeStoreDb(), alerts=None)


@pytest.fixture(autouse=True)
def _destroy_widgets():
    """Destrói os widgets de cada teste ao fim dele, fora do coletor de lixo. Se o GC do Python destruísse
    um widget com filtro de eventos em Python (Tilt3D) no meio de outro callback, o Qt chamaria o filtro
    durante a destrução e o processo cairia (access violation)."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    for w in app.topLevelWidgets():
        w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


@pytest.fixture(autouse=True)
def _isolated_motion_settings(monkeypatch, tmp_path):
    """Preferência de animação em um .ini temporário: os testes nunca gravam no registro do usuário."""
    from PySide6.QtCore import QSettings
    from app.ui import motion
    ini = str(tmp_path / "motion.ini")
    monkeypatch.setattr(motion, "_settings", lambda: QSettings(ini, QSettings.IniFormat))
    monkeypatch.setattr(motion, "_cached", None)
    yield


@pytest.fixture
def demo_window(qapp):
    from app.main import build_context
    from app.ui.main_window import MainWindow
    ctx = build_context(True)
    ctx.store.set("servidor", "demo", "x")
    ctx.store.set("estacoes", "demo", "x")
    w = MainWindow(ctx)
    w.show()
    yield w
    w.quit_app = lambda: None
