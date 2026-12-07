"""Contexto compartilhado entre janela e páginas."""
from __future__ import annotations

from PySide6.QtCore import QObject, QSettings, QTimer, Signal
from PySide6.QtWidgets import QApplication

from app.ui import theme
from app.ui.dialogs import CredentialDialog


class AppContext(QObject):
    credentials_changed = Signal()
    theme_changed = Signal()
    config_changed = Signal()

    def __init__(self, api, runner, store, config, demo=False, operator="", store_db=None, alerts=None):
        super().__init__()
        self.store_db, self.alerts = store_db, alerts
        self.alert_service = None
        self.nav_to = None  # callable(str) definido pela janela principal
        self.api, self.runner, self.store, self.config = api, runner, store, config
        self.demo, self.operator = demo, operator
        self._qss_cache = {}
        self.parent_window = None
        self._asking: dict[str, list] = {}
        self.boot_hosts: list[dict] | None = None  # resultado do test_hosts feito na abertura (usado 1x pelo Painel)

    def set_theme(self, name: str):
        theme.set_theme(name)
        QSettings("SavageHub", "CentralTI").setValue("tema", name)
        app = QApplication.instance()
        if app:
            # cache por tema: evita remontar o QSS e só reaplica se mudou
            qss = self._qss_cache.get(name)
            if qss is None:
                qss = self._qss_cache[name] = theme.build_qss()
            app.setStyleSheet(qss)
        self.theme_changed.emit()

    def request_credentials(self, scope: str, callback):
        """Pede a senha (uma vez por escopo, mesmo com várias ações pendentes) e chama callback(ok)."""
        if self.store.has(scope):
            QTimer.singleShot(0, lambda: callback(True))
            return
        if scope in self._asking:
            self._asking[scope].append(callback)
            return
        self._asking[scope] = [callback]
        QTimer.singleShot(0, lambda: self._show(scope))

    def _show(self, scope: str):
        dlg = CredentialDialog(scope, self.store.default_user(scope), self.parent_window)
        ok = dlg.exec() == CredentialDialog.Accepted
        if ok:
            u, p = dlg.values()
            self.store.set(scope, u, p)
            self.credentials_changed.emit()
        w = self.parent_window
        if w is not None:
            w.relayout_all()
        for cb in self._asking.pop(scope, []):
            cb(ok)

    def save_config_sections(self, patch: dict):
        """Bloqueante (chamar via runner). No modo demo apenas simula: nunca grava no hub.json."""
        if self.demo:
            import time
            time.sleep(0.4)
        else:
            from app.dev.fallbacks import save_config_sections
            save_config_sections(patch)
        for k, v in patch.items():
            self.config[k] = v
