from __future__ import annotations

import csv

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSpinBox, QSplitter)

from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, item, make_table

LEVELS = ["Todos os níveis", "Crítico", "Erro", "Aviso", "Informação"]


def norm_level(s: str) -> tuple[str, str]:
    x = (s or "").lower()
    if "crit" in x or "crít" in x:
        return "Crítico", "bad"
    if "err" in x:
        return "Erro", "bad"
    if "warn" in x or "avis" in x:
        return "Aviso", "warn"
    return "Informação", "muted"


class LogsPage(BasePage):
    title = "Logs"
    subtitle = "Eventos do Windows no servidor"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.events: list[dict] = []
        bar = FlowLayout()
        self.src = QComboBox()
        for s in ctx.config.get("Logs", []):
            self.src.addItem(s["Nome"])
        self.hours = QSpinBox()
        self.hours.setRange(1, 720)
        self.hours.setValue(24)
        self.hours.setSuffix(" h")
        self.maxn = QSpinBox()
        self.maxn.setRange(50, 5000)
        self.maxn.setSingleStep(50)
        self.maxn.setValue(500)
        self.maxn.setSuffix(" ev.")
        self.hours.setMinimumWidth(80)
        self.maxn.setMinimumWidth(96)
        self.b_go = QPushButton("Consultar")
        self.b_go.setObjectName("primary")
        self.b_csv = QPushButton("Exportar CSV")
        self.b_csv.setEnabled(False)
        bar.addWidget(QLabel("Fonte"))
        bar.addWidget(self.src, 1)
        bar.addWidget(QLabel("Últimas"))
        bar.addWidget(self.hours)
        bar.addWidget(self.maxn)
        bar.addWidget(self.b_go)
        bar.addWidget(self.b_csv)
        self.body.addLayout(bar)
        bar2 = FlowLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por texto (provedor, ID, mensagem...)")
        self.filter.setClearButtonEnabled(True)
        self.level = QComboBox()
        self.level.addItems(LEVELS)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        bar2.addWidget(self.filter, 1)
        bar2.addWidget(self.level)
        bar2.addWidget(self.count)
        self.body.addLayout(bar2)
        sp = QSplitter(Qt.Vertical)
        sp.setChildrenCollapsible(False)
        self.table = make_table(["Data/hora", "Nível", "Log", "Provedor", "ID", "Mensagem"], stretch_col=5)
        self.table.horizontalHeader().setStretchLastSection(True)
        sp.addWidget(self.table)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setPlaceholderText("Selecione um evento para ver a mensagem completa.")
        self.detail.setMinimumHeight(100)
        sp.addWidget(self.detail)
        sp.setStretchFactor(0, 3)
        sp.setStretchFactor(1, 1)
        sp.setMinimumHeight(300)
        self.body.addWidget(sp, 1)
        self.busy_widgets(self.b_go)
        self.b_go.clicked.connect(self.refresh)
        self.b_csv.clicked.connect(self.export)
        self.hours.lineEdit().returnPressed.connect(self.refresh)
        self.maxn.lineEdit().returnPressed.connect(self.refresh)
        self.filter.textChanged.connect(self._filter)
        self.level.currentIndexChanged.connect(self._filter)
        self.table.itemSelectionChanged.connect(self._detail)

    def on_theme(self):
        self._render()

    def refresh(self):
        if self.src.count() == 0:
            self.show_error("Nenhuma fonte de log configurada em config\\hub.json.")
            return
        self.run(self.ctx.api.logs_query, self.src.currentIndex(), self.hours.value(), self.maxn.value(), on_ok=self._set)

    def _set(self, data):
        self.events = data.get("events", [])
        self._total = data.get("total", len(self.events))
        self._render()

    def _render(self):
        ev = self.events
        t = self.table
        t.setRowCount(len(ev))
        for i, e in enumerate(ev):
            lv, st = norm_level(e.get("level"))
            tm = str(e.get("time", "")).replace("T", " ")[:19]
            msg = (e.get("message") or "").replace("\r", " ").replace("\n", " ")
            t.setItem(i, 0, item(tm))
            t.setItem(i, 1, item(lv, st, dot=True))
            t.setItem(i, 2, item(e.get("log", ""), tooltip=e.get("log", "")))
            t.setItem(i, 3, item(e.get("provider", "")))
            t.setItem(i, 4, item(e.get("id", "")))
            t.setItem(i, 5, item(msg, tooltip=e.get("message", "")))
            t.item(i, 0).setData(Qt.UserRole, i)
        t.resizeColumnToContents(2) if False else None
        t.setColumnWidth(2, 90)
        self.b_csv.setEnabled(bool(ev))
        self._filter()

    def _filter(self):
        lv = self.level.currentText()

        def lvl_ok(r):
            if self.level.currentIndex() == 0:
                return True
            return self.table.item(r, 1).text().endswith(lv)
        filter_rows(self.table, self.filter.text(), lvl_ok)
        vis = sum(1 for r in range(self.table.rowCount()) if not self.table.isRowHidden(r))
        tot = getattr(self, "_total", len(self.events))
        self.count.setText(f"{vis} exibido(s) de {len(self.events)} (total no servidor: {tot})" if self.events else "")

    def _detail(self):
        r = self.table.currentRow()
        if r < 0 or r >= len(self.events):
            self.detail.clear()
            return
        e = self.events[self.table.item(r, 0).data(Qt.UserRole)]
        self.detail.setPlainText(f"{str(e.get('time', '')).replace('T', ' ')}  |  {e.get('level', '')}  |  {e.get('provider', '')}  |  ID {e.get('id', '')}\n"
                                 f"Log: {e.get('log', '')}\n\n{e.get('message', '')}")

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar logs", "logs.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["time", "log", "provider", "id", "level", "message"])
                for e in self.events:
                    w.writerow([e.get(k, "") for k in ("time", "log", "provider", "id", "level", "message")])
            self.show_error(f"{len(self.events)} evento(s) exportado(s) para {path}", "info")
        except OSError as ex:
            self.show_error(f"Não foi possível gravar o arquivo: {ex}")
