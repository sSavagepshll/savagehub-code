"""Ações simultâneas nas demais páginas: pendência por item, sem travar a página inteira."""
from __future__ import annotations

import time

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from app.core.async_runner import AsyncRunner

_app = QApplication.instance() or QApplication([])


class Ctx:
    theme_changed = type("S", (), {"connect": lambda *a: None})()
    runner = AsyncRunner()
    api = None
    config = {"Estacoes": [{"Nome": "PC1"}, {"Nome": "PC2"}], "Servidor": {"Nome": "SRV"}}
    parent_window = None


def _pump(cond, timeout=5.0):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return cond()


def test_sessoes_pendente_e_acumula():
    from app.ui.pages.sessoes import SessoesPage
    p = SessoesPage(Ctx())
    p.rows = [{"id": i, "user": f"u{i}", "state": "Active"} for i in (1, 2)]
    p.pending[1] = "logoff"
    p._render()
    assert "Deslogando" in p.table.item(0, 2).text()
    p.table.selectAll()
    p._set_busy(+1, False)
    assert p.b_off.isEnabled() and p.b_msg.isEnabled()
    p._set_busy(-1, False)
    p._show_res([p.rows[0]], [{"id": 1, "ok": True}])
    p._show_res([p.rows[1]], [{"id": 2, "ok": True}])
    assert len(p._res) == 2


def test_estacoes_acumula_por_estacao_e_acao():
    from app.ui.pages.estacoes import EstacoesPage
    p = EstacoesPage(Ctx())
    p._show_res("Reiniciar", [{"name": "PC1", "status": "OK"}])
    p._show_res("gpupdate", [{"name": "PC1", "status": "OK"}])
    p._show_res("Reiniciar", [{"name": "PC1", "status": "ERRO"}])
    assert len(p._res) == 2


def test_wallpaper_acumula_e_nao_trava():
    from app.ui.pages.wallpaper import WallpaperPage
    p = WallpaperPage(Ctx())
    p._done([{"name": "PC1", "status": "OK"}])
    p._done([{"name": "PC2", "status": "OK"}])
    p._set_busy(+1, False)
    assert p.b_apply.isEnabled() and len(p.results) == 2
    p._set_busy(-1, False)


def test_seguranca_scan_nao_duplica():
    from app.ui.pages.seguranca import SegurancaPage
    p = SegurancaPage(Ctx())
    calls = []
    p._scan("k", lambda: calls.append(1) or 1, on_ok=lambda r: None)
    p._scan("k", lambda: calls.append(1) or 1, on_ok=lambda r: None)
    assert _pump(lambda: not p._scanning) and len(calls) == 1
