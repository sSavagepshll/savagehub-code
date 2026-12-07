"""Execução assíncrona (QThreadPool) com callbacks na thread da UI."""
from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    success = Signal(object)
    error = Signal(object)
    finished = Signal()


class _Task(QRunnable):
    def __init__(self, fn: Callable, args: tuple, signals: _Signals) -> None:
        super().__init__()
        self.fn, self.args, self.signals = fn, args, signals

    def run(self) -> None:
        try:
            try:
                result = self.fn(*self.args)
            except BaseException as e:  # nunca derrubar o app
                self.signals.error.emit(e)
            else:
                self.signals.success.emit(result)
            finally:
                self.signals.finished.emit()
        except RuntimeError:
            pass  # app encerrando: os signals já foram destruídos


_LIVE: set[_Task] = set()  # mantém tarefas vivas até terminarem


def _safe(cb: Callable | None) -> Callable:
    def call(*a: Any) -> None:
        if cb is None:
            return
        try:
            cb(*a)
        except Exception:
            traceback.print_exc()
    return call


class AsyncRunner(QObject):
    """Roda funções bloqueantes em threads; callbacks rodam na thread do runner
    (a da UI), pois os signals pertencem a ela (conexão enfileirada)."""

    def __init__(self, parent: QObject | None = None, pool: QThreadPool | None = None) -> None:
        super().__init__(parent)
        self._pool = pool or QThreadPool.globalInstance()
        
    def submit(self, fn: Callable, *args: Any, on_success: Callable | None = None,
               on_error: Callable | None = None, on_finished: Callable | None = None) -> None:
        signals = _Signals()  # criado na thread da UI; sobrevive ao runner
        task = _Task(fn, args, signals)
        task.setAutoDelete(False)
        _LIVE.add(task)
        signals.success.connect(_safe(on_success))
        signals.error.connect(_safe(on_error))

        def done() -> None:
            _safe(on_finished)()
            _LIVE.discard(task)
            signals.deleteLater()

        signals.finished.connect(done)
        self._pool.start(task)
