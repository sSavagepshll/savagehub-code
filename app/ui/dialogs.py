"""Diálogos: credencial e confirmação digitada."""
from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QListWidget,
                               QPushButton, QVBoxLayout, QHBoxLayout)

SCOPE_LABEL = {"servidor": "o servidor", "estacoes": "as estações de trabalho"}


class CredentialDialog(QDialog):
    def __init__(self, scope: str, user: str, parent=None, message: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("Credenciais necessárias")
        self.setModal(True)
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel("Autenticação necessária")
        t.setObjectName("h1")
        lay.addWidget(t)
        info = QLabel(message or f"Informe usuário e senha para acessar {SCOPE_LABEL.get(scope, scope)}. "
                      "A senha fica apenas na memória enquanto o aplicativo estiver aberto.")
        info.setWordWrap(True)
        info.setObjectName("sub")
        lay.addWidget(info)
        form = QFormLayout()
        form.setSpacing(10)
        self.user = QLineEdit(user)
        self.pwd = QLineEdit()
        self.pwd.setEchoMode(QLineEdit.Password)
        self.pwd.setPlaceholderText("Senha")
        form.addRow("Usuário", self.user)
        form.addRow("Senha", self.pwd)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = bb.button(QDialogButtonBox.Ok)
        self.ok.setText("Entrar")
        self.ok.setObjectName("primary")
        self.ok.setDefault(True)
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.pwd.textChanged.connect(self._chk)
        self.user.textChanged.connect(self._chk)
        self.user.returnPressed.connect(lambda: self.pwd.setFocus() if not self.pwd.text() else (self.ok.isEnabled() and self.accept()))
        self.pwd.returnPressed.connect(lambda: self.ok.isEnabled() and self.accept())
        self._chk()
        (self.pwd if user else self.user).setFocus()

    def _chk(self):
        self.ok.setEnabled(bool(self.user.text().strip() and self.pwd.text()))

    def values(self) -> tuple[str, str]:
        return self.user.text().strip(), self.pwd.text()


class ConfirmTypedDialog(QDialog):
    WORD = "CONFIRMAR"

    def __init__(self, title: str, text: str, items: list[str], parent=None, action_label="Confirmar"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel(title)
        t.setObjectName("h1")
        lay.addWidget(t)
        lb = QLabel(text)
        lb.setWordWrap(True)
        lay.addWidget(lb)
        from PySide6.QtCore import Qt
        lst = QListWidget()
        lst.addItems(items)
        lst.setMaximumHeight(150)
        lst.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(lst)
        lay.addWidget(QLabel(f"Para continuar, digite {self.WORD} abaixo:"))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(self.WORD)
        lay.addWidget(self.edit)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        self.go = QPushButton(action_label)
        self.go.setObjectName("danger")
        self.go.setEnabled(False)
        self.go.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.go.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(self.go)
        lay.addLayout(row)
        self.edit.textChanged.connect(lambda s: self.go.setEnabled(s.strip().upper() == self.WORD))
        self.edit.returnPressed.connect(lambda: self.go.isEnabled() and self.accept())
        self.edit.setFocus()


class MessageDialog(QDialog):
    """Pede título/texto de mensagem (e, opcionalmente, atraso em segundos)."""

    def __init__(self, title: str, intro: str, parent=None, with_title=False, with_delay=False, action_label="Enviar",
                 default_text="", default_delay=30):
        super().__init__(parent)
        from PySide6.QtGui import QKeySequence, QShortcut
        from PySide6.QtWidgets import QPlainTextEdit, QSpinBox
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        t = QLabel(title)
        t.setObjectName("h1")
        lay.addWidget(t)
        info = QLabel(intro)
        info.setWordWrap(True)
        info.setObjectName("sub")
        lay.addWidget(info)
        self.title_edit = QLineEdit("Aviso da TI")
        if with_title:
            lay.addWidget(QLabel("Título"))
            lay.addWidget(self.title_edit)
            self.title_edit.returnPressed.connect(lambda: self.text.setFocus())
        lay.addWidget(QLabel("Mensagem (Tab avança, Ctrl+Enter envia)"))
        self.text = QPlainTextEdit(default_text)
        self.text.setTabChangesFocus(True)
        self.text.setFixedHeight(90)
        lay.addWidget(self.text)
        self.delay = QSpinBox()
        self.delay.setRange(0, 3600)
        self.delay.setValue(default_delay)
        self.delay.setSuffix(" s")
        self.delay.setMinimumWidth(115)
        if with_delay:
            r = QHBoxLayout()
            r.addWidget(QLabel("Atraso antes de executar"))
            r.addWidget(self.delay)
            r.addStretch(1)
            lay.addLayout(r)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        self.go = QPushButton(action_label)
        self.go.setObjectName("primary")
        self.go.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.go.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(self.go)
        lay.addLayout(row)
        self.text.textChanged.connect(self._chk)
        for seq in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(seq), self, activated=lambda: self.go.isEnabled() and self.accept())
        self._chk()
        self.text.setFocus()

    def _chk(self):
        self.go.setEnabled(bool(self.text.toPlainText().strip()))

    def values(self):
        return self.title_edit.text().strip() or "Aviso da TI", self.text.toPlainText().strip(), self.delay.value()
