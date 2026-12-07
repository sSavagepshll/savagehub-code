from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QCheckBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QHeaderView)

from app.ui.dialogs import ConfirmTypedDialog
from app.ui.pages.base import BasePage
from app.ui.widgets import Card

DEFAULTS = {"IntervaloMinutos": 5, "DiscoPctAviso": 80, "DiscoPctCritico": 90, "CpuPct": 90, "MemPct": 92,
            "CiclosParaAlertarCpuMem": 2, "AlertarEstacoesOffline": False, "Notificar": True}
SEC_DEFAULTS = {
    "Ativo": True, "VerificarProcessos": True, "VerificarShadowCopies": True, "VerificarRede": True,
    "VerificarRansomware": True, "VerificarContas": True, "VerificarAutenticacao": True,
    "VerificarServicosAnomalos": True, "VerificarDns": True,
    "LimiteFalhasLogon": 10, "LimiteRenamesRansomware": 20, "PastasRansomware": [], "ProcessosWhitelist": [],
}
SEC_CHECKS = [
    ("Ativo", "Ativar monitoramento automático de segurança nos ciclos de alerta"),
    ("VerificarProcessos", "Processos em tempo real (mimikatz, psexec, mineradores, cmdline)"),
    ("VerificarShadowCopies", "Shadow Copies + detecção de vssadmin / wbadmin / bcdedit"),
    ("VerificarRede", "Rede e conexões ativas (C2, LOLBins externas, portas suspeitas)"),
    ("VerificarRansomware", "Arquivos / ransomware (renames em massa, extensões e notas)"),
    ("VerificarContas", "Contas locais e grupos privilegiados (diff contra baseline)"),
    ("VerificarAutenticacao", "Autenticação (Security log: 4625, 4720, 4728, 4732, 1102, 4697)"),
    ("VerificarServicosAnomalos", "Serviços críticos de segurança e paradas anômalas (7031/7034/7045)"),
    ("VerificarDns", "DNS Client (domínios suspeitos, DGA, tunneling, NXDOMAIN)"),
]
SPINS = [("IntervaloMinutos", "Intervalo entre verificações", " min", 1, 1440),
         ("DiscoPctAviso", "Disco: aviso a partir de", " %", 1, 99),
         ("DiscoPctCritico", "Disco: crítico a partir de", " %", 1, 100),
         ("CpuPct", "CPU: alertar acima de", " %", 1, 100),
         ("MemPct", "Memória: alertar acima de", " %", 1, 100),
         ("CiclosParaAlertarCpuMem", "Ciclos consecutivos (CPU/memória)", "", 1, 20)]
BK_HEAD = ["Nome", "Caminho (pasta local do servidor ou UNC)", "Idade máx. (horas)", "Filtro (ex.: *.bak)"]
BK_KEYS = ["Nome", "Caminho", "MaxIdadeHoras", "Filtro"]


class ConfiguracoesPage(BasePage):
    title = "Configurações"
    subtitle = "Limiares, intervalo, notificações e camadas de segurança (gravadas em config\\hub.json)"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.b_save = QPushButton("Salvar configurações")
        self.b_save.setObjectName("primary")
        self.b_rev = QPushButton("Descartar alterações")
        self.actions.addWidget(self.b_rev)
        self.actions.addWidget(self.b_save)
        self.busy_widgets(self.b_save, self.b_rev)

        card = Card("Alertas")
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        self.spins: dict[str, QSpinBox] = {}
        for key, label, suf, lo, hi in SPINS:
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setSuffix(suf)
            s.setMinimumWidth(110)
            self.spins[key] = s
            form.addRow(label, s)
        self.chk_off = QCheckBox("Alertar quando uma estação ficar offline")
        self.chk_not = QCheckBox("Notificar na bandeja do Windows (incidentes novos)")
        form.addRow("", self.chk_off)
        form.addRow("", self.chk_not)
        card.lay.addLayout(form)
        self.body.addWidget(card)

        scard = Card("Segurança e Detecção de Ameaças")
        sform = QFormLayout()
        sform.setRowWrapPolicy(QFormLayout.WrapLongRows)
        sform.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        sform.setHorizontalSpacing(18)
        sform.setVerticalSpacing(8)
        self.sec_chks: dict[str, QCheckBox] = {}
        for key, label in SEC_CHECKS:
            cb = QCheckBox(label)
            self.sec_chks[key] = cb
            sform.addRow("", cb)
        self.sec_fail = QSpinBox()
        self.sec_fail.setRange(1, 10000)
        self.sec_fail.setSuffix(" falhas/h")
        self.sec_fail.setMinimumWidth(130)
        self.sec_ren = QSpinBox()
        self.sec_ren.setRange(1, 100000)
        self.sec_ren.setSuffix(" renames")
        self.sec_ren.setMinimumWidth(130)
        self.sec_paths = QLineEdit()
        self.sec_paths.setPlaceholderText("Ex.: D:\\Compartilhado; E:\\Dados (vazio = auto-detecta shares SMB)")
        self.sec_wl = QLineEdit()
        self.sec_wl.setPlaceholderText("Ex.: backup_tool.exe; agente.exe (separados por ;)")
        sform.addRow("Limite de falhas de logon (4625)", self.sec_fail)
        sform.addRow("Limite de renames (ransomware)", self.sec_ren)
        sform.addRow("Pastas monitoradas (ransomware)", self.sec_paths)
        sform.addRow("Whitelist de processos", self.sec_wl)
        scard.lay.addLayout(sform)
        self.body.addWidget(scard)

        acard = Card("Aparência")
        aform = QFormLayout()
        aform.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        aform.setHorizontalSpacing(18)
        self.anim_combo = QComboBox()
        self.anim_combo.addItem("Completo (3D, abertura, radar)", "completo")
        self.anim_combo.addItem("Reduzido (leve; ideal para acesso remoto)", "reduzido")
        self.anim_combo.setMinimumWidth(300)
        aform.addRow("Animações", self.anim_combo)
        anote = QLabel("Preferência deste computador; vale na hora, sem precisar salvar.")
        anote.setObjectName("muted")
        aform.addRow("", anote)
        acard.lay.addLayout(aform)
        self.body.addWidget(acard)
        self._sync_anim_combo()
        self.anim_combo.currentIndexChanged.connect(self._anim_changed)

        self.body.addStretch(1)

        self.b_save.clicked.connect(self.save)
        self.b_rev.clicked.connect(self.load)
        self.load()
        self._loaded = True

    # ---- animações (preferência local da máquina, fora do hub.json) ----
    def _sync_anim_combo(self):
        from app.ui import motion
        pref = motion.preference() or ("reduzido" if motion.level() == motion.REDUCED else "completo")
        self.anim_combo.blockSignals(True)
        self.anim_combo.setCurrentIndex(max(0, self.anim_combo.findData(pref)))
        self.anim_combo.blockSignals(False)

    def _anim_changed(self, _i):
        from app.ui import motion
        motion.set_preference(self.anim_combo.currentData())

    # ---- carregar ----
    def load(self):
        al = {**DEFAULTS, **(self.ctx.config.get("Alertas") or {})}
        for k, s in self.spins.items():
            try:
                s.setValue(int(al.get(k, DEFAULTS[k])))
            except (TypeError, ValueError):
                s.setValue(DEFAULTS[k])
        self.chk_off.setChecked(bool(al.get("AlertarEstacoesOffline")))
        self.chk_not.setChecked(bool(al.get("Notificar", True)))

        sc = {**SEC_DEFAULTS, **(self.ctx.config.get("Seguranca") or {})}
        for k, cb in self.sec_chks.items():
            cb.setChecked(bool(sc.get(k, SEC_DEFAULTS[k])))
        self.sec_fail.setValue(int(sc.get("LimiteFalhasLogon", 10)))
        self.sec_ren.setValue(int(sc.get("LimiteRenamesRansomware", 20)))
        self.sec_paths.setText("; ".join(sc.get("PastasRansomware") or []))
        self.sec_wl.setText("; ".join(sc.get("ProcessosWhitelist") or []))
        self.clear_error()

    # ---- montar patch ----
    def _patch(self):
        sp = {k: s.value() for k, s in self.spins.items()}
        if sp["DiscoPctAviso"] >= sp["DiscoPctCritico"]:
            raise ValueError("O limite de aviso do disco deve ser menor que o limite crítico.")
        al = {**sp, "AlertarEstacoesOffline": self.chk_off.isChecked(), "Notificar": self.chk_not.isChecked()}
        sc = {k: cb.isChecked() for k, cb in self.sec_chks.items()}
        sc["LimiteFalhasLogon"] = self.sec_fail.value()
        sc["LimiteRenamesRansomware"] = self.sec_ren.value()
        sc["PastasRansomware"] = [x.strip() for x in self.sec_paths.text().split(";") if x.strip()]
        sc["ProcessosWhitelist"] = [x.strip() for x in self.sec_wl.text().split(";") if x.strip()]
        return {"Alertas": al, "Seguranca": sc}

    def save(self):
        try:
            patch = self._patch()
        except ValueError as e:
            self.show_error(str(e))
            return
        old_al = {**DEFAULTS, **(self.ctx.config.get("Alertas") or {})}
        old_sc = {**SEC_DEFAULTS, **(self.ctx.config.get("Seguranca") or {})}
        ch = [f"Alertas.{k}: {old_al.get(k)} -> {v}" for k, v in patch["Alertas"].items() if old_al.get(k) != v]
        ch += [f"Seguranca.{k}: {old_sc.get(k)} -> {v}" for k, v in patch["Seguranca"].items() if old_sc.get(k) != v]
        if not ch:
            self.show_error("Nenhuma alteração para salvar.", "info")
            return
        dlg = ConfirmTypedDialog("Salvar configurações", "Estas alterações serão gravadas em config\\hub.json (uma cópia hub.json.bak é criada) "
                                 + ("[demonstração: nada é gravado de verdade]" if self.ctx.demo else "") + ".", ch,
                                 self.ctx.parent_window, "Salvar")
        if dlg.exec() != QDialog.Accepted:
            return
        self.run(self.ctx.save_config_sections, patch, on_ok=lambda _: self._saved(), interactive=False)

    def _saved(self):
        self.show_error("Configurações salvas." + (" (simulado no modo demonstração)" if self.ctx.demo else ""), "info")
        self.ctx.config_changed.emit()
        if self.ctx.alert_service:
            self.ctx.alert_service.reconfigure()
        self.load()
        self.show_error("Configurações salvas." + (" (simulado no modo demonstração)" if self.ctx.demo else ""), "info")
