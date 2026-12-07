from __future__ import annotations

import re
import subprocess
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton

from app.ui.dialogs import ConfirmTypedDialog, MessageDialog

from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, filter_rows, item, make_table

NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,63}$")


class EstacoesPage(BasePage):
    title = "Estações"
    subtitle = "Conectividade (ping e WinRM) do servidor e das estações"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows: list[dict] = []
        bar = FlowLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrar máquinas...")
        self.filter.setClearButtonEnabled(True)
        self.only_off = QPushButton("Somente com problema")
        self.only_off.setCheckable(True)
        self.b_ref = QPushButton("Testar novamente")
        self.b_ref.setObjectName("primary")
        self.b_ps = QPushButton("Abrir PS Remoting")
        self.sum = QLabel("")
        self.sum.setObjectName("muted")
        bar.addWidget(self.filter, 1)
        bar.addWidget(self.only_off)
        bar.addWidget(self.b_ref)
        bar.addWidget(self.b_ps)
        self.body.addLayout(bar)
        self.table = make_table(["Máquina", "Ping", "WinRM", "Estado"], stretch_col=3, multi=True)
        self.body.addWidget(self.table, 1)
        self.body.addWidget(self.sum)
        act = FlowLayout()
        lbl = QLabel("Ações nas selecionadas:")
        lbl.setObjectName("muted")
        act.addWidget(lbl)
        self.act_btns = {}
        for key, text, obj in (("restart", "Reiniciar", "danger"), ("shutdown", "Desligar", "danger"), ("message", "Enviar mensagem", ""),
                               ("gpupdate", "gpupdate", ""), ("spooler_restart", "Reiniciar spooler", "")):
            b = QPushButton(text)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(lambda _=False, k=key: self.station_action(k))
            act.addWidget(b)
            self.act_btns[key] = b
        act.addStretch(1)
        self.body.addLayout(act)
        self.res_title = QLabel("Resultado da última ação")
        self.res_title.setObjectName("muted")
        self.res_title.hide()
        self.body.addWidget(self.res_title)
        self.res = make_table(["Estação", "Ação", "Resultado", "Detalhe"], stretch_col=3)
        self.res.setMinimumHeight(110)
        self.res.setMaximumHeight(170)
        self.res.hide()
        self.body.addWidget(self.res)
        self._res: list[tuple] = []
        self.pending: dict[str, str] = {}  # estação -> ação em andamento
        self._refreshing = False
        self.table.itemSelectionChanged.connect(self._sel)
        self._sel()
        self.b_ref.clicked.connect(self.refresh)
        self.b_ps.clicked.connect(self.open_ps)
        self.filter.textChanged.connect(self._filter)
        self.only_off.toggled.connect(self._filter)
        self.table.doubleClicked.connect(lambda *_: self.open_ps())

    def on_theme(self):
        self._render()
        self._render_res()

    def _selected(self) -> list[str]:
        srv = str(self.ctx.config.get("Servidor", {}).get("Nome", "")).lower()
        idx = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.table.item(i, 0).text() for i in idx if self.table.item(i, 0).text().lower() != srv]

    def _sel(self):
        ok = bool(self._selected())  # nunca travado globalmente: o controle é por estação
        for b in self.act_btns.values():
            b.setEnabled(ok)

    def _render_res(self):
        self.res.setRowCount(len(self._res))
        for i, (n, a, st, d) in enumerate(self._res):
            self.res.setItem(i, 0, item(n))
            self.res.setItem(i, 1, item(a))
            self.res.setItem(i, 2, item({"OK": "Concluído", "OFFLINE": "Offline", "ERRO": "Erro"}.get(st, st),
                                         {"OK": "ok", "OFFLINE": "warn", "ERRO": "bad"}.get(st, "muted"), dot=True))
            self.res.setItem(i, 3, item(d or "", tooltip=d or None))
        self.res.setVisible(bool(self._res))
        self.res_title.setVisible(bool(self._res))

    def station_action(self, action: str):
        names = self._selected()
        if names:
            busy = [n for n in names if n in self.pending]
            names = [n for n in names if n not in self.pending]
            if busy:
                self.show_error(f"{len(busy)} estação(ões) com ação em andamento foram ignoradas: {', '.join(busy[:5])}"
                                + ("..." if len(busy) > 5 else ""), "info")
                if not names:
                    return
        if not names:
            self.show_error("Selecione ao menos uma estação (o servidor não é afetado por estas ações).", "info")
            return
        label = {"restart": "Reiniciar", "shutdown": "Desligar", "message": "Enviar mensagem", "gpupdate": "Atualizar políticas",
                 "spooler_restart": "Reiniciar spooler"}[action]
        text, delay = "", 30
        if action in ("restart", "shutdown"):
            verb = "reiniciadas" if action == "restart" else "desligadas"
            dlg = MessageDialog(f"{label} estações", f"As estações serão {verb} após o atraso; o usuário verá o aviso abaixo. "
                                "A ação pode ser cancelada com 'shutdown /a' no próprio computador durante o atraso.",
                                self.ctx.parent_window, with_delay=True, action_label="Continuar",
                                default_text="A TI vai " + ("reiniciar" if action == "restart" else "desligar") + " este computador. Salve seu trabalho.")
            if dlg.exec() != QDialog.Accepted:
                return
            _, text, delay = dlg.values()
            cd = ConfirmTypedDialog(f"{label} estações", f"Confirma {label.lower()} {len(names)} estação(ões) em {delay} s? "
                                    "Usuários podem perder trabalho não salvo.", names, self.ctx.parent_window, label)
            if cd.exec() != QDialog.Accepted:
                return
        elif action == "message":
            dlg = MessageDialog("Enviar mensagem", "A mensagem aparece na tela das estações selecionadas.", self.ctx.parent_window)
            if dlg.exec() != QDialog.Accepted:
                return
            _, text, _d = dlg.values()
        names = [n for n in names if n not in self.pending]  # podem ter ficado ocupadas durante os diálogos
        if not names:
            return
        for n in names:
            self.pending[n] = action

        def release():
            for n in names:
                if self.pending.get(n) == action:
                    del self.pending[n]
        self.run(self.ctx.api.stations_action, names, action, text, delay, lock=False,
                 on_fail=lambda _: release(),
                 on_ok=lambda res: (release(), self._show_res(label, res)))

    def _show_res(self, label, res):
        # acumula por (estação, ação): ações concorrentes não se sobrescrevem
        for r in res:
            row = (r["name"], label, r["status"], r.get("detail"))
            for i, old in enumerate(self._res):
                if old[:2] == row[:2]:
                    self._res[i] = row
                    break
            else:
                self._res.append(row)
        self._render_res()

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        self.run(self.ctx.api.test_hosts, on_ok=self._set, lock=False,
                 on_fail=lambda _: setattr(self, "_refreshing", False))

    def _set(self, rows):
        self._refreshing = False
        self.rows = rows
        self._render()

    def _render(self):
        t = self.table
        t.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            ok = r["ping"] and r["winrm"]
            st = "ok" if ok else ("warn" if r["ping"] else "bad")
            txt = "Online" if ok else ("Sem WinRM" if r["ping"] else "Offline")
            t.setItem(i, 0, item(r["name"]))
            t.setItem(i, 1, item("Responde" if r["ping"] else "Sem resposta", "ok" if r["ping"] else "bad", dot=True))
            t.setItem(i, 2, item("Disponível" if r["winrm"] else "Indisponível", "ok" if r["winrm"] else "bad", dot=True))
            t.setItem(i, 3, item(txt, st, dot=True))
        on = sum(1 for r in self.rows if r["ping"] and r["winrm"])
        self.sum.setText(f"{on} online de {len(self.rows)} máquinas" if self.rows else "")
        self._filter()

    def _filter(self, *_):
        filter_rows(self.table, self.filter.text(),
                    (lambda r: self.table.item(r, 3).text().strip("■ ").strip() != "Online") if self.only_off.isChecked() else None)

    def open_ps(self):
        r = self.table.currentRow()
        if r < 0:
            self.show_error("Selecione uma máquina na tabela para abrir o PS Remoting.", "info")
            return
        name = self.table.item(r, 0).text()
        if not NAME_RE.match(name):
            self.show_error("Nome de máquina inválido.")
            return
        if self.ctx.demo:
            self.show_error(f"Modo demonstração: abriria 'pwsh -NoExit -Command Enter-PSSession -ComputerName {name}'.", "info")
            return
        scope = "servidor" if name.lower() == str(self.ctx.config.get("Servidor", {}).get("Nome", "")).lower() else "estacoes"
        user = self.ctx.store.default_user(scope)
        cred = f"Get-Credential -UserName '{user}' -Message 'Credencial para {name}'" if user else "Get-Credential"
        cmd = f"Enter-PSSession -ComputerName {name} -Credential ({cred})"
        try:
            flags = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
            subprocess.Popen(["pwsh", "-NoExit", "-Command", cmd], creationflags=flags)
            self.clear_error()
        except OSError as e:
            self.show_error(f"Não foi possível abrir o PowerShell (pwsh): {e}")
