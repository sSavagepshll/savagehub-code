from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton

from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, fmt_ago, fmt_dt, item, make_table, sev_state

SEV = {"crit": "Crítico", "warn": "Aviso"}
STATE = {"open": ("Aberto", None), "ack": ("Reconhecido", "muted"), "resolved": ("Resolvido", "ok")}
CHECKS = {
    "hosts": "conectividade", "services": "serviços", "health": "saúde do servidor",
    "hosts.test": "conectividade", "services.status": "serviços", "server.health": "saúde do servidor",
    "security.processes": "processos", "security.shadows": "shadow copies", "security.network": "rede/C2",
    "security.ransomware": "ransomware", "security.accounts": "contas/grupos",
    "security.auth_events": "autenticação", "security.service_anomalies": "serviços anômalos",
    "security.dns": "DNS",
}
VIEWS = [("Ativos (abertos e reconhecidos)", "active"), ("Histórico (resolvidos)", "resolved"), ("Todos", "all")]


class AlertasPage(BasePage):
    title = "Alertas"
    subtitle = "Incidentes detectados pela verificação automática"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[dict] = []
        self.svc = ctx.alert_service
        bar = FlowLayout()
        self.view = QComboBox()
        for t, k in VIEWS:
            self.view.addItem(t, k)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar incidentes...")
        self.filter.setClearButtonEnabled(True)
        self.b_ack = QPushButton("Reconhecer selecionados")
        self.b_cred = QPushButton("Informar credencial do servidor")
        self.b_cred.hide()
        self.b_check = QPushButton("Verificar agora")
        self.b_check.setObjectName("primary")
        bar.addWidget(self.view)
        bar.addWidget(self.filter, 1)
        bar.addWidget(self.b_cred)
        bar.addWidget(self.b_ack)
        bar.addWidget(self.b_check)
        self.body.addLayout(bar)
        self.warn = QLabel()
        self.warn.setObjectName("banner")
        self.warn.setProperty("kind", "info")
        self.warn.setWordWrap(True)
        self.warn.hide()
        self.stat = QLabel("")
        self.stat.setObjectName("muted")
        self.stat.setWordWrap(True)
        self.body.addWidget(self.stat)
        self.body.addWidget(self.warn)
        self.table = make_table(["Gravidade", "Incidente", "Detalhe", "Desde", "Estado", "Reconhecido por"], stretch_col=2, multi=True)
        self.body.addWidget(self.table, 1)
        self.sum = QLabel("")
        self.sum.setObjectName("muted")
        self.body.addWidget(self.sum)
        self.busy_widgets(self.b_ack)
        self.view.currentIndexChanged.connect(self._render)
        self.filter.textChanged.connect(lambda t: filter_rows(self.table, t))
        self.b_ack.clicked.connect(self.ack)
        self.b_check.clicked.connect(self.check_now)
        self.b_cred.clicked.connect(lambda: ctx.request_credentials("servidor", lambda ok: ok and self.check_now()))
        self.table.itemSelectionChanged.connect(self._sel)
        if self.svc:
            self.svc.cycle_done.connect(self._cycle)
            self.svc.running_changed.connect(self._running)
        self._sel()

    def on_theme(self):
        self._render()

    def on_show(self):
        self.refresh()
        self._status()

    # ---- dados ----
    def refresh(self):
        self.run(lambda: self.ctx.store_db.incidents(None, 500), on_ok=self._set, interactive=False)

    def _set(self, rows):
        self.rows = rows
        self._render()

    def _visible(self):
        k = self.view.currentData()
        if k == "active":
            return [r for r in self.rows if r["state"] in ("open", "ack")]
        if k == "resolved":
            return [r for r in self.rows if r["state"] == "resolved"]
        return self.rows

    def _render(self, *_):
        rows = self._visible()
        t = self.table
        t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            st = sev_state(r["severity"])
            stxt, scol = STATE.get(r["state"], (r["state"], None))
            first = item(SEV.get(r["severity"], r["severity"]), st if r["state"] != "resolved" else "muted", dot=True)
            first.setData(Qt.UserRole, r["id"])
            t.setItem(i, 0, first)
            t.setItem(i, 1, item(r["title"]))
            t.setItem(i, 2, item(r.get("detail") or "", "muted", tooltip=r.get("detail") or None))
            t.setItem(i, 3, item(fmt_dt(r["ts"]), tooltip=fmt_ago(r["ts"])))
            when = f" ({fmt_dt(r['resolved_ts'])})" if r["state"] == "resolved" else ""
            t.setItem(i, 4, item(stxt + when, scol))
            t.setItem(i, 5, item(r.get("ack_by") or "", "muted"))
        active = [r for r in self.rows if r["state"] in ("open", "ack")]
        c = sum(1 for r in active if r["severity"] == "crit")
        self.sum.setText(f"{c} crítico(s) e {len(active) - c} aviso(s) ativos  |  {len(self.rows)} incidentes no histórico recente"
                         if self.rows else "Nenhum incidente registrado. Tudo certo por aqui.")
        filter_rows(t, self.filter.text())
        self._sel()

    def _sel(self):
        ids = self._selected_open()
        if not self.is_busy:
            self.b_ack.setEnabled(bool(ids))

    def on_busy(self, busy):
        if not busy:
            self._sel()

    def _selected_open(self):
        out = []
        vis = self._visible()
        for idx in self.table.selectionModel().selectedRows():
            if idx.row() < len(vis) and vis[idx.row()]["state"] == "open":
                out.append(vis[idx.row()]["id"])
        return out

    def ack(self):
        ids = self._selected_open()
        if not ids:
            return
        who = self.ctx.operator

        def work():
            for i in ids:
                self.ctx.store_db.ack_incident(i, who)
            return len(ids)
        self.run(work, on_ok=lambda n: (self.refresh(), self.svc and self.svc.refresh_counts()), interactive=False)

    # ---- serviço ----
    def check_now(self):
        if self.svc:
            self.svc.run_now()

    def _running(self, on):
        self.b_check.setEnabled(not on)
        self.b_check.setText("Verificando..." if on else "Verificar agora")
        self._status()

    def _cycle(self, res):
        self.refresh()
        self._status()

    def _status(self):
        res = self.svc.last_result if self.svc else None
        if not res:
            self.stat.setText("Nenhuma verificação concluída ainda nesta sessão.")
            self.warn.hide()
            self.b_cred.hide()
            return
        parts = [f"Última verificação: {fmt_dt(res.get('ts'), True)} ({fmt_ago(res.get('ts'))})"]
        chk = [CHECKS.get(c, c) for c in res.get("checked", [])]
        if chk:
            parts.append("verificado: " + ", ".join(chk))
        self.stat.setText("  |  ".join(parts))
        skipped = res.get("skipped") or []
        errs = res.get("errors") or []
        lines = []
        pend = False
        if skipped:
            pend = any("credencial" in str(s.get("reason", "")).lower() for s in skipped)
            lines.append("Verificação parcial: " + "; ".join(
                f"{CHECKS.get(s.get('check'), s.get('check'))} ({s.get('reason')})" for s in skipped)
                + ("  -  credencial do servidor pendente." if pend else ""))
        if errs:
            lines.append("Erros: " + "; ".join(map(str, errs[:3])))
        self.warn.setText(chr(10).join(lines))
        self.warn.setVisible(bool(lines))
        self.b_cred.setVisible(pend and not self.ctx.store.has("servidor"))
