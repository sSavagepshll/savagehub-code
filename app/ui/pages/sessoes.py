from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton

from app.ui.dialogs import ConfirmTypedDialog, MessageDialog
from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, fmt_dt, item, make_table

STATE = {"Active": ("Ativa", "ok"), "Disconnected": ("Desconectada", "warn"), "Idle": ("Ociosa", "muted"),
         "Listen": ("Escuta", "muted"), "Connected": ("Conectada", "ok")}


def fmt_idle(m: int) -> str:
    m = int(m or 0)
    return "--" if m <= 0 else (f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min")


PENDING_PT = {"message": "Enviando aviso...", "logoff": "Deslogando..."}


class SessoesPage(BasePage):
    title = "Sessões RDP"
    subtitle = "Usuários conectados ao servidor (área de trabalho remota)"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[dict] = []
        bar = FlowLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar por usuário ou estado...")
        self.filter.setClearButtonEnabled(True)
        self.b_ref = QPushButton("Atualizar")
        self.b_ref.setObjectName("primary")
        self.b_msg = QPushButton("Avisar usuário")
        self.b_off = QPushButton("Deslogar")
        self.b_off.setObjectName("danger")
        bar.addWidget(self.filter, 1)
        bar.addWidget(self.b_ref)
        bar.addSpacing(10)
        bar.addWidget(self.b_msg)
        bar.addWidget(self.b_off)
        self.body.addLayout(bar)
        self.table = make_table(["ID", "Usuário", "Estado", "Sessão", "Ocioso há", "Logon"], stretch_col=1, multi=True)
        self.body.addWidget(self.table, 3)
        self.sum = QLabel("")
        self.sum.setObjectName("muted")
        self.body.addWidget(self.sum)
        self.res_title = QLabel("Resultado da última ação")
        self.res_title.setObjectName("muted")
        self.res_title.hide()
        self.body.addWidget(self.res_title)
        self.res = make_table(["Sessão", "Usuário", "Resultado"], stretch_col=2)
        self.res.setMinimumHeight(110)
        self.res.setMaximumHeight(170)
        self.res.hide()
        self.body.addWidget(self.res, 1)
        self.b_ref.clicked.connect(self.refresh)
        self.b_msg.clicked.connect(self.message)
        self.b_off.clicked.connect(self.logoff)
        self.filter.textChanged.connect(lambda t: filter_rows(self.table, t))
        self.table.itemSelectionChanged.connect(self._sel)
        self._res: list[tuple] = []
        self.pending: dict[int, str] = {}  # id da sessão -> ação em andamento
        self._refreshing = False
        self._sel()

    def on_theme(self):
        self._render()
        self._render_res()

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        self.run(self.ctx.api.sessions_list, on_ok=self._set, lock=False,
                 on_fail=lambda _: setattr(self, "_refreshing", False))

    def _set(self, rows):
        self._refreshing = False
        self.rows = sorted(rows, key=lambda r: (r["state"] != "Active", r["user"].lower()))
        self._render()

    def _render(self):
        t = self.table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            txt, st = STATE.get(r["state"], (r["state"], "muted"))
            a = item(r["id"], align=Qt.AlignRight)
            a.setData(Qt.UserRole, r["id"])
            t.setItem(i, 0, a)
            t.setItem(i, 1, item(r["user"]))
            pend = self.pending.get(r["id"])
            if pend:
                txt, st = PENDING_PT[pend], "warn"
            t.setItem(i, 2, item(txt, st, dot=True))
            t.setItem(i, 3, item(r.get("session_name") or "--", "muted"))
            t.setItem(i, 4, item(fmt_idle(r.get("idle_min"))))
            t.setItem(i, 5, item(fmt_dt(r.get("logon_time"))))
        act = sum(1 for r in self.rows if r["state"] == "Active")
        self.sum.setText(f"{len(self.rows)} sessão(ões): {act} ativa(s), {len(self.rows) - act} desconectada(s)/ociosa(s)"
                         if self.rows else "Nenhum usuário conectado no momento.")
        filter_rows(t, self.filter.text())
        self._sel()

    def _selected(self) -> list[dict]:
        idx = {i.row() for i in self.table.selectionModel().selectedRows()}
        return [self.rows[i] for i in sorted(idx) if i < len(self.rows)]

    def _sel(self):
        n = len(self._selected())  # nunca travado globalmente: o controle é por sessão
        self.b_msg.setEnabled(n > 0)
        self.b_off.setEnabled(n > 0)

    def _render_res(self):
        self.res.setRowCount(len(self._res))
        for i, (sid, user, ok, err) in enumerate(self._res):
            self.res.setItem(i, 0, item(sid))
            self.res.setItem(i, 1, item(user))
            self.res.setItem(i, 2, item("Concluído" if ok else (err or "Falhou"), "ok" if ok else "bad", dot=True))
        self.res.setVisible(bool(self._res))
        self.res_title.setVisible(bool(self._res))

    def _show_res(self, sel, res):
        by = {r["id"]: r for r in res}
        for s in sel:  # acumula por sessão: ações concorrentes não se sobrescrevem
            row = (s["id"], s["user"], by.get(s["id"], {}).get("ok", False), by.get(s["id"], {}).get("error"))
            for i, old in enumerate(self._res):
                if old[0] == row[0]:
                    self._res[i] = row
                    break
            else:
                self._res.append(row)
        self._render_res()

    def _claim(self, sel, action):
        """Separa as sessões livres das ocupadas (avisa sobre as ocupadas)."""
        busy = [s for s in sel if s["id"] in self.pending]
        if busy:
            self.show_error(f"{len(busy)} sessão(ões) com ação em andamento foram ignoradas: "
                            + ", ".join(str(s["id"]) for s in busy[:5]), "info")
        return [s for s in sel if s["id"] not in self.pending]

    def _begin(self, sel, action):
        for s in sel:
            self.pending[s["id"]] = action
        self._render()

    def _release(self, sel, action):
        for s in sel:
            if self.pending.get(s["id"]) == action:
                del self.pending[s["id"]]

    def message(self):
        sel = self._claim(self._selected(), "message")
        if not sel:
            return
        dlg = MessageDialog("Avisar usuário", "A mensagem aparece na tela dos usuários selecionados: " +
                            ", ".join(s["user"] for s in sel[:4]) + ("..." if len(sel) > 4 else "") + ".",
                            self.ctx.parent_window, with_title=True)
        if dlg.exec() != QDialog.Accepted:
            return
        title, text, _ = dlg.values()
        sel = [s for s in sel if s["id"] not in self.pending]
        if not sel:
            return
        ids = [s["id"] for s in sel]
        self._begin(sel, "message")

        def fail(_):
            self._release(sel, "message")
            self._render()
        self.run(self.ctx.api.sessions_message, ids, title, text, lock=False, on_fail=fail,
                 on_ok=lambda res: (self._release(sel, "message"), self._show_res(sel, res), self._render()))

    def logoff(self):
        sel = self._claim([s for s in self._selected() if s["id"] != 0], "logoff")
        if not sel:
            self.show_error("Selecione ao menos uma sessão de usuário (a sessão 0 de serviços não pode ser deslogada).", "info")
            return
        dlg = ConfirmTypedDialog("Deslogar usuários", "Os usuários abaixo serão desconectados e perderão trabalho não salvo. "
                                 "Esta ação não pode ser desfeita.",
                                 [f"{s['user']}  (sessão {s['id']}, {STATE.get(s['state'], (s['state'],))[0].lower()})" for s in sel],
                                 self.ctx.parent_window, "Deslogar")
        if dlg.exec() != QDialog.Accepted:
            return
        sel = [s for s in sel if s["id"] not in self.pending]
        if not sel:
            return
        ids = [s["id"] for s in sel]
        self._begin(sel, "logoff")

        def ok(res):
            self._release(sel, "logoff")
            self._show_res(sel, res)
            self._refreshing = False
            self.refresh()

        def fail(_):
            self._release(sel, "logoff")
            self._render()
            self.refresh()
        self.run(self.ctx.api.sessions_logoff, ids, on_ok=ok, on_fail=fail, lock=False)
