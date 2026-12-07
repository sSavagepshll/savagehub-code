"""Navegação completa por teclado (Tab, Shift+Tab, Enter, setas, Esc e auto-scroll de foco)."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QItemSelectionModel, QObject, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QLineEdit, QListWidget, QPlainTextEdit,
                               QPushButton, QScrollArea, QTableWidget, QTextEdit, QWidget)


def _scroll_parent(widget: QWidget) -> QScrollArea | None:
    p = widget.parentWidget()
    while p is not None:
        if isinstance(p, QScrollArea):
            return p
        p = p.parentWidget()
    return None


def _in_dialog(widget: QWidget) -> bool:
    w = widget.window()
    return isinstance(w, QDialog)


def configure_keyboard_tree(root: QWidget) -> None:
    """Ajusta políticas de foco e Tab em todos os widgets filhos para navegação fluida."""
    for sa in root.findChildren(QScrollArea):
        sa.setFocusPolicy(Qt.NoFocus)
        if sa.viewport() is not None:
            sa.viewport().setFocusPolicy(Qt.NoFocus)
    for tbl in root.findChildren(QTableWidget):
        tbl.setTabKeyNavigation(False)
    for ed in root.findChildren(QPlainTextEdit):
        ed.setTabChangesFocus(True)
    for ed in root.findChildren(QTextEdit):
        ed.setTabChangesFocus(True)
    for btn in root.findChildren(QPushButton):
        if btn.focusPolicy() != Qt.NoFocus:
            btn.setFocusPolicy(Qt.StrongFocus)
    for cb in root.findChildren(QCheckBox):
        cb.setFocusPolicy(Qt.StrongFocus)
    for cmb in root.findChildren(QComboBox):
        cmb.setFocusPolicy(Qt.StrongFocus)


class KeyboardNavFilter(QObject):
    """Filtro global de eventos de teclado para MainWindow e diálogos."""

    def __init__(self, main_window=None):
        super().__init__(main_window)
        self.main_window = main_window

    def eventFilter(self, obj, event):
        et = event.type()
        if et == QEvent.FocusIn and isinstance(obj, QWidget):
            sa = _scroll_parent(obj)
            if sa is not None:
                sa.ensureWidgetVisible(obj, 24, 32)
            return False

        if et != QEvent.KeyPress or not isinstance(obj, QWidget):
            return False

        key = event.key()
        mods = event.modifiers()
        is_enter = key in (Qt.Key_Return, Qt.Key_Enter)

        # Sidebar: setas Cima/Baixo navegam no menu lateral; Direita entra na página atual
        if isinstance(obj, QPushButton) and obj.objectName() == "nav" and self.main_window is not None:
            if key in (Qt.Key_Up, Qt.Key_Down) and not mods:
                self._move_sidebar(obj, -1 if key == Qt.Key_Up else 1)
                return True
            if key == Qt.Key_Right and not mods:
                self.main_window.focus_current_page()
                return True

        # Enter em qualquer QPushButton focado dispara o clique
        if isinstance(obj, QPushButton) and is_enter and not (mods & (Qt.ControlModifier | Qt.AltModifier)):
            if obj.isEnabled():
                obj.animateClick()
                return True

        # Enter em QCheckBox alterna o estado (além de Espaço)
        if isinstance(obj, QCheckBox) and is_enter and not mods:
            if obj.isEnabled():
                obj.toggle()
                return True

        # Enter em QComboBox abre o menu suspenso
        if isinstance(obj, QComboBox) and is_enter and not mods:
            if obj.isEnabled() and not obj.view().isVisible():
                obj.showPopup()
                return True

        # Enter em QListWidget com itens marcáveis (ex.: Wallpaper) marca/desmarca o item atual
        if isinstance(obj, QListWidget) and is_enter and not mods:
            it = obj.currentItem()
            if it is not None and bool(it.flags() & Qt.ItemIsUserCheckable):
                it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)
                return True

        # Enter em QTableWidget ativa a linha atual; Espaço em tabela multi-seleção alterna seleção da linha
        if isinstance(obj, QTableWidget) and not mods:
            idx = obj.currentIndex()
            if is_enter and idx.isValid():
                obj.doubleClicked.emit(idx)
                return True
            if key == Qt.Key_Space and idx.isValid() and obj.selectionMode() == QAbstractItemView.ExtendedSelection:
                obj.selectionModel().select(idx, QItemSelectionModel.Toggle | QItemSelectionModel.Rows)
                return True

        # Esc em campo de filtro fora de diálogo: limpa texto ou devolve foco à tabela
        if isinstance(obj, QLineEdit) and key == Qt.Key_Escape and not _in_dialog(obj):
            if obj.text():
                obj.clear()
                return True
            if self.main_window is not None:
                self.main_window.focus_current_table()
                return True

        return False

    def _move_sidebar(self, current: QPushButton, step: int) -> None:
        w = self.main_window
        btns = [b for b, _ in getattr(w, "navs", []) if b.isVisible() and b.isEnabled()]
        tb = getattr(w, "theme_btn", None)
        if tb is not None and tb.isVisible() and tb.isEnabled():
            btns.append(tb)
        if current not in btns or len(btns) < 2:
            return
        nxt = btns[(btns.index(current) + step) % len(btns)]
        nxt.setFocus(Qt.TabFocusReason)
