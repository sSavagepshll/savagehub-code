"""Serviço de alertas: roda AlertEngine.run_cycle periodicamente (QTimer + AsyncRunner), sem bloquear a UI e sem pedir senha."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal


class AlertService(QObject):
    cycle_done = Signal(dict)        # resultado de run_cycle (ou {"errors": [...]})
    new_incidents = Signal(list)     # incidentes novos (para notificação na bandeja)
    counts_changed = Signal(dict)    # {"crit": n, "warn": n}
    running_changed = Signal(bool)

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.running = False
        self.last_result: dict | None = None
        self.last_ts: str | None = None
        self.counts = {"crit": 0, "warn": 0}
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.run_now)

    # ---- configuração ----
    def settings(self) -> dict:
        return self.ctx.config.get("Alertas", {}) or {}

    def interval_ms(self) -> int:
        try:
            m = float(self.settings().get("IntervaloMinutos", 5))
        except (TypeError, ValueError):
            m = 5
        return int(max(0.5, m) * 60_000)

    def start(self, first_delay_ms: int = 2500):
        self._timer.start(self.interval_ms())
        self.refresh_counts()
        QTimer.singleShot(first_delay_ms, self.run_now)

    def reconfigure(self):
        """Chamado após salvar as configurações."""
        eng = self.ctx.alerts
        if hasattr(eng, "config"):
            try:
                eng.config = self.ctx.config
            except Exception:
                pass
        self._timer.start(self.interval_ms())

    def stop(self):
        self._timer.stop()

    # ---- execução ----
    def refresh_counts(self):
        try:
            self.counts = self.ctx.store_db.count_open()
        except Exception:
            return
        self.counts_changed.emit(self.counts)

    def run_now(self):
        if self.running:
            return
        self.running = True
        self.running_changed.emit(True)
        self.ctx.runner.submit(self.ctx.alerts.run_cycle, on_success=self._ok, on_error=self._err, on_finished=self._fin)

    def _ok(self, res):
        res = dict(res or {})
        self.last_result = res
        self.last_ts = res.get("ts") or datetime.now().isoformat(timespec="seconds")
        self.refresh_counts()
        self.cycle_done.emit(res)
        new = res.get("new") or []
        if new:
            self.new_incidents.emit(new)

    def _err(self, e):
        msg = getattr(e, "message", "") or str(e) or "falha desconhecida"
        self.last_result = {"checked": [], "skipped": [], "new": [], "resolved": [], "errors": [msg],
                            "ts": datetime.now().isoformat(timespec="seconds")}
        self.last_ts = self.last_result["ts"]
        self.cycle_done.emit(self.last_result)

    def _fin(self):
        self.running = False
        self.running_changed.emit(False)
