from __future__ import annotations

import csv

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton

from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, fmt_ago, fmt_dt, item, make_table, parse_dt

STATUS = {"OK": ("Coletado", "ok"), "OFFLINE": ("Offline", "bad"), "ERRO": ("Coleta parcial", "warn"), None: ("Sem coleta", "muted")}
HEAD = ["Máquina", "Estado", "Fabricante / modelo", "RAM", "Sistema", "Usuário", "Defender", "Espaço livre C:", "Última coleta / visto"]


def _d(rec, *path, default=None):
    cur = rec.get("data") or {}
    for p in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(p)
    return default if cur is None else cur


def defender_txt(rec):
    df = _d(rec, "defender", default={}) or {}
    if df.get("enabled") is None:
        return "--", "muted"
    if not df["enabled"]:
        return "Desativado", "bad"
    age = df.get("signature_age_days")
    if age is None:
        return "Ativo", "ok"
    return (f"Ativo (sig. {age} d)", "ok" if age <= 3 else "warn")


def disk_c(rec):
    for d in _d(rec, "disks", default=[]) or []:
        if str(d.get("unit", "")).upper().startswith("C"):
            return d
    return None


class InventarioPage(BasePage):
    title = "Inventário"
    subtitle = "Hardware, sistema e proteção das estações (dados do último ciclo de coleta)"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[dict] = []
        bar = FlowLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por máquina, modelo, usuário...")
        self.filter.setClearButtonEnabled(True)
        self.b_sel = QPushButton("Coletar selecionadas")
        self.b_all = QPushButton("Coletar todas agora")
        self.b_all.setObjectName("primary")
        self.b_csv = QPushButton("Exportar CSV")
        for w in (self.filter,):
            bar.addWidget(w, 1)
        for b in (self.b_sel, self.b_all, self.b_csv):
            bar.addWidget(b)
        self.body.addLayout(bar)
        self.table = make_table(HEAD, stretch_col=2, multi=True)
        from PySide6.QtWidgets import QHeaderView
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Interactive)
        self.table.setColumnWidth(2, 190)
        self.body.addWidget(self.table, 3)
        self.sum = QLabel("")
        self.sum.setObjectName("muted")
        self.body.addWidget(self.sum)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(110)
        self.detail.setMaximumHeight(200)
        self.detail.setPlaceholderText("Selecione uma máquina para ver os detalhes.")
        self.body.addWidget(self.detail, 1)
        self.pending: set[str] = set()  # máquinas em coleta
        self._refreshing = False
        self.b_sel.clicked.connect(self.collect_sel)
        self.b_all.clicked.connect(self.collect_all)
        self.b_csv.clicked.connect(self.export)
        self.filter.textChanged.connect(lambda t: filter_rows(self.table, t))
        self.table.itemSelectionChanged.connect(self._sel)
        self._sel()

    def on_theme(self):
        self._render()

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        self.run(self._load, on_ok=self._set_guard, interactive=False, lock=False,
                 on_fail=lambda _: setattr(self, "_refreshing", False))

    def _load(self):
        return self.ctx.store_db.list_inventory()

    def _set_guard(self, rows):
        self._refreshing = False
        self._set(rows)

    def _merged(self, inv):
        by = {r["name"]: r for r in inv}
        names = [e["Nome"] for e in self.ctx.config.get("Estacoes", [])]
        out = [by.get(n) or {"name": n, "status": None, "collected_at": None, "last_seen": None, "detail": "", "data": {}} for n in names]
        out += [r for r in inv if r["name"] not in names]
        return out

    def _set(self, inv):
        self.rows = self._merged(inv)
        self._render()

    def _render(self):
        t = self.table
        sel = self._selected_names()
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            stxt, st = STATUS.get(r.get("status"), (r.get("status"), "muted"))
            have = bool(r.get("data"))
            model = " ".join(x for x in (_d(r, "manufacturer", default=""), _d(r, "model", default="")) if x) or "--"
            ram = _d(r, "ram_gb")
            osn = str(_d(r, "os", default="--")).replace("Microsoft ", "")
            dfs, dst = defender_txt(r)
            dc = disk_c(r)
            free = "--"
            fst = "muted"
            if dc and dc.get("total_gb"):
                pct = dc["free_gb"] / dc["total_gb"] * 100
                free = f"{dc['free_gb']:.0f} GB ({pct:.0f}%)"
                fst = "bad" if pct < 10 else ("warn" if pct < 20 else None)
            n = item(r["name"])
            n.setData(Qt.UserRole, r["name"])
            t.setItem(i, 0, n)
            t.setItem(i, 1, item(stxt, st, dot=True, tooltip=r.get("detail") or None))
            t.setItem(i, 2, item(model))
            t.setItem(i, 3, item(f"{ram:g} GB" if ram else "--"))
            t.setItem(i, 4, item(osn))
            t.setItem(i, 5, item(_d(r, "logged_user", default="--")))
            t.setItem(i, 6, item(dfs if have else "--", dst if have else "muted"))
            t.setItem(i, 7, item(free if have else "--", fst))
            if r.get("status") == "OK":
                when = fmt_dt(r.get("collected_at")) + "  (" + fmt_ago(r.get("collected_at")) + ")"
            elif r.get("last_seen"):
                when = "visto em " + fmt_dt(r["last_seen"]) + "  (" + fmt_ago(r["last_seen"]) + ")"
            else:
                when = "nunca coletada"
            if r["name"] in self.pending or "*" in self.pending:
                when = "coletando..."
            t.setItem(i, 8, item(when, None if r.get("status") == "OK" else "muted"))
        coll = sum(1 for r in self.rows if r.get("status") == "OK")
        off = sum(1 for r in self.rows if r.get("status") in ("OFFLINE", "ERRO"))
        self.sum.setText(f"{len(self.rows)} máquinas: {coll} coletadas, {off} offline/parciais (mostrando o último dado conhecido), "
                         f"{len(self.rows) - coll - off} sem coleta")
        self.b_csv.setEnabled(bool(self.rows))
        filter_rows(t, self.filter.text())
        if sel:
            for i, r in enumerate(self.rows):
                if r["name"] in sel:
                    t.selectRow(i)
        self._sel()

    # ---- seleção / detalhe ----
    def _selected_names(self) -> list[str]:
        idx = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.rows[i]["name"] for i in idx if i < len(self.rows)]

    def _sel(self):
        names = self._selected_names()
        self.b_sel.setEnabled(bool(names))  # nunca travado globalmente: o controle é por máquina
        if len(names) == 1:
            rec = next((r for r in self.rows if r["name"] == names[0]), None)
            self.detail.setPlainText(self._detail_text(rec) if rec else "")
        elif names:
            self.detail.setPlainText(f"{len(names)} máquinas selecionadas.")
        else:
            self.detail.setPlainText("")

    def _detail_text(self, r):
        stxt = STATUS.get(r.get("status"), (r.get("status"),))[0]
        L = [f"{r['name']}  -  {stxt}"]
        if r.get("detail"):
            L.append(f"Observação: {r['detail']}")
        if r.get("last_seen") and r.get("status") != "OK":
            L.append(f"Último dado válido: {fmt_dt(r['last_seen'])} ({fmt_ago(r['last_seen'])})")
        if not r.get("data"):
            L.append("Sem dados coletados. Use 'Coletar selecionadas'.")
            return "\n".join(L)
        g = lambda *p: _d(r, *p, default="--")  # noqa: E731
        L += [f"Equipamento: {g('manufacturer')} {g('model')}   |   Série: {g('serial')}",
              f"Processador: {g('cpu')}   |   Memória: {g('ram_gb')} GB",
              f"Sistema: {g('os')} (build {g('os_build')})   |   Último boot: {fmt_dt(g('last_boot'))}",
              f"Rede: IP {g('ip')}   |   MAC {g('mac')}   |   Usuário logado: {g('logged_user')}",
              f"Defender: {defender_txt(r)[0]}"]
        hf = _d(r, "last_hotfix")
        L.append(f"Última atualização do Windows: {hf['id']} em {fmt_dt(hf.get('installed_on'), True)}" if hf else
                 "Última atualização do Windows: --")
        for d in _d(r, "disks", default=[]) or []:
            L.append(f"Disco {d['unit']}: {d['free_gb']:.0f} GB livres de {d['total_gb']:.0f} GB")
        return "\n".join(L)

    # ---- coleta ----
    def collect_sel(self):
        names = self._selected_names()
        if names:
            self._collect(names)

    def collect_all(self):
        self._collect(None)

    def _collect(self, names):
        targets = list(names) if names else [r["name"] for r in self.rows]
        busy = [n for n in targets if n in self.pending]
        targets = [n for n in targets if n not in self.pending]
        if busy:
            self.show_error(f"{len(busy)} máquina(s) já em coleta foram ignoradas: {', '.join(busy[:5])}"
                            + ("..." if len(busy) > 5 else ""), "info")
        if not targets and (names or self.rows):
            return
        arg = targets or None  # sem linhas conhecidas: coleta tudo do config
        key = targets or ["*"]
        self.pending.update(key)
        self._render()

        def work():
            res = self.ctx.api.inventory_collect(arg)
            self.ctx.store_db.upsert_inventory(res)
            return self.ctx.store_db.list_inventory()

        def release():
            self.pending.difference_update(key)
        self.run(work, lock=False, on_fail=lambda _: (release(), self._render()),
                 on_ok=lambda rows: (release(), self._set(rows)))

    # ---- CSV ----
    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar inventário", "inventario.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Máquina", "Estado", "Fabricante", "Modelo", "Série", "CPU", "RAM (GB)", "Sistema", "Build", "Usuário",
                            "IP", "MAC", "Defender", "Último boot", "Disco C: livre (GB)", "Última coleta", "Visto por último"])
                for r in self.rows:
                    dc = disk_c(r)
                    w.writerow([r["name"], STATUS.get(r.get("status"), ("",))[0], _d(r, "manufacturer", default=""), _d(r, "model", default=""),
                                _d(r, "serial", default=""), _d(r, "cpu", default=""), _d(r, "ram_gb", default=""), _d(r, "os", default=""),
                                _d(r, "os_build", default=""), _d(r, "logged_user", default=""), _d(r, "ip", default=""),
                                _d(r, "mac", default=""), defender_txt(r)[0], _d(r, "last_boot", default=""),
                                f"{dc['free_gb']:.1f}" if dc else "", r.get("collected_at") or "", r.get("last_seen") or ""])
            self.show_error(f"Inventário exportado para {path}.", "info")
        except OSError as e:
            self.show_error(f"Não foi possível salvar o arquivo: {e}")
