"""Tema centralizado: tokens de cor + QSS.

Linguagem visual: painel de controle industrial. Cantos retos, réguas finas, cantoneiras nos cartões,
títulos em Bahnschrift (DIN) e rótulos técnicos em monoespaçada. Nada de cantos arredondados.
"""
from __future__ import annotations

# Escuro: grafite quente + laranja de sinalização
DARK = {
    "bg": "#0d0d0c", "surface": "#151513", "surface2": "#1e1d1a", "border": "#2b2925", "line": "#45413a",
    "text": "#ece7dd", "muted": "#8b8478", "accent": "#ff5a1f", "accent_hover": "#ff7b47",
    "accent_text": "#0d0d0c", "ok": "#8fd47e", "warn": "#f2b632", "bad": "#ff4a4a",
    "ok_bg": "#142010", "warn_bg": "#241b06", "bad_bg": "#2a0f0e", "sel": "#2b1a10",
    "input": "#111110", "row_alt": "#121211",
}
# Claro: papel + tinta, mesmo laranja de sinalização
LIGHT = {
    "bg": "#eeebe3", "surface": "#f8f6f0", "surface2": "#e4e0d5", "border": "#cdc7b8", "line": "#1b1915",
    "text": "#1b1915", "muted": "#6a6357", "accent": "#e0480f", "accent_hover": "#bf3a08",
    "accent_text": "#ffffff", "ok": "#2c7a1c", "warn": "#9c6400", "bad": "#c0161b",
    "ok_bg": "#dde8d2", "warn_bg": "#f1e2bf", "bad_bg": "#f3d3cc", "sel": "#f4d6c4",
    "input": "#fbfaf6", "row_alt": "#f2efe7",
}
# Matrix: fósforo verde em preto
MATRIX = {
    "bg": "#000000", "surface": "#020502", "surface2": "#081108", "border": "#123a1c", "line": "#1f7a36",
    "text": "#8dff9f", "muted": "#3fae5a", "accent": "#00ff41", "accent_hover": "#5cff85",
    "accent_text": "#000000", "ok": "#00ff41", "warn": "#ffd400", "bad": "#ff4040",
    "ok_bg": "#031207", "warn_bg": "#161200", "bad_bg": "#190606", "sel": "#0b2412",
    "input": "#000000", "row_alt": "#030803",
}
FONT_SANS = '"Segoe UI", "Noto Sans", sans-serif'
FONT_HEAD = '"Bahnschrift", "Segoe UI", sans-serif'
FONT_MONO = '"Cascadia Mono", "Consolas", "Courier New", monospace'
FONTS = {"matrix": FONT_MONO, "dark": FONT_SANS, "light": FONT_SANS}
HEAD_FONTS = {"matrix": FONT_MONO, "dark": FONT_HEAD, "light": FONT_HEAD}
THEMES = {"matrix": MATRIX, "dark": DARK, "light": LIGHT}
ORDER = ["matrix", "dark", "light"]
LABELS = {"matrix": "Matrix", "dark": "Escuro", "light": "Claro"}
current_name = "matrix"
tokens = dict(MATRIX)


def set_theme(name: str) -> None:
    global current_name
    current_name = name
    tokens.clear()
    tokens.update(THEMES[name])


def c(key: str) -> str:
    return tokens[key]


def head_family() -> str:
    """Família (sem aspas) usada em títulos desenhados via QFont."""
    return "Cascadia Mono" if current_name == "matrix" else "Bahnschrift"


def mono_family() -> str:
    return "Cascadia Mono"


def state_color(state: str) -> str:
    """state: ok | warn | bad | muted"""
    return {"ok": c("ok"), "warn": c("warn"), "bad": c("bad")}.get(state, c("muted"))


def state_bg(state: str) -> str:
    return {"ok": c("ok_bg"), "warn": c("warn_bg"), "bad": c("bad_bg")}.get(state, c("surface2"))


def _check_png() -> str:
    """Gera (uma vez por cor) o ícone de marca de seleção (traço reto, sem pontas arredondadas)."""
    import pathlib
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
    col = c("accent_text")
    p = pathlib.Path(__file__).resolve().parents[1] / "assets" / f"check_sq_{col.lstrip('#')}.png"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        pm = QPixmap(32, 32)
        pm.fill(Qt.transparent)
        qp = QPainter(pm)
        qp.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(col), 4.5)
        pen.setCapStyle(Qt.SquareCap)
        pen.setJoinStyle(Qt.MiterJoin)
        qp.setPen(pen)
        qp.drawPolyline([QPointF(7, 17), QPointF(13, 23), QPointF(25, 9)])
        qp.end()
        pm.save(str(p))
    return p.as_posix()


def build_qss() -> str:
    t = tokens
    chk = _check_png()
    head = HEAD_FONTS[current_name]
    mono = FONT_MONO
    return f"""
* {{ font-family: {FONTS[current_name]}; font-size: 13px; }}
QMainWindow, QDialog, QWidget#root {{ background: {t['bg']}; color: {t['text']}; }}
QWidget {{ color: {t['text']}; }}
QScrollArea {{ background: {t['bg']}; border: none; }}
QStackedWidget, QWidget#page {{ background: {t['bg']}; }}
QLabel {{ background: transparent; }}
QLabel#h1 {{ font-family: {head}; font-size: 26px; font-weight: 600; color: {t['text']}; }}
QLabel#eyebrow {{ font-family: {mono}; font-size: 11px; color: {t['accent']}; }}
QLabel#sub, QLabel#muted {{ color: {t['muted']}; }}
QLabel#brand {{ font-family: {head}; font-size: 17px; font-weight: 700; color: {t['text']}; }}
QLabel#brandSub {{ font-family: {mono}; font-size: 10px; color: {t['muted']}; }}
QLabel#cardTitle {{ font-family: {mono}; color: {t['muted']}; font-size: 11px; }}
QLabel#cardValue {{ font-family: {head}; font-size: 38px; font-weight: 600; }}
QLabel#sectionTitle {{ font-family: {mono}; font-size: 11px; color: {t['muted']}; }}
QLabel#banner {{ background: {t['bad_bg']}; color: {t['bad']}; border: none; border-left: 3px solid {t['bad']};
    padding: 9px 14px; }}
QLabel#banner[kind="info"] {{ background: {t['warn_bg']}; color: {t['warn']}; border-left-color: {t['warn']}; }}
QScrollArea#sideScroll, QWidget#sideInner {{ background: {t['surface']}; border: none; }}
QFrame#sidebar {{ background: {t['surface']}; border: none; border-right: 1px solid {t['border']}; }}
QFrame#navIndicator {{ background: {t['accent']}; border: none; }}
QFrame#rule {{ background: {t['border']}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 0; }}
QFrame#card[state="bad"] {{ border-color: {t['bad']}; }}
QFrame#card[state="warn"] {{ border-color: {t['warn']}; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: 0; text-align: left;
    padding: 9px 14px 9px 16px; color: {t['muted']}; font-family: {head}; font-size: 14px; }}
QPushButton#nav:hover {{ background: {t['surface2']}; color: {t['text']}; }}
QPushButton#nav:checked {{ background: {t['sel']}; color: {t['text']}; font-weight: 600; }}
QPushButton#nav:focus {{ color: {t['accent']}; outline: none; }}
QPushButton {{ background: transparent; border: 1px solid {t['line']}; border-radius: 0;
    padding: 7px 16px; font-family: {head}; font-size: 13px; font-weight: 600; color: {t['text']}; }}
QPushButton:hover {{ border-color: {t['accent']}; color: {t['accent']}; background: {t['surface2']}; }}
QPushButton:pressed {{ background: {t['sel']}; }}
QPushButton:focus {{ border: 1px solid {t['accent']}; outline: none; }}
QPushButton:disabled {{ color: {t['muted']}; background: transparent; border-color: {t['border']}; }}
QPushButton#primary {{ background: {t['accent']}; border: 1px solid {t['accent']}; color: {t['accent_text']}; }}
QPushButton#primary:hover {{ background: {t['accent_hover']}; border-color: {t['accent_hover']}; color: {t['accent_text']}; }}
QPushButton#primary:pressed {{ background: {t['accent']}; }}
QPushButton#primary:focus {{ border: 1px solid {t['text']}; }}
QPushButton#primary:disabled {{ background: {t['surface2']}; color: {t['muted']}; border-color: {t['border']}; }}
QPushButton#danger {{ background: transparent; border-color: {t['bad']}; color: {t['bad']}; }}
QPushButton#danger:hover {{ background: {t['bad']}; color: {t['bg']}; }}
QPushButton#danger:focus {{ border: 1px solid {t['bad']}; background: {t['bad_bg']}; }}
QPushButton#danger:disabled {{ border-color: {t['border']}; color: {t['muted']}; background: transparent; }}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{ background: {t['input']}; border: 1px solid {t['border']};
    border-bottom: 1px solid {t['line']}; border-radius: 0; padding: 6px 8px;
    selection-background-color: {t['accent']}; selection-color: {t['accent_text']}; }}
QSpinBox {{ color: {t['text']}; }}
QSpinBox QLineEdit {{ border: none; background: transparent; padding: 0; margin: 0; color: {t['text']}; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; background: transparent; width: 16px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border-color: {t['border']}; border-bottom: 2px solid {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['line']}; border-radius: 0;
    selection-background-color: {t['sel']}; selection-color: {t['text']}; outline: 0; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QTableWidget, QListWidget {{ background: {t['surface']}; alternate-background-color: {t['row_alt']};
    border: 1px solid {t['border']}; border-radius: 0; gridline-color: transparent;
    selection-background-color: {t['sel']}; selection-color: {t['text']}; outline: 0; }}
QTableWidget:focus, QListWidget:focus {{ border: 1px solid {t['line']}; }}
QTableWidget::item {{ padding: 4px 8px; border: none; }}
QTableWidget::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
QListWidget::item {{ padding: 6px 8px; }}
QHeaderView {{ background: {t['surface']}; border: none; }}
QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none;
    border-bottom: 1px solid {t['line']}; padding: 9px 8px; font-family: {mono}; font-size: 11px; }}
QHeaderView::section:hover {{ color: {t['accent']}; }}
QTableCornerButton::section {{ background: {t['surface']}; border: none; }}
QProgressBar {{ background: {t['surface2']}; border: none; border-radius: 0; text-align: center; color: transparent; max-height: 6px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 0; }}
QProgressBar[state="ok"]::chunk {{ background: {t['ok']}; }}
QProgressBar[state="warn"]::chunk {{ background: {t['warn']}; }}
QProgressBar[state="bad"]::chunk {{ background: {t['bad']}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox:focus {{ color: {t['accent']}; outline: none; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {t['line']}; border-radius: 0; background: {t['input']}; }}
QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox:focus::indicator {{ border: 1px solid {t['accent']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({chk}); }}
QListWidget::indicator {{ width: 14px; height: 14px; border: 1px solid {t['line']}; border-radius: 0; background: {t['input']}; }}
QListWidget::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url({chk}); }}
QStatusBar {{ background: {t['surface']}; border-top: 1px solid {t['border']}; color: {t['muted']}; }}
QStatusBar QLabel {{ padding: 0 10px; font-family: {mono}; font-size: 11px; }}
QSplitter::handle {{ background: {t['bg']}; }}
QSplitter::handle:hover {{ background: {t['accent']}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 0; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 0; min-width: 30px; margin: 2px 0; }}
QScrollBar::handle:horizontal:hover {{ background: {t['accent']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['line']}; border-radius: 0; padding: 4px 6px; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['line']}; border-radius: 0; padding: 4px 0; }}
QMenu::item {{ padding: 6px 20px; }}
QMenu::item:selected {{ background: {t['sel']}; color: {t['accent']}; }}
QMessageBox {{ background: {t['bg']}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {t['line']}; border-radius: 0; background: {t['bg']}; top: -1px; padding: 10px 0 0 0; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; border: none; border-bottom: 2px solid transparent;
    border-radius: 0; padding: 8px 16px; margin-right: 2px; font-family: {head}; font-size: 13px; }}
QTabBar::tab:hover {{ color: {t['text']}; border-bottom-color: {t['border']}; }}
QTabBar::tab:focus {{ color: {t['accent']}; }}
QTabBar::tab:selected {{ color: {t['text']}; font-weight: 600; border-bottom: 2px solid {t['accent']}; }}
"""
