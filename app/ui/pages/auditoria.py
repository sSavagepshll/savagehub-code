from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QComboBox, QPushButton

from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, item, make_table


class AuditoriaPage(BasePage):
    title = "Auditoria"
    subtitle = "Registro das ações executadas por esta central"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[dict] = []
        bar = FlowLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por usuário, ação, alvo, resultado...")
        self.filter.setClearButtonEnabled(True)
        self.limit = QComboBox()
        for n in (50, 100, 500, 1000):
            self.limit.addItem(f"Últimos {n}", n)
        self.limit.setCurrentIndex(1)
        self.b = QPushButton("Atualizar")
        self.b.setObjectName("primary")
        self.cnt = QLabel("")
        self.cnt.setObjectName("muted")
        bar.addWidget(self.filter, 1)
        bar.addWidget(self.limit)
        bar.addWidget(self.b)
        self.body.addLayout(bar)
        self.table = make_table(["Data/hora", "Usuário", "Host", "Ação", "Alvo", "Resultado", "Detalhe"], stretch_col=6)
        self.body.addWidget(self.table, 1)
        self.body.addWidget(self.cnt)
        self.busy_widgets(self.b)
        self.b.clicked.connect(self.refresh)
        self.filter.textChanged.connect(self._filter)

    def on_theme(self):
        self._render()

    def refresh(self):
        self.run(self.ctx.api.audit_read, self.limit.currentData(), on_ok=self._set)

    def _set(self, rows):
        self.rows = rows
        self._render()

    def _render(self):
        t = self.table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            res = str(r.get("result", ""))
            st = "ok" if res.upper() == "OK" else ("warn" if res.upper() == "PARCIAL" else "bad")
            t.setItem(i, 0, item(str(r.get("time", "")).replace("T", " ")[:19]))
            for c, k in ((1, "user"), (2, "host"), (3, "action"), (4, "target")):
                t.setItem(i, c, item(r.get(k, "")))
            t.setItem(i, 5, item(res, st, dot=True))
            t.setItem(i, 6, item(r.get("detail", ""), tooltip=r.get("detail", "")))
        self._filter()

    def _filter(self):
        filter_rows(self.table, self.filter.text())
        vis = sum(1 for r in range(self.table.rowCount()) if not self.table.isRowHidden(r))
        self.cnt.setText(f"{vis} registro(s) exibido(s)" if self.rows else "")
