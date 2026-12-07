"""Ações simultâneas: runner em paralelo e rastreamento por serviço."""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from app.core.async_runner import AsyncRunner

_app = QApplication.instance() or QApplication([])


def _pump(cond, timeout=5.0):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return cond()


def test_runner_executa_em_paralelo():
    r = AsyncRunner()
    barrier = threading.Barrier(2, timeout=3)  # só passa se as duas tarefas rodarem juntas
    done = []
    for i in range(2):
        r.submit(lambda: barrier.wait(), on_success=lambda _: done.append(1))
    assert _pump(lambda: len(done) == 2)


def test_servicos_pendente_por_item():
    from app.ui.pages.servicos import ServicosPage

    class Ctx:
        theme_changed = type("S", (), {"connect": lambda *a: None})()
        runner = AsyncRunner()
        api = None
    p = ServicosPage(Ctx())
    p.rows = [{"name": n, "status": "Stopped", "start_type": "Manual"} for n in ("A", "B")]
    p.refresh = lambda: None
    p.pending["A"] = "start"
    p._render()
    assert "Iniciando" in p.table.item(0, 1).text()
    p.table.selectAll()
    assert p.b_start.isEnabled()
    p._set_busy(+1, False)
    assert p.is_busy and p.b_start.isEnabled()
    p._set_busy(-1, False)
    p._done([{"name": "A", "action": "start", "before": "Stopped", "after": "Running", "error": None}])
    p._done([{"name": "B", "action": "stop", "before": "Running", "after": "Stopped", "error": None}])
    assert len(p.res_rows) == 2
