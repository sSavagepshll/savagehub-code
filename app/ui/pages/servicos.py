from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton

from app.ui.dialogs import ConfirmTypedDialog
from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, item, make_table

STATUS = {
    "Running": ("Rodando", "ok"), "Stopped": ("Parado", "bad"), "Paused": ("Pausado", "warn"),
    "StartPending": ("Iniciando...", "warn"), "StopPending": ("Parando...", "warn"), "NotFound": ("Não encontrado", "muted"),
}
START = {"Automatic": "Automático", "Manual": "Manual", "Disabled": "Desabilitado"}
ACTION_PT = {"start": "Iniciar", "stop": "Parar", "restart": "Reiniciar"}
PENDING_PT = {"start": "Iniciando...", "stop": "Parando...", "restart": "Reiniciando..."}


class ServicosPage(BasePage):
    title = "Serviços"
    subtitle = "ERP e serviços auxiliares do servidor"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[dict] = []
        self.res_rows: list[dict] = []
        self.pending: dict[str, str] = {}  # serviço -> ação em andamento
        self._refreshing = False
        bar = FlowLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar serviços...")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda t: filter_rows(self.table, t))
        self.b_start = QPushButton("Iniciar")
        self.b_start.setObjectName("primary")
        self.b_stop = QPushButton("Parar")
        self.b_stop.setObjectName("danger")
        self.b_restart = QPushButton("Reiniciar")
        self.b_restart.setObjectName("danger")
        self.b_refresh = QPushButton("Atualizar")
        self.b_all = QPushButton("Selecionar todos")
        bar.addWidget(self.filter, 1)
        bar.addWidget(self.b_all)
        bar.addWidget(self.b_refresh)
        bar.addSpacing(10)
        for b in (self.b_start, self.b_stop, self.b_restart):
            bar.addWidget(b)
        self.body.addLayout(bar)
        self.table = make_table(["Serviço", "Estado", "Início", "Monitorado"], stretch_col=0, multi=True)
        self.body.addWidget(self.table, 3)
        self.sel_lbl = QLabel("Nenhum serviço selecionado")
        self.sel_lbl.setObjectName("muted")
        self.body.addWidget(self.sel_lbl)
        self.res_title = QLabel("Resultados das ações")
        self.res_title.setObjectName("muted")
        self.res_title.hide()
        self.body.addWidget(self.res_title)
        self.res = make_table(["Serviço", "Ação", "Antes", "Depois", "Resultado"], stretch_col=4)
        self.res.hide()
        self.res.setMinimumHeight(110)
        self.res.setMaximumHeight(190)
        self.body.addWidget(self.res, 2)
        self.b_refresh.clicked.connect(self.refresh)
        self.b_all.clicked.connect(self.table.selectAll)
        self.b_start.clicked.connect(lambda: self._act("start"))
        self.b_stop.clicked.connect(lambda: self._act("stop"))
        self.b_restart.clicked.connect(lambda: self._act("restart"))
        self.table.itemSelectionChanged.connect(self._sel)
        self._sel()

    def on_theme(self):
        self._render()
        self._render_res()

    def _sel(self):
        n = len(self._selected())
        self.sel_lbl.setText(f"{n} serviço(s) selecionado(s)" if n else "Nenhum serviço selecionado")
        for b in (self.b_start, self.b_stop, self.b_restart):
            b.setEnabled(n > 0)  # nunca travado globalmente: o controle é por serviço

    def _selected(self) -> list[str]:
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.table.item(r, 0).text() for r in rows if not self.table.isRowHidden(r)]

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        self.run(self.ctx.api.services_status, on_ok=self._set, lock=False,
                 on_fail=lambda _: setattr(self, "_refreshing", False))

    def _set(self, rows):
        self._refreshing = False
        self.rows = rows
        self._render()

    def _render(self):
        keep = set(self._selected())
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            txt, st = STATUS.get(r["status"], (r["status"], "muted"))
            pend = self.pending.get(r["name"])
            if pend:  # ação em andamento: sobrepõe o estado lido
                txt, st = PENDING_PT[pend], "warn"
            elif r["status"] == "Stopped" and not r.get("monitor", True):
                st = "warn"
            self.table.setItem(i, 0, item(r["name"]))
            self.table.setItem(i, 1, item(txt, st, dot=True))
            self.table.setItem(i, 2, item(START.get(r.get("start_type", ""), r.get("start_type", ""))))
            self.table.setItem(i, 3, item("Sim" if r.get("monitor", True) else "Não",
                                          None if r.get("monitor", True) else "muted"))
            if r["name"] in keep:
                self.table.selectRow(i)
        filter_rows(self.table, self.filter.text())
        self._sel()

    def _act(self, action: str):
        names = self._selected()
        if not names:
            return
        busy = [n for n in names if n in self.pending]
        names = [n for n in names if n not in self.pending]
        if busy:
            self.show_error(f"{len(busy)} serviço(s) com ação em andamento foram ignorados: {', '.join(busy[:5])}"
                            + ("..." if len(busy) > 5 else ""), "info")
        if not names:
            return
        if action in ("stop", "restart"):
            verb = "parar" if action == "stop" else "reiniciar"
            dlg = ConfirmTypedDialog(f"{ACTION_PT[action]} serviços",
                                     f"Você está prestes a {verb} {len(names)} serviço(s) em produção. "
                                     "Usuários podem ser afetados.", names, self.window(), ACTION_PT[action])
            if dlg.exec() != QDialog.Accepted:
                return
            names = [n for n in names if n not in self.pending]  # podem ter ficado ocupados durante o diálogo
            if not names:
                return
        for n in names:
            self.pending[n] = action
        self._render()

        def release():
            for n in names:
                if self.pending.get(n) == action:
                    del self.pending[n]

        def fail(_):
            release()
            self._render()
            self.refresh()

        self.run(self.ctx.api.services_action, action, names, on_ok=lambda res: (release(), self._done(res)),
                 on_fail=fail, lock=False)

    def _done(self, res):
        # acumula por (serviço, ação): ações concorrentes não se sobrescrevem
        for r in res:
            key = (r["name"], r["action"])
            for i, old in enumerate(self.res_rows):
                if (old["name"], old["action"]) == key:
                    self.res_rows[i] = r
                    break
            else:
                self.res_rows.append(r)
        self._render_res()
        bad = [r for r in res if r.get("error")]
        if bad:
            self.show_error(f"{len(bad)} de {len(res)} serviço(s) com erro. Veja o resultado abaixo.")
        self._refreshing = False
        self.refresh()

    def _render_res(self):
        res = self.res_rows
        self.res.setVisible(bool(res))
        self.res_title.setVisible(bool(res))
        self.res.setRowCount(len(res))
        for i, r in enumerate(res):
            b = STATUS.get(r["before"], (r["before"], "muted"))[0]
            a = STATUS.get(r["after"], (r["after"], "muted"))[0]
            self.res.setItem(i, 0, item(r["name"]))
            self.res.setItem(i, 1, item(ACTION_PT.get(r["action"], r["action"])))
            self.res.setItem(i, 2, item(b))
            self.res.setItem(i, 3, item(a))
            e = r.get("error")
            self.res.setItem(i, 4, item(e if e else "Concluído com sucesso", "bad" if e else "ok", dot=True, tooltip=e))
