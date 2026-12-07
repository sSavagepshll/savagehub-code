"""Testes para timeout dinâmico de serviços e navegação completa por teclado."""
from __future__ import annotations

import os
import subprocess
import sys

from app.core.api import HubApi
from app.core.backend import Backend
from app.core.credentials import CredentialStore


def test_services_action_dynamic_timeout(monkeypatch):
    seen_timeouts: list[float | None] = []

    class SpyBackend(Backend):
        def call(self, command, params=None, credentials=None, operator=None, timeout=None):
            seen_timeouts.append(timeout)
            return []

    st = CredentialStore()
    st.set("servidor", "Administrator", "pw")
    api = HubApi(st, SpyBackend())

    api.services_action("start", ["NfeService"])
    api.services_action("restart", ["S1", "S2", "S3"])
    api.services_action("restart", [f"S{i}" for i in range(15)])
    api.services_status()

    assert seen_timeouts[0] == 180.0
    assert seen_timeouts[1] == 95.0 * 3 * 2 + 30.0
    assert seen_timeouts[2] == 930.0
    assert seen_timeouts[3] is None


def test_keyboard_navigation_and_dialogs():
    code = (
        "from PySide6.QtCore import Qt\n"
        "from PySide6.QtGui import QKeyEvent\n"
        "from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QTableWidget\n"
        "from app.main import build_context\n"
        "from app.ui.dialogs import ConfirmTypedDialog\n"
        "from app.ui.main_window import MainWindow\n"
        "app = QApplication([])\n"
        "ctx = build_context(demo=True)\n"
        "w = MainWindow(ctx)\n"
        "# 1. Todas as tabelas têm Tab liberado e QScrollArea sem foco\n"
        "assert all(not t.tabKeyNavigation() for t in w.findChildren(QTableWidget))\n"
        "assert all(ed.tabChangesFocus() for ed in w.findChildren(QPlainTextEdit))\n"
        "assert all(sa.focusPolicy() == Qt.NoFocus for sa in w.findChildren(QScrollArea))\n"
        "# 2. Enter em QPushButton aciona clique\n"
        "clicked = []\n"
        "btn = QPushButton('OK', w)\n"
        "btn.clicked.connect(lambda: clicked.append(1))\n"
        "ev = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)\n"
        "assert w._kb_filter.eventFilter(btn, ev) is True\n"
        "# 3. Enter em QCheckBox alterna estado\n"
        "cb = QCheckBox('Ativar', w)\n"
        "assert not cb.isChecked()\n"
        "assert w._kb_filter.eventFilter(cb, ev) is True\n"
        "assert cb.isChecked()\n"
        "# 4. Esc em QLineEdit limpa texto\n"
        "le = QLineEdit('filtro', w)\n"
        "esc = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)\n"
        "assert w._kb_filter.eventFilter(le, esc) is True\n"
        "assert le.text() == ''\n"
        "# 5. Ctrl+Tab alterna abas na página Segurança\n"
        "w.nav_to('Segurança')\n"
        "sec_page = w.stack.currentWidget()\n"
        "assert sec_page.tabs.currentIndex() == 0\n"
        "w._cycle_tab(1)\n"
        "assert sec_page.tabs.currentIndex() == 1\n"
        "# 6. ConfirmTypedDialog aceita com Enter após CONFIRMAR\n"
        "dlg = ConfirmTypedDialog('Teste', 'Texto', ['Item 1'], w)\n"
        "accepted = []\n"
        "dlg.accepted.connect(lambda: accepted.append(True))\n"
        "dlg.edit.setText('CONFIRMAR')\n"
        "assert dlg.go.isEnabled()\n"
        "dlg.edit.returnPressed.emit()\n"
        "assert accepted == [True]\n"
    )
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    proc = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr or proc.stdout
