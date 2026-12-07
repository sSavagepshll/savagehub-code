"""SavageHub - Central de Controles de TI - Empresa Exemplo.  Uso: python -m app.main [--demo]"""
from __future__ import annotations

import getpass
import os
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from app.dev.fallbacks import AlertEngine, AsyncRunner, CredentialStore, Store, load_config
from app.ui import theme
from app.ui.alert_service import AlertService
from app.ui.context import AppContext
from app.ui.main_window import MainWindow


def build_context(demo: bool) -> AppContext:
    config = load_config()
    store = CredentialStore(load_config)
    operator = f"{os.environ.get('USERDOMAIN', '')}\\{getpass.getuser()}".strip("\\")
    if demo:
        from app.dev.fake_api import FakeHubApi
        from app.dev.fake_f2 import seed_demo_store
        api = FakeHubApi(store, config)
        operator = api.operator
        store_db = Store(":memory:")
        seed_demo_store(store_db, config)
    else:
        from app.core.api import HubApi
        api = HubApi(store)
        store_db = Store()
    alerts = AlertEngine(api, store_db, config)
    ctx = AppContext(api, AsyncRunner(), store, config, demo=demo, operator=operator, store_db=store_db, alerts=alerts)
    ctx.alert_service = AlertService(ctx)
    return ctx


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    demo = "--demo" in argv
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SavageHub.SavageHub")
        except Exception:
            pass
    app = QApplication([a for a in argv if a != "--demo"])
    from app.ui.app_icon import app_icon
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    saved = QSettings("SavageHub", "CentralTI").value("tema", "matrix")
    theme.set_theme(saved if saved in theme.THEMES else "matrix")
    app.setStyleSheet(theme.build_qss())
    app.setQuitOnLastWindowClosed(False)
    ctx = build_context(demo)
    win = MainWindow(ctx)
    from app.ui.splash import run_with_splash
    run_with_splash(ctx, win.show_initial)
    app.aboutToQuit.connect(ctx.alert_service.stop)
    ctx.alert_service.start(4000 if demo else 8000)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
