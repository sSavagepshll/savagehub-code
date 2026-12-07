from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSplitter

from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, AdaptiveSplitter, item, make_table

ST = {"OK": ("Aplicado", "ok"), "PARCIAL": ("Parcial", "warn"), "OFFLINE": ("Offline", "bad"), "ERRO": ("Erro", "bad")}


def _origin_text(origem) -> str:
    """Mostra o caminho exato do hub.json e se o arquivo é encontrado (aceita extensão ausente)."""
    if not origem:
        return "Imagem de origem: (não configurada)"
    base = Path(str(origem))
    try:
        found = next((p for p in [base, *(base.with_name(base.name + e) for e in (".png", ".jpg", ".jpeg", ".bmp"))]
                      if p.is_file()), None)
    except OSError:
        found = None
    if found is None:
        return f"Imagem de origem: {origem}  ⚠ não encontrada a partir desta máquina"
    note = "" if found == base else f"  (usando {found.name})"
    return f"Imagem de origem: {origem}  ✔ encontrada{note}"


class WallpaperPage(BasePage):
    title = "Wallpaper"
    subtitle = "Aplicar o papel de parede padrão nas estações"
    _origin_ready = Signal(str)

    def _emit_origin(self, origem):
        text = _origin_text(origem)
        try:
            self._origin_ready.emit(text)
        except RuntimeError:
            pass  # página já destruída

    def __init__(self, ctx):
        super().__init__(ctx)
        wp = ctx.config.get("Wallpaper", {})
        origem = wp.get("Origem")
        # A checagem do caminho (UNC) pode bloquear por minutos se o compartilhamento não responder:
        # roda em segundo plano para não travar a abertura do app.
        self.src = QLabel(f"Imagem de origem: {origem}  (verificando...)" if origem else _origin_text(origem))
        self.src.setObjectName("muted")
        if origem:
            # Thread daemon (não o QThreadPool): se o SMB travar, não segura o fechamento do app.
            self._origin_ready.connect(self.src.setText)
            threading.Thread(target=lambda: self._emit_origin(origem), daemon=True).start()
        self.body.addWidget(self.src)
        bar = FlowLayout()
        self.b_all = QPushButton("Marcar todas")
        self.b_none = QPushButton("Desmarcar todas")
        self.b_apply = QPushButton("Aplicar nas selecionadas")
        self.b_apply.setObjectName("primary")
        self.cnt = QLabel("")
        self.cnt.setObjectName("muted")
        bar.addWidget(self.b_all)
        bar.addWidget(self.b_none)
        bar.addWidget(self.cnt, 1)
        bar.addWidget(self.b_apply)
        self.body.addLayout(bar)
        sp = AdaptiveSplitter(760)
        sp.setMinimumHeight(300)
        self.list = QListWidget()
        self.list.setMinimumWidth(150)
        self.list.setMinimumHeight(140)
        for e in ctx.config.get("Estacoes", []):
            excl = e.get("Wallpaper") is False
            it = QListWidgetItem(e["Nome"] + ("  (excluída)" if excl else ""))
            it.setData(Qt.UserRole, e["Nome"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if excl else Qt.Checked)
            self.list.addItem(it)
        sp.addWidget(self.list)
        self.res = make_table(["Estação", "Resultado", "Online", "Offline", "Detalhe"], stretch_col=4)
        sp.addWidget(self.res)
        sp.setStretchFactor(1, 3)
        self.body.addWidget(sp, 1)
        self.results: list[dict] = []
        self.pending: set[str] = set()  # estações com aplicação em andamento
        self.b_all.clicked.connect(lambda: self._setall(Qt.Checked))
        self.b_none.clicked.connect(lambda: self._setall(Qt.Unchecked))
        self.b_apply.clicked.connect(self.apply)
        self.list.itemChanged.connect(self._count)
        self._count()

    def on_show(self):
        self._loaded = True

    def on_theme(self):
        self._render()

    def _setall(self, st):
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(st)

    def _names(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def _count(self, *_):
        n = len(self._names())
        self.cnt.setText(f"{n} de {self.list.count()} estações selecionadas")
        self.b_apply.setEnabled(n > 0)  # nunca travado globalmente: o controle é por estação

    def apply(self):
        names = self._names()
        busy = [n for n in names if n in self.pending]
        names = [n for n in names if n not in self.pending]
        if busy:
            self.show_error(f"{len(busy)} estação(ões) com aplicação em andamento foram ignoradas: {', '.join(busy[:5])}"
                            + ("..." if len(busy) > 5 else ""), "info")
        if not names:
            return
        m = QMessageBox(self.window())
        m.setWindowTitle("Aplicar wallpaper")
        m.setIcon(QMessageBox.Question)
        m.setText(f"Aplicar o papel de parede em {len(names)} estação(ões)?")
        m.setInformativeText("A imagem será copiada e aplicada nas estações online. Estações offline serão ignoradas.")
        yes = m.addButton("Aplicar", QMessageBox.AcceptRole)
        m.addButton("Cancelar", QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is not yes:
            return
        names = [n for n in names if n not in self.pending]
        if not names:
            return
        self.pending.update(names)
        self.run(self.ctx.api.wallpaper_apply, names, lock=False,
                 on_fail=lambda _: self.pending.difference_update(names),
                 on_ok=lambda res: (self.pending.difference_update(names), self._done(res)))

    def _done(self, res):
        by = {r["name"]: r for r in self.results}  # acumula por estação
        by.update({r["name"]: r for r in res})
        self.results = list(by.values())
        self._render()
        bad = sum(1 for r in res if r["status"] != "OK")
        if bad:
            self.show_error(f"{bad} de {len(res)} estação(ões) não concluíram com sucesso.", "info")

    def _render(self):
        t = self.res
        t.setRowCount(len(self.results))
        for i, r in enumerate(self.results):
            txt, st = ST.get(r["status"], (r["status"], "muted"))
            t.setItem(i, 0, item(r["name"]))
            t.setItem(i, 1, item(txt, st, dot=True))
            t.setItem(i, 2, item(r.get("online", 0)))
            t.setItem(i, 3, item(r.get("offline", 0)))
            t.setItem(i, 4, item(r.get("detail", ""), tooltip=r.get("detail", "")))
