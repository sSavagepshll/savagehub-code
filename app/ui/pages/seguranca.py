"""Tela de Segurança e Detecção de Ameaças (Processos, Shadow Copies, Rede, Ransomware, Contas, Auth/Serviços, DNS)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QLabel, QLineEdit, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from app.core.security import diff_accounts, diff_file_renames, diff_shadows
from app.ui.dialogs import ConfirmTypedDialog
from app.ui.pages.base import BasePage
from app.ui.widgets import FlowLayout, ResponsiveGrid, StatCard, filter_rows, fmt_dt, item, make_table

RISK_PT = {"crit": ("Crítico", "bad"), "warn": ("Aviso", "warn"), "ok": ("Normal", "ok"), "info": ("Info", "muted")}


def _risk_item(risk: str):
    txt, st = RISK_PT.get(str(risk or "ok").lower(), (str(risk), "muted"))
    return item(txt, st, dot=True)


class SegurancaPage(BasePage):
    title = "Segurança"
    subtitle = "Detecção em tempo real: processos, shadow copies, rede C2, ransomware, contas/grupos, autenticação e DNS"

    def __init__(self, ctx):
        super().__init__(ctx)
        self._data: dict[str, dict] = {}
        self.b_tab = QPushButton("Varrer aba atual")
        self.b_tab.setObjectName("primary")
        self.b_all = QPushButton("Varredura completa")
        self.actions.addWidget(self.b_tab)
        self.actions.addWidget(self.b_all)
        self._scanning: set = set()  # varreduras em andamento (evita duplicar a mesma)
        self._killing: set = set()  # (alvo, pid) com encerramento em andamento

        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)

        self._build_processes_tab()
        self._build_shadows_tab()
        self._build_network_tab()
        self._build_ransomware_tab()
        self._build_accounts_tab()
        self._build_auth_svc_tab()
        self._build_dns_tab()

        self.b_tab.clicked.connect(self.refresh)
        self.b_all.clicked.connect(self.scan_all)

    def _target_combo(self) -> QComboBox:
        cb = QComboBox()
        srv = self.ctx.config.get("Servidor", {}).get("Nome", "Server")
        cb.addItem(f"Servidor ({srv})", "servidor")
        for e in self.ctx.config.get("Estacoes", []):
            cb.addItem(e["Nome"], e["Nome"])
        return cb

    # ---- Aba 0: Processos (P1) ----
    def _build_processes_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        bar = FlowLayout()
        self.p_target = self._target_combo()
        self.p_filter = QLineEdit()
        self.p_filter.setPlaceholderText("Filtrar por nome, PID, usuário, cmdline...")
        self.p_filter.setClearButtonEnabled(True)
        self.p_only = QCheckBox("Apenas suspeitos")
        self.p_kill = QPushButton("Encerrar processo")
        self.p_kill.setObjectName("danger")
        self.p_kill.setEnabled(False)
        bar.addWidget(QLabel("Alvo"))
        bar.addWidget(self.p_target)
        bar.addWidget(self.p_filter, 1)
        bar.addWidget(self.p_only)
        bar.addWidget(self.p_kill)
        lay.addLayout(bar)
        self.p_sum = QLabel("Clique em 'Varrer aba atual' para inspecionar processos e linhas de comando.")
        self.p_sum.setObjectName("muted")
        lay.addWidget(self.p_sum)
        self.p_table = make_table(["Risco", "PID", "Processo", "Usuário", "RAM (MB)", "Motivo", "Linha de comando"], stretch_col=6)
        lay.addWidget(self.p_table, 1)
        self.p_filter.textChanged.connect(self._filter_procs)
        self.p_only.toggled.connect(self._filter_procs)
        self.p_table.itemSelectionChanged.connect(self._proc_sel)
        self.p_kill.clicked.connect(self._kill_proc)
        self.tabs.addTab(w, "Processos")

    def _proc_sel(self):
        r = self.p_table.currentRow()
        ok = r >= 0 and not self.p_table.isRowHidden(r) and self.p_table.item(r, 1) is not None
        if ok:
            ok = (self.p_target.currentData(), int(self.p_table.item(r, 1).text())) not in self._killing
        self.p_kill.setEnabled(ok)

    def _filter_procs(self):
        only = self.p_only.isChecked()
        filter_rows(self.p_table, self.p_filter.text(),
                    lambda r: (not only) or self.p_table.item(r, 0).data(Qt.UserRole) != "ok")
        self._proc_sel()

    def _kill_proc(self):
        r = self.p_table.currentRow()
        if r < 0:
            return
        pid = int(self.p_table.item(r, 1).text())
        name = self.p_table.item(r, 2).text()
        target = self.p_target.currentData()
        dlg = ConfirmTypedDialog(
            "Encerrar processo remoto",
            f"O processo {name} (PID {pid}) será encerrado à força em '{target}'. A ação será registrada na auditoria.",
            [f"{target} -> {name} (PID {pid})"], self.window(), "Encerrar",
        )
        if dlg.exec() != QDialog.Accepted:
            return
        key = (target, pid)
        if key in self._killing:
            return
        self._killing.add(key)
        self._proc_sel()

        def done():
            self._killing.discard(key)
            self._proc_sel()
        self.run(self.ctx.api.security_process_kill, pid, target, lock=False, on_fail=lambda _: done(),
                 on_ok=lambda res: (done(), self.show_error(f"Processo {res.get('name')} (PID {res.get('pid')}) encerrado.", "info"),
                                    self._scan_processes()))

    def _scan(self, key, fn, *args, on_ok):
        """Varredura sem travar a página; ignora pedido idêntico enquanto o anterior não terminou."""
        if key in self._scanning:
            return
        self._scanning.add(key)
        self.run(fn, *args, on_ok=lambda r: (self._scanning.discard(key), on_ok(r)), lock=False,
                 on_fail=lambda _: self._scanning.discard(key))

    def _scan_processes(self):
        target = self.p_target.currentData()
        wl = list((self.ctx.config.get("Seguranca") or {}).get("ProcessosWhitelist") or [])
        self._scan(("proc", target), self.ctx.api.security_processes, target, wl or None,
                   on_ok=lambda d: self.p_target.currentData() == target and self._render_processes(d))

    def _render_processes(self, data: dict):
        self._data["processes"] = data
        rows = data.get("processes") or []
        t = self.p_table
        t.setRowCount(len(rows))
        for i, p in enumerate(rows):
            rk = _risk_item(p.get("risk", "ok"))
            rk.setData(Qt.UserRole, p.get("risk", "ok"))
            t.setItem(i, 0, rk)
            t.setItem(i, 1, item(p.get("pid", "")))
            t.setItem(i, 2, item(p.get("name", ""), tooltip=p.get("path") or None))
            t.setItem(i, 3, item(p.get("user") or "-", "muted"))
            t.setItem(i, 4, item(p.get("mem_mb", 0), align=Qt.AlignRight))
            t.setItem(i, 5, item(p.get("reason") or "", "bad" if p.get("risk") == "crit" else ("warn" if p.get("risk") == "warn" else "muted")))
            cmd = p.get("cmdline") or p.get("path") or ""
            t.setItem(i, 6, item(cmd, tooltip=cmd or None))
        self.p_sum.setText(
            f"Host: {data.get('host', '?')}  |  Total: {data.get('total', 0)} processos  |  "
            f"Críticos: {data.get('crit_count', 0)}  |  Avisos: {data.get('warn_count', 0)}"
        )
        self._filter_procs()

    # ---- Aba 1: Shadow Copies (P2) ----
    def _build_shadows_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        grid = ResponsiveGrid(min_col=170, max_cols=4)
        self.sh_c_cnt = StatCard("Shadow Copies")
        self.sh_c_base = StatCard("Baseline")
        self.sh_c_vss = StatCard("Serviço VSS")
        self.sh_c_tamp = StatCard("Tamper / vssadmin")
        for c in (self.sh_c_cnt, self.sh_c_base, self.sh_c_vss, self.sh_c_tamp):
            grid.add(c)
        lay.addWidget(grid)
        bar = FlowLayout()
        self.sh_base_btn = QPushButton("Aceitar contagem atual como baseline")
        bar.addWidget(self.sh_base_btn)
        lay.addLayout(bar)
        lay.addWidget(QLabel("Shadow Copies existentes"))
        self.sh_table = make_table(["Data de criação", "Volume", "ID", "Máquina"], stretch_col=2)
        lay.addWidget(self.sh_table, 1)
        lay.addWidget(QLabel("Processos/Eventos de alteração (vssadmin, wbadmin, bcdedit, VolSnap)"))
        self.sh_ev = make_table(["Gravidade", "Origem", "Data/PID", "Detalhe"], stretch_col=3)
        lay.addWidget(self.sh_ev, 1)
        self.sh_base_btn.clicked.connect(self._accept_shadow_baseline)
        self.tabs.addTab(w, "Shadow Copies")

    def _scan_shadows(self):
        self._scan("shadows", self.ctx.api.security_shadows, on_ok=self._render_shadows)

    def _accept_shadow_baseline(self):
        d = self._data.get("shadows")
        if not d:
            return
        self.ctx.store_db.set_baseline("shadows", {"count": int(d.get("count") or 0), "ts": d.get("ts")})
        self.show_error("Baseline de Shadow Copies atualizado.", "info")
        self._render_shadows(d)

    def _render_shadows(self, data: dict):
        self._data["shadows"] = data
        base = self.ctx.store_db.get_baseline("shadows")
        d = diff_shadows(base["data"] if base else None, data)
        cnt = d["current_count"]
        self.sh_c_cnt.set(cnt, "cópias ativas", "bad" if d["dropped"] or cnt == 0 else "ok")
        btxt = str(d["baseline_count"]) if d["has_baseline"] else "--"
        self.sh_c_base.set(btxt, fmt_dt(base["updated_at"]) if base else "não definido", "muted")
        vss = data.get("vss_status") or "?"
        self.sh_c_vss.set(vss, f"swprv: {data.get('swprv_status') or '?'}", "bad" if d["vss_down"] else "ok")
        tcnt = len(d["tamper_processes"]) + len(data.get("tamper_events") or [])
        self.sh_c_tamp.set(tcnt, "alertas 24h" if tcnt else "nenhum sinal", "bad" if d["tamper_active"] else ("warn" if tcnt else "ok"))

        copies = data.get("copies") or []
        self.sh_table.setRowCount(len(copies))
        for i, c in enumerate(copies):
            self.sh_table.setItem(i, 0, item(fmt_dt(c.get("install_date"), True)))
            self.sh_table.setItem(i, 1, item(c.get("volume") or ""))
            self.sh_table.setItem(i, 2, item(c.get("id") or ""))
            self.sh_table.setItem(i, 3, item(c.get("originating") or "", "muted"))

        evs = []
        for p in (data.get("tamper_processes") or []):
            evs.append(("crit", f"Processo {p.get('name')}", f"PID {p.get('pid')}", p.get("cmdline") or ""))
        for e in (data.get("tamper_events") or []):
            evs.append((e.get("severity", "warn"), f"{e.get('log')} #{e.get('id')}", fmt_dt(e.get("time"), True), e.get("message") or ""))
        self.sh_ev.setRowCount(len(evs))
        for i, (sev, src, when, msg) in enumerate(evs):
            self.sh_ev.setItem(i, 0, _risk_item(sev))
            self.sh_ev.setItem(i, 1, item(src))
            self.sh_ev.setItem(i, 2, item(when))
            self.sh_ev.setItem(i, 3, item(msg, tooltip=msg or None))

    # ---- Aba 2: Rede / C2 (P3) ----
    def _build_network_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        bar = FlowLayout()
        self.n_target = self._target_combo()
        self.n_filter = QLineEdit()
        self.n_filter.setPlaceholderText("Filtrar IP, porta, processo...")
        self.n_filter.setClearButtonEnabled(True)
        self.n_only = QCheckBox("Apenas suspeitas / externas")
        bar.addWidget(QLabel("Alvo"))
        bar.addWidget(self.n_target)
        bar.addWidget(self.n_filter, 1)
        bar.addWidget(self.n_only)
        lay.addLayout(bar)
        self.n_sum = QLabel("Clique em 'Varrer aba atual' para listar conexões TCP ativas.")
        self.n_sum.setObjectName("muted")
        lay.addWidget(self.n_sum)
        self.n_table = make_table(["Risco", "Local", "Remoto", "Externo", "Estado", "PID", "Processo", "Motivo"], stretch_col=7)
        lay.addWidget(self.n_table, 1)
        self.n_filter.textChanged.connect(self._filter_net)
        self.n_only.toggled.connect(self._filter_net)
        self.tabs.addTab(w, "Rede / C2")

    def _filter_net(self):
        only = self.n_only.isChecked()
        filter_rows(self.n_table, self.n_filter.text(),
                    lambda r: (not only) or self.n_table.item(r, 0).data(Qt.UserRole) != "ok" or self.n_table.item(r, 3).text() == "Sim")

    def _scan_network(self):
        t = self.n_target.currentData()
        self._scan(("net", t), self.ctx.api.security_network, t,
                   on_ok=lambda d: self.n_target.currentData() == t and self._render_network(d))

    def _render_network(self, data: dict):
        self._data["network"] = data
        rows = data.get("connections") or []
        t = self.n_table
        t.setRowCount(len(rows))
        for i, c in enumerate(rows):
            rk = _risk_item(c.get("risk", "ok"))
            rk.setData(Qt.UserRole, c.get("risk", "ok"))
            t.setItem(i, 0, rk)
            t.setItem(i, 1, item(f"{c.get('local_addr')}:{c.get('local_port')}"))
            t.setItem(i, 2, item(f"{c.get('remote_addr')}:{c.get('remote_port')}"))
            t.setItem(i, 3, item("Sim" if c.get("is_external") else "Não", "warn" if c.get("is_external") else "muted"))
            t.setItem(i, 4, item(c.get("state", "")))
            t.setItem(i, 5, item(c.get("pid", "")))
            t.setItem(i, 6, item(c.get("process", ""), tooltip=c.get("path") or None))
            t.setItem(i, 7, item(c.get("reason") or "", "bad" if c.get("risk") == "crit" else ("warn" if c.get("risk") == "warn" else "muted")))
        self.n_sum.setText(
            f"Host: {data.get('host', '?')}  |  Total: {data.get('total', 0)}  |  "
            f"Estabelecidas: {data.get('established', 0)}  |  Externas: {data.get('external_count', 0)}  |  "
            f"Suspeitas: {data.get('suspicious_count', 0)}"
        )
        self._filter_net()

    # ---- Aba 3: Ransomware / Arquivos (P4) ----
    def _build_ransomware_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        grid = ResponsiveGrid(min_col=170, max_cols=4)
        self.r_c_ren = StatCard("Renames detectados")
        self.r_c_ext = StatCard("Extensões suspeitas")
        self.r_c_not = StatCard("Notas de resgate")
        self.r_c_chg = StatCard("Alterações recentes")
        for c in (self.r_c_ren, self.r_c_ext, self.r_c_not, self.r_c_chg):
            grid.add(c)
        lay.addWidget(grid)
        self.r_sum = QLabel("Pastas monitoradas são lidas de Seguranca.PastasRansomware (ou compartilhamentos SMB automaticamente).")
        self.r_sum.setObjectName("muted")
        self.r_sum.setWordWrap(True)
        lay.addWidget(self.r_sum)
        self.r_table = make_table(["Tipo", "Arquivo / Caminho", "Detalhe", "Modificado"], stretch_col=1)
        lay.addWidget(self.r_table, 1)
        self.tabs.addTab(w, "Ransomware")

    def _scan_ransomware(self):
        paths = list((self.ctx.config.get("Seguranca") or {}).get("PastasRansomware") or [])
        self._scan("ransom", self.ctx.api.security_ransomware, paths or None, 10, on_ok=self._render_ransomware)

    def _render_ransomware(self, data: dict):
        self._data["ransomware"] = data
        base = self.ctx.store_db.get_baseline("ransomware_files")
        lim = int((self.ctx.config.get("Seguranca") or {}).get("LimiteRenamesRansomware") or 20)
        d = diff_file_renames(base["data"] if base else None, data, lim)
        self.ctx.store_db.set_baseline("ransomware_files", {"file_snapshot": data.get("file_snapshot") or {}, "ts": data.get("ts")})
        self.r_c_ren.set(d["total_renames"], f"snapshot: {d['snapshot_rename_count']} | 4663: {d['audit_rename_events']}",
                         "bad" if d["exceeds_limit"] else ("warn" if d["total_renames"] > 0 else "ok"))
        self.r_c_ext.set(len(d["suspicious_extensions"]), "arquivos suspeitos", "bad" if d["suspicious_extensions"] else "ok")
        self.r_c_not.set(len(d["ransom_notes"]), "possíveis notas", "bad" if d["ransom_notes"] else "ok")
        self.r_c_chg.set(data.get("recent_changes", 0), f"últimos {data.get('window_min', 10)} min", "muted")
        paths = ", ".join(data.get("scanned_paths") or []) or "nenhuma pasta acessível"
        aud = "ativa (4663)" if data.get("auditing_enabled") else "inativa (usando diff por snapshot)"
        self.r_sum.setText(f"Pastas monitoradas: {paths}  |  Auditoria de arquivos: {aud}")

        rows = []
        for n in d["ransom_notes"]:
            rows.append(("crit", "Nota de resgate", n.get("path", ""), n.get("name", ""), fmt_dt(n.get("modified"), True)))
        for e in d["suspicious_extensions"]:
            rows.append(("crit", "Extensão suspeita", e.get("path", ""), e.get("ext", ""), fmt_dt(e.get("modified"), True)))
        for rn in d["snapshot_renames"]:
            rows.append(("warn", "Rename (snapshot)", rn.get("file", ""), f"{rn.get('from_ext')} -> {rn.get('to_ext')}", ""))
        for f in (data.get("sample_files") or [])[:40]:
            rows.append(("ok", "Alteração recente", f.get("path", ""), f"{f.get('size_kb', 0)} KB ({f.get('ext', '')})", fmt_dt(f.get("modified"), True)))
        self.r_table.setRowCount(len(rows))
        for i, (sev, kind, path, det, mod) in enumerate(rows):
            self.r_table.setItem(i, 0, item(kind, RISK_PT[sev][1], dot=True))
            self.r_table.setItem(i, 1, item(path, tooltip=path))
            self.r_table.setItem(i, 2, item(det, "muted"))
            self.r_table.setItem(i, 3, item(mod))

    # ---- Aba 4: Contas & Grupos (P5) ----
    def _build_accounts_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        bar = FlowLayout()
        self.a_sum = QLabel("Compara contas locais e grupos privilegiados com o baseline salvo no banco.")
        self.a_sum.setObjectName("muted")
        self.a_base_btn = QPushButton("Aceitar estado atual como baseline")
        self.a_base_btn.setEnabled(False)
        bar.addWidget(self.a_sum, 1)
        bar.addWidget(self.a_base_btn)
        lay.addLayout(bar)
        lay.addWidget(QLabel("Diferenças em relação ao baseline (backdoors / elevação de privilégio)"))
        self.a_diff = make_table(["Gravidade", "Tipo", "Detalhe"], stretch_col=2)
        self.a_diff.setMaximumHeight(160)
        lay.addWidget(self.a_diff)
        lay.addWidget(QLabel("Grupos privilegiados"))
        self.a_groups = make_table(["Grupo", "Membros"], stretch_col=1)
        self.a_groups.setMaximumHeight(170)
        lay.addWidget(self.a_groups)
        lay.addWidget(QLabel("Contas de usuário"))
        self.a_users = make_table(["Usuário", "Ativa", "Último logon", "Última senha", "Descrição"], stretch_col=4)
        lay.addWidget(self.a_users, 1)
        self.a_base_btn.clicked.connect(self._accept_accounts_baseline)
        self.tabs.addTab(w, "Contas & Grupos")

    def _scan_accounts(self):
        self._scan("accounts", self.ctx.api.security_accounts, on_ok=self._render_accounts)

    def _accept_accounts_baseline(self):
        data = self._data.get("accounts")
        if not data:
            return
        dlg = ConfirmTypedDialog(
            "Atualizar baseline de contas",
            "O estado atual de usuários e grupos privilegiados será gravado como referência confiável para os próximos alertas.",
            [f"{len(data.get('users') or [])} contas e {len(data.get('groups') or [])} grupos privilegiados"],
            self.window(), "Aceitar baseline",
        )
        if dlg.exec() != QDialog.Accepted:
            return
        self.ctx.store_db.set_baseline("accounts", {"users": data.get("users") or [], "groups": data.get("groups") or []})
        self.show_error("Baseline de contas e grupos atualizado.", "info")
        self._render_accounts(data)

    def _render_accounts(self, data: dict):
        self._data["accounts"] = data
        self.a_base_btn.setEnabled(True)
        base = self.ctx.store_db.get_baseline("accounts")
        if base is None:
            self.ctx.store_db.set_baseline("accounts", {"users": data.get("users") or [], "groups": data.get("groups") or []})
            base = self.ctx.store_db.get_baseline("accounts")
        d = diff_accounts(base["data"] if base else None, data)
        self.a_sum.setText(
            f"Host: {data.get('host', '?')}  |  Contas: {len(data.get('users') or [])}  |  "
            f"Grupos monitorados: {len(data.get('groups') or [])}  |  "
            f"Baseline: {fmt_dt(base['updated_at']) if base else 'novo'}  |  "
            + ("ALTERAÇÕES DETECTADAS!" if d["has_changes"] else "Nenhuma diferença em relação ao baseline.")
        )

        diffs = []
        for u in d["added_users"]:
            diffs.append(("crit", "Conta adicionada", u))
        for m in d["added_group_members"]:
            diffs.append(("crit", "Elevação de privilégio", f"{m['member']} adicionado em {m['group']}"))
        for u in d["enabled_users"]:
            diffs.append(("warn", "Conta habilitada", u))
        for u in d["disabled_users"]:
            diffs.append(("warn", "Conta desabilitada", u))
        for u in d["removed_users"]:
            diffs.append(("warn", "Conta removida", u))
        for m in d["removed_group_members"]:
            diffs.append(("warn", "Removido de grupo", f"{m['member']} removido de {m['group']}"))
        self.a_diff.setRowCount(len(diffs))
        for i, (sev, kind, det) in enumerate(diffs):
            self.a_diff.setItem(i, 0, _risk_item(sev))
            self.a_diff.setItem(i, 1, item(kind))
            self.a_diff.setItem(i, 2, item(det))

        groups = data.get("groups") or []
        self.a_groups.setRowCount(len(groups))
        for i, g in enumerate(groups):
            self.a_groups.setItem(i, 0, item(g.get("name", "")))
            mems = ", ".join(g.get("members") or []) or "(vazio)"
            self.a_groups.setItem(i, 1, item(mems, tooltip=mems))

        users = data.get("users") or []
        self.a_users.setRowCount(len(users))
        for i, u in enumerate(users):
            self.a_users.setItem(i, 0, item(u.get("name", "")))
            self.a_users.setItem(i, 1, item("Sim" if u.get("enabled") else "Não", "ok" if u.get("enabled") else "muted", dot=True))
            self.a_users.setItem(i, 2, item(fmt_dt(u.get("last_logon"), True) if u.get("last_logon") else "-"))
            self.a_users.setItem(i, 3, item(fmt_dt(u.get("password_last_set")) if u.get("password_last_set") else "-"))
            self.a_users.setItem(i, 4, item(u.get("description") or "", "muted"))

    # ---- Aba 5: Autenticação (Security) & Serviços Anômalos ----
    def _build_auth_svc_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        grid = ResponsiveGrid(min_col=170, max_cols=4)
        self.au_c_fail = StatCard("Falhas Logon (4625)")
        self.au_c_ev = StatCard("Eventos Security")
        self.au_c_sec = StatCard("Serviços Segurança")
        self.au_c_cr = StatCard("Paradas Anômalas")
        for c in (self.au_c_fail, self.au_c_ev, self.au_c_sec, self.au_c_cr):
            grid.add(c)
        lay.addWidget(grid)
        lay.addWidget(QLabel("Serviços críticos de segurança do Windows (Defender, EventLog, VSS, Firewall)"))
        self.au_sec_tbl = make_table(["Serviço", "Descrição", "Estado", "Início"], stretch_col=1)
        self.au_sec_tbl.setMaximumHeight(170)
        lay.addWidget(self.au_sec_tbl)
        lay.addWidget(QLabel("Eventos de Autenticação (Security) e Anomalias de Serviços (7031/7034/7045)"))
        self.au_tbl = make_table(["Gravidade", "Data/Hora", "ID", "Categoria / Serviço", "Mensagem"], stretch_col=4)
        lay.addWidget(self.au_tbl, 1)
        self.tabs.addTab(w, "Auth & Serviços")

    def _scan_auth_svc(self):
        def work():
            return {"auth": self.ctx.api.security_auth_events(24), "svc": self.ctx.api.security_service_anomalies(24)}
        self._scan("authsvc", work, on_ok=self._render_auth_svc)

    def _render_auth_svc(self, data: dict):
        self._data["auth_svc"] = data
        au = data.get("auth") or {}
        sv = data.get("svc") or {}
        lim = int((self.ctx.config.get("Seguranca") or {}).get("LimiteFalhasLogon") or 10)
        fl = int(au.get("failed_logons") or 0)
        self.au_c_fail.set(fl, "últimas 24h", "bad" if fl >= lim * 2 else ("warn" if fl >= lim else "ok"))
        self.au_c_ev.set(au.get("total", 0), "IDs críticos Security", "warn" if au.get("total") else "ok")

        sec_svcs = sv.get("security_services") or []
        down = sum(1 for x in sec_svcs if x.get("status") != "Running")
        self.au_c_sec.set(f"{len(sec_svcs) - down}/{len(sec_svcs)}", "em execução", "bad" if down else "ok")
        crashes = sv.get("unexpected_stops") or []
        installs = sv.get("new_services") or []
        self.au_c_cr.set(len(crashes) + len(installs), f"{len(crashes)} quedas | {len(installs)} novos",
                         "bad" if installs else ("warn" if crashes else "ok"))

        self.au_sec_tbl.setRowCount(len(sec_svcs))
        for i, s in enumerate(sec_svcs):
            ok = s.get("status") == "Running"
            self.au_sec_tbl.setItem(i, 0, item(s.get("name", "")))
            self.au_sec_tbl.setItem(i, 1, item(s.get("display", "")))
            self.au_sec_tbl.setItem(i, 2, item(s.get("status", ""), "ok" if ok else "bad", dot=True))
            self.au_sec_tbl.setItem(i, 3, item(s.get("start_type", ""), "muted"))

        rows = []
        for e in (sv.get("new_services") or []):
            rows.append(("crit", e.get("time"), e.get("id"), f"Novo serviço: {e.get('service')}", e.get("message") or ""))
        for e in (sv.get("unexpected_stops") or []):
            rows.append(("warn", e.get("time"), e.get("id"), f"Parada anômala: {e.get('service')}", e.get("message") or ""))
        for e in (au.get("events") or []):
            rows.append((e.get("severity", "info"), e.get("time"), e.get("id"), e.get("category") or "", e.get("message") or ""))
        self.au_tbl.setRowCount(len(rows))
        for i, (sev, tm, eid, cat, msg) in enumerate(rows):
            self.au_tbl.setItem(i, 0, _risk_item(sev))
            self.au_tbl.setItem(i, 1, item(fmt_dt(tm, True)))
            self.au_tbl.setItem(i, 2, item(eid))
            self.au_tbl.setItem(i, 3, item(cat))
            self.au_tbl.setItem(i, 4, item(msg, tooltip=msg or None))

    # ---- Aba 6: DNS ----
    def _build_dns_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        grid = ResponsiveGrid(min_col=170, max_cols=4)
        self.d_c_log = StatCard("Log DNS Client")
        self.d_c_q = StatCard("Consultas / Cache")
        self.d_c_susp = StatCard("Domínios suspeitos")
        self.d_c_nx = StatCard("NXDOMAIN")
        for c in (self.d_c_log, self.d_c_q, self.d_c_susp, self.d_c_nx):
            grid.add(c)
        lay.addWidget(grid)
        bar = FlowLayout()
        self.d_filter = QLineEdit()
        self.d_filter.setPlaceholderText("Filtrar domínio, IP, motivo...")
        self.d_filter.setClearButtonEnabled(True)
        self.d_only = QCheckBox("Apenas suspeitos")
        bar.addWidget(self.d_filter, 1)
        bar.addWidget(self.d_only)
        lay.addLayout(bar)
        self.d_table = make_table(["Risco", "Domínio", "Origem", "Dados / IP", "Motivo"], stretch_col=4)
        lay.addWidget(self.d_table, 1)
        self.d_filter.textChanged.connect(self._filter_dns)
        self.d_only.toggled.connect(self._filter_dns)
        self.tabs.addTab(w, "DNS")

    def _filter_dns(self):
        only = self.d_only.isChecked()
        filter_rows(self.d_table, self.d_filter.text(),
                    lambda r: (not only) or self.d_table.item(r, 0).data(Qt.UserRole) != "ok")

    def _scan_dns(self):
        self._scan("dns", self.ctx.api.security_dns, 24, on_ok=self._render_dns)

    def _render_dns(self, data: dict):
        self._data["dns"] = data
        en = bool(data.get("log_enabled"))
        self.d_c_log.set("Ativo" if en else "Desativado", "DNS-Client/Operational", "ok" if en else "warn")
        self.d_c_q.set(data.get("total_queries", 0), f"cache: {data.get('cache_count', 0)} entradas", "muted")
        sc = int(data.get("suspicious_count") or 0)
        self.d_c_susp.set(sc, "alertas de domínio", "bad" if sc else "ok")
        nx = int(data.get("nxdomain_count") or 0)
        self.d_c_nx.set(nx, "erros 9003", "warn" if nx >= 50 else "ok")

        rows = data.get("entries") or []
        self.d_table.setRowCount(len(rows))
        for i, e in enumerate(rows):
            rk = _risk_item(e.get("risk", "ok"))
            rk.setData(Qt.UserRole, e.get("risk", "ok"))
            self.d_table.setItem(i, 0, rk)
            self.d_table.setItem(i, 1, item(e.get("domain", "")))
            self.d_table.setItem(i, 2, item(e.get("source", ""), "muted"))
            self.d_table.setItem(i, 3, item(e.get("data") or "-"))
            self.d_table.setItem(i, 4, item(e.get("reason") or "", "bad" if e.get("risk") == "crit" else ("warn" if e.get("risk") == "warn" else "muted")))
        self._filter_dns()

    # ---- ciclo de vida ----
    def on_theme(self):
        if "processes" in self._data:
            self._render_processes(self._data["processes"])
        if "shadows" in self._data:
            self._render_shadows(self._data["shadows"])
        if "network" in self._data:
            self._render_network(self._data["network"])
        if "ransomware" in self._data:
            self._render_ransomware(self._data["ransomware"])
        if "accounts" in self._data:
            self._render_accounts(self._data["accounts"])
        if "auth_svc" in self._data:
            self._render_auth_svc(self._data["auth_svc"])
        if "dns" in self._data:
            self._render_dns(self._data["dns"])

    def refresh(self):
        idx = self.tabs.currentIndex()
        fns = [
            self._scan_processes,
            self._scan_shadows,
            self._scan_network,
            self._scan_ransomware,
            self._scan_accounts,
            self._scan_auth_svc,
            self._scan_dns,
        ]
        if 0 <= idx < len(fns):
            fns[idx]()

    def scan_all(self):
        self._scan_processes()
        self._scan_shadows()
        self._scan_network()
        self._scan_ransomware()
        self._scan_accounts()
        self._scan_auth_svc()
        self._scan_dns()
