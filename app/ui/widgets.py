"""Widgets reutilizáveis: ícones desenhados, cartões, barras, tabelas."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QProgressBar,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from app.ui import theme


def make_icon(kind: str, color: str, size: int = 20) -> QIcon:
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2, 2)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.SquareCap)
    pen.setJoinStyle(Qt.MiterJoin)
    p.setPen(pen)
    s = size
    m = s * 0.15
    if kind == "dashboard":
        w = (s - 2 * m - 3) / 2
        for i in range(2):
            for j in range(2):
                p.drawRect(QRectF(m + i * (w + 3), m + j * (w + 3), w, w))
    elif kind == "gear":
        p.drawEllipse(QRectF(s * .3, s * .3, s * .4, s * .4))
        import math
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(s / 2 + math.cos(a) * s * .26, s / 2 + math.sin(a) * s * .26),
                       QPointF(s / 2 + math.cos(a) * s * .42, s / 2 + math.sin(a) * s * .42))
    elif kind == "list":
        for i in range(3):
            y = s * (.25 + i * .25)
            p.drawPoint(QPointF(m + 1, y))
            p.drawLine(QPointF(m + 5, y), QPointF(s - m, y))
    elif kind == "monitor":
        p.drawRect(QRectF(m, m + 1, s - 2 * m, s * .5))
        p.drawLine(QPointF(s / 2, s * .69), QPointF(s / 2, s * .82))
        p.drawLine(QPointF(s * .32, s * .84), QPointF(s * .68, s * .84))
    elif kind == "image":
        p.drawRect(QRectF(m, m + 1, s - 2 * m, s - 2 * m - 2))
        p.drawPolyline(QPolygonF([QPointF(m + 1, s * .72), QPointF(s * .42, s * .45), QPointF(s * .6, s * .62),
                                  QPointF(s * .72, s * .52), QPointF(s - m - 1, s * .72)]))
        p.drawEllipse(QPointF(s * .67, s * .32), 1.4, 1.4)
    elif kind == "shield":
        p.drawPolygon(QPolygonF([QPointF(s / 2, m), QPointF(s - m, s * .25), QPointF(s - m, s * .52),
                                 QPointF(s / 2, s - m), QPointF(m, s * .52), QPointF(m, s * .25)]))
        p.drawPolyline(QPolygonF([QPointF(s * .34, s * .5), QPointF(s * .47, s * .62), QPointF(s * .68, s * .38)]))
    elif kind == "sun":
        import math
        p.drawEllipse(QRectF(s * .32, s * .32, s * .36, s * .36))
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(s / 2 + math.cos(a) * s * .3, s / 2 + math.sin(a) * s * .3),
                       QPointF(s / 2 + math.cos(a) * s * .42, s / 2 + math.sin(a) * s * .42))
    elif kind == "moon":
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(m + 1, m + 1, s - 2 * m - 2, s - 2 * m - 2))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(theme.c("surface"))))
        p.drawEllipse(QRectF(s * .4, m - 1, s * .55, s * .6))
    elif kind == "bell":
        path = QPainterPath()
        path.moveTo(m + 2, s * .68)
        path.cubicTo(m + 3, s * .6, m + 3, s * .5, m + 3.5, s * .4)
        path.cubicTo(m + 4, s * .2, s * .4, m, s / 2, m)
        path.cubicTo(s * .6, m, s - m - 4, s * .2, s - m - 3.5, s * .4)
        path.cubicTo(s - m - 3, s * .5, s - m - 3, s * .6, s - m - 2, s * .68)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(s * .4, s * .72, s * .2, s * .16), 180 * 16, 180 * 16)
    elif kind == "users":
        p.drawEllipse(QRectF(s * .33, m, s * .34, s * .34))
        p.drawArc(QRectF(m, s * .5, s - 2 * m, s * .8), 0, 180 * 16)
    elif kind == "server":
        for i in range(3):
            y = m + 1 + i * (s * .26)
            p.drawRect(QRectF(m, y, s - 2 * m, s * .2))
            p.drawPoint(QPointF(m + 4, y + s * .1))
    elif kind == "disk":
        p.drawEllipse(QRectF(m, m + 1, s - 2 * m, s * .26))
        p.drawLine(QPointF(m, m + 1 + s * .13), QPointF(m, s - m - 3))
        p.drawLine(QPointF(s - m, m + 1 + s * .13), QPointF(s - m, s - m - 3))
        p.drawArc(QRectF(m, s - m - 3 - s * .13, s - 2 * m, s * .26), 180 * 16, 180 * 16)
    elif kind == "sliders":
        for i in range(3):
            y = s * (.25 + i * .25)
            p.drawLine(QPointF(m, y), QPointF(s - m, y))
            p.setBrush(QBrush(QColor(theme.c("surface"))))
            p.drawEllipse(QPointF(s * (.3 + .2 * ((i * 2) % 3)), y), 2.2, 2.2)
            p.setBrush(Qt.NoBrush)
    elif kind == "refresh":
        p.drawArc(QRectF(m + 1, m + 1, s - 2 * m - 2, s - 2 * m - 2), 40 * 16, 270 * 16)
        p.drawPolyline(QPolygonF([QPointF(s - m - 2, m - 1), QPointF(s - m - 1, m + 4), QPointF(s - m - 6, m + 4)]))
    elif kind == "radar":
        p.drawEllipse(QRectF(m, m, s - 2 * m, s - 2 * m))
        p.drawEllipse(QRectF(s * .32, s * .32, s * .36, s * .36))
        p.drawLine(QPointF(s / 2, s / 2), QPointF(s - m - 1, m + 2))
        p.drawPoint(QPointF(s / 2, s / 2))
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def refresh_icon_pixmap_size():
    return 20


def paint_corners(w: QWidget, color: str, size: int = 9, thick: int = 2):
    """Cantoneiras em L nos 4 cantos (assinatura visual dos cartões)."""
    p = QPainter(w)
    draw_corners(p, w.width(), w.height(), color, size, thick)
    p.end()


def draw_corners(p: QPainter, width: int, height: int, color: str, size: int = 9, thick: int = 2):
    col = QColor(color)
    x0, y0, x1, y1 = 0, 0, width, height
    for (x, y, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        hx = x if dx > 0 else x - size
        vy = y if dy > 0 else y - size
        p.fillRect(hx, y if dy > 0 else y - thick, size, thick, col)
        p.fillRect(x if dx > 0 else x - thick, vy, thick, size, col)


class Card(QFrame):
    """Cartão: régua fina, cantoneiras em L e título técnico em monoespaçada."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._state = ""
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 14, 18, 16)
        self.lay.setSpacing(8)
        self.title = QLabel("// " + title.upper() if title else "")
        self.title.setObjectName("cardTitle")
        self.lay.addWidget(self.title)

    def set_state(self, state: str):
        """'' | ok | warn | bad: muda a cor das cantoneiras e da borda."""
        self._state = state or ""
        self.setProperty("state", self._state if self._state in ("warn", "bad") else "")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        col = theme.state_color(self._state) if self._state in ("warn", "bad") else theme.c("line")
        paint_corners(self, col)


class StatCard(Card):
    """Cartão com número grande (contagem animada) e legenda; régua lateral na cor do estado.

    better='up': número maior é melhor (ex.: online); 'down': maior é pior (ex.: offline).
    Ao mudar o valor numa atualização faz flip 3D; se piorou, a borda pisca na cor de alerta."""

    content_changed = Signal()

    def __init__(self, title: str, parent=None, better: str = "up"):
        super().__init__(title, parent)
        self.better = better
        self.value = QLabel("--")
        self.value.setObjectName("cardValue")
        self.note = QLabel("")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.lay.addWidget(self.value)
        self.lay.addWidget(self.note)
        self.lay.addStretch(1)
        self._shown = None
        self._vstate = "muted"
        self.setMinimumHeight(128)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)

    @staticmethod
    def change_kind(old, new) -> str:
        """'first' (sem valor numérico anterior) | 'same' | 'changed'."""
        if not isinstance(old, int) or isinstance(old, bool):
            return "first"
        return "same" if old == new else "changed"

    def _kind_for(self, new: int) -> str:
        """'first' | 'same' | 'better' | 'worse' considerando a direção do cartão."""
        k = self.change_kind(self._shown, new)
        if k != "changed":
            return k
        up = new > self._shown
        return "better" if up == (self.better == "up") else "worse"

    def _flash_worse(self):
        from PySide6.QtCore import QTimer
        prev = self._state
        self.set_state("bad")
        QTimer.singleShot(600, self, lambda: self.set_state(prev))

    def set(self, value, note="", state="muted"):
        self._last = (value, note, state)
        self._vstate = state
        self.value.setStyleSheet(f"color: {theme.state_color(state)}" if state != "muted" else "")
        self.note.setText(note)
        self.update()
        from app.ui import fx
        from PySide6.QtCore import QEasingCurve
        if isinstance(value, int) and not isinstance(value, bool):
            kind = self._kind_for(value)
            start = self._shown if isinstance(self._shown, int) else 0
            self._shown = value
            if start == value:
                self.value.setText(str(value))
            else:
                fx.tween(self, start, value, 650, lambda v: self.value.setText(str(int(round(v)))),
                         key="_fx_count", curve=QEasingCurve.OutExpo)
            if kind in ("better", "worse"):
                fx.flip_card(self)
                if kind == "worse":
                    self._flash_worse()
        else:
            self._shown = value
            self.value.setText(str(value))
        self.content_changed.emit()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._vstate in ("ok", "warn", "bad"):
            p = QPainter(self)
            p.fillRect(0, 18, 3, max(0, self.height() - 36), QColor(theme.state_color(self._vstate)))
            p.end()


def make_bar(value: float = 0, state: str = "") -> QProgressBar:
    b = QProgressBar()
    b.setRange(0, 100)
    b.setValue(int(value))
    b.setTextVisible(False)
    b.setFixedHeight(6)
    set_bar_state(b, state)
    return b


def set_bar_state(bar: QProgressBar, state: str):
    bar.setProperty("state", state)
    bar.style().unpolish(bar)
    bar.style().polish(bar)


def usage_state(pct: float) -> str:
    return "ok" if pct < 70 else ("warn" if pct < 90 else "bad")


class BarRow(QFrame):
    """Rótulo + barra + valor."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.setStyleSheet("QFrame{background:transparent;border:none}")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 2, 0, 2)
        v.setSpacing(4)
        top = QHBoxLayout()
        self.l = QLabel(label)
        self.r = QLabel("--")
        self.r.setObjectName("muted")
        top.addWidget(self.l)
        top.addStretch(1)
        top.addWidget(self.r)
        v.addLayout(top)
        self.bar = make_bar()
        v.addWidget(self.bar)

    def set(self, pct: float, text: str):
        from app.ui import fx
        fx.animate_value(self.bar, int(round(pct)))
        set_bar_state(self.bar, usage_state(pct))
        self.r.setText(text)


def loading_bar():
    """Barra de varredura animada (2 px) exibida enquanto a página carrega."""
    from app.ui.fx import ScanBar
    b = ScanBar()
    b.hide()
    return b


class HubTable(QTableWidget):
    """QTableWidget que pausa o ResizeToContents enquanto é preenchida.

    Com colunas em ResizeToContents, cada setItem numa tabela que JÁ tem conteúdo faz o Qt remedir todas
    as linhas da coluna (O(n²)): repreencher 336 processos na aba Segurança travava a UI por ~70 s.
    setRowCount() (chamado no início de todo preenchimento) põe as colunas em Interactive e agenda a
    restauração para o próximo ciclo do event loop, quando o preenchimento síncrono já terminou:
    as colunas são medidas uma única vez."""

    _saved_modes: list | None = None

    def setRowCount(self, rows: int) -> None:  # noqa: N802 (API Qt)
        if self._saved_modes is None:
            hh = self.horizontalHeader()
            self._saved_modes = [hh.sectionResizeMode(c) for c in range(self.columnCount())]
            for c, m in enumerate(self._saved_modes):
                if m == QHeaderView.ResizeToContents:
                    hh.setSectionResizeMode(c, QHeaderView.Interactive)
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self, self._restore_modes)
        super().setRowCount(rows)

    def _restore_modes(self) -> None:
        modes, self._saved_modes = self._saved_modes, None
        hh = self.horizontalHeader()
        for c, m in enumerate(modes or []):
            if c < self.columnCount() and m == QHeaderView.ResizeToContents:
                hh.setSectionResizeMode(c, m)


def make_table(headers: list[str], stretch_col: int | None = None, multi: bool = False) -> QTableWidget:
    t = HubTable(0, len(headers))
    t.setHorizontalHeaderLabels([h.upper() for h in headers])
    t.verticalHeader().hide()
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
    t.verticalHeader().setDefaultSectionSize(34)
    t.horizontalHeader().setHighlightSections(False)
    t.setWordWrap(False)
    t.setTabKeyNavigation(False)
    t.setTextElideMode(Qt.ElideRight)
    hh = t.horizontalHeader()
    hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    hh.setSectionResizeMode(QHeaderView.ResizeToContents)
    hh.setMinimumSectionSize(50)
    t.setMinimumHeight(180)
    if stretch_col is not None:
        hh.setSectionResizeMode(stretch_col, QHeaderView.Stretch)
    hh.setStretchLastSection(stretch_col is None)
    from app.ui.fx import TableSweep
    t._sweep = TableSweep(t)
    return t


def item(text, state: str | None = None, align=None, tooltip: str | None = None, dot: bool = False) -> QTableWidgetItem:
    it = QTableWidgetItem((("■  " if dot else "") + str(text)))
    if state:
        it.setForeground(QBrush(QColor(theme.state_color(state))))
    if align:
        it.setTextAlignment(align | Qt.AlignVCenter)
    if tooltip:
        it.setToolTip(tooltip)
    elif len(str(text)) > 24:
        it.setToolTip(str(text))
    return it


def filter_rows(table: QTableWidget, text: str, extra=None):
    """Oculta linhas que não contêm o texto (qualquer coluna). extra(row)->bool opcional."""
    text = text.strip().lower()
    for r in range(table.rowCount()):
        hit = not text
        if text:
            for c in range(table.columnCount()):
                it = table.item(r, c)
                if it and text in it.text().lower():
                    hit = True
                    break
        if hit and extra is not None:
            hit = extra(r)
        table.setRowHidden(r, not hit)


# ---------------------------------------------------------------- fase 2
from datetime import datetime  # noqa: E402

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtGui import QFont, QPainterPath  # noqa: E402
from PySide6.QtWidgets import QSizePolicy, QWidget  # noqa: E402


def parse_dt(s):
    try:
        return datetime.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def fmt_dt(s, with_date: bool = True) -> str:
    d = parse_dt(s)
    if not d:
        return "--"
    return d.strftime("%d/%m %H:%M") if with_date else d.strftime("%H:%M:%S")


def fmt_ago(s) -> str:
    d = parse_dt(s)
    if not d:
        return "--"
    sec = max(0, int((datetime.now() - d).total_seconds()))
    if sec < 90:
        return "agora há pouco"
    if sec < 3600:
        return f"há {sec // 60} min"
    if sec < 86400:
        return f"há {sec // 3600} h"
    return f"há {sec // 86400} d"


def sev_state(sev: str) -> str:
    return "bad" if sev == "crit" else "warn"


class TrendChart(QWidget):
    """Gráfico de linha simples (0-100 %) desenhado com QPainter. Pontos: [(datetime, valor)]."""

    def __init__(self, title: str, parent=None, limit: float | None = None):
        super().__init__(parent)
        self.title, self.limit = title, limit
        self.points: list[tuple[datetime, float]] = []
        self.hours = 24
        self._reveal = 1.0
        self._sig = None
        self._ring = 0.0
        self._allowed = True   # False com a janela minimizada/na bandeja
        self._ring_at = None   # posição do anel (px) no último desenho
        self._ring_col = None
        self._cache, self._cache_key = None, None   # base estática do gráfico (pixmap)
        self.setAttribute(Qt.WA_OpaquePaintEvent)  # pinta o retângulo todo: o Qt não repinta os pais
        self.setMinimumHeight(130)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        # anel no valor atual: 0..1 linear em laço (dente de serra), 1400 ms por ciclo
        from PySide6.QtCore import QVariantAnimation
        self._pulse = QVariantAnimation(self)
        self._pulse.setStartValue(0.0)
        self._pulse.setEndValue(1.0)
        self._pulse.setDuration(1400)
        self._pulse.setLoopCount(-1)
        self._pulse.valueChanged.connect(self._set_ring)

    def _set_ring(self, v):
        self._ring = float(v)
        if self._ring_at is not None:  # só a área do anel (raio máx. 9 px + traço)
            self.update(int(self._ring_at.x()) - 12, int(self._ring_at.y()) - 12, 24, 24)
        else:
            self.update()

    def set_points(self, pts, hours: int = 24):
        sig = (len(pts), pts[-1]) if pts else None
        changed = bool(pts) and sig != self._sig
        self._sig = sig
        self.points, self.hours = pts, hours
        if changed:  # dados novos: redesenha a linha
            self.replay()
        self._sync_pulse()
        self.update()

    def pulse_running(self) -> bool:
        from PySide6.QtCore import QAbstractAnimation
        return self._pulse.state() == QAbstractAnimation.Running

    def _sync_pulse(self):
        from app.ui import motion
        on = self._allowed and bool(self.points) and self.isVisible() and motion.level() == motion.FULL
        if on and not self.pulse_running():
            self._pulse.start()
        elif not on:
            self._pulse.stop()
            self._ring = 0.0

    def set_running(self, on: bool):
        self._allowed = on
        self._sync_pulse()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_pulse()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._sync_pulse()

    def replay(self):
        """Redesenha a linha da esquerda para a direita."""
        from app.ui import fx

        def setv(v):
            self._reveal = float(v)
            self.update()
        fx.tween(self, 0.0, 1.0, 900, setv, key="_fx_reveal")

    def sizeHint(self):
        return QSize(260, 150)

    def paintEvent(self, _):
        import time
        if self._reveal < 1.0:  # revelando: desenho direto (muda a cada quadro)
            self._render(self)
            return
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr, theme.current_name, self._sig, self.limit, self.hours,
               int(time.time() // 60))   # eixo do tempo anda: redesenha a base no máximo 1x/min
        if self._cache_key != key:
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            self._render(pm)
            self._cache, self._cache_key = pm, key
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        if self._ring_at is not None and self._ring_col is not None and self.pulse_running():
            p.setRenderHint(QPainter.Antialiasing)
            rc = QColor(self._ring_col)  # anel pulsante: raio 3→9 px, alpha 180→0
            rc.setAlpha(int(180 * (1 - self._ring)))
            p.setPen(QPen(rc, 1.4))
            p.setBrush(Qt.NoBrush)
            r = 3 + 6 * self._ring
            p.drawEllipse(self._ring_at, r, r)
            p.setPen(Qt.NoPen)
            p.setBrush(self._ring_col)
            p.drawRect(QRectF(self._ring_at.x() - 3, self._ring_at.y() - 3, 6, 6))
        p.end()

    def _render(self, dev):
        p = QPainter(dev)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(QRectF(0, 0, w, h), QColor(theme.c("surface")))
        p.setPen(QPen(QColor(theme.c("border")), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0.5, 0.5, w - 1, h - 1))
        draw_corners(p, w, h, theme.c("line"))
        f = QFont(theme.mono_family())
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(theme.c("muted")))
        p.drawText(QRectF(12, 8, w - 24, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   "// " + self.title.upper())
        L, R, T, B = 40, 14, 32, 22
        pw, ph = w - L - R, h - T - B
        if pw < 20 or ph < 20:
            p.end()
            return
        # grade em perspectiva: 6 linhas convergindo para um ponto de fuga 40 % acima do topo
        vx, vy = L + pw / 2, T - ph * 0.4
        gc = QColor(theme.c("line"))
        gc.setAlpha(25)
        p.setPen(QPen(gc, 1))
        for i in range(6):
            bx = L + pw * i / 5
            k = (T - vy) / (T + ph - vy)  # onde a linha cruza o topo da área
            p.drawLine(QPointF(bx, T + ph), QPointF(vx + (bx - vx) * k, T))
        for v in (0, 50, 100):
            y = T + ph * (1 - v / 100)
            p.setPen(QPen(QColor(theme.c("border")), 1, Qt.DotLine))
            p.drawLine(QPointF(L, y), QPointF(L + pw, y))
            p.setPen(QColor(theme.c("muted")))
            p.drawText(QRectF(0, y - 8, L - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v}%")
        now = datetime.now()
        span = self.hours * 3600.0
        for hh in range(0, self.hours + 1, 6):
            x = L + pw * (1 - hh / self.hours)
            p.setPen(QColor(theme.c("muted")))
            p.drawText(QRectF(x - 24, h - B + 4, 48, 14), Qt.AlignCenter, "agora" if hh == 0 else f"-{hh}h")
        if self.limit is not None:
            y = T + ph * (1 - self.limit / 100)
            p.setPen(QPen(QColor(theme.c("warn")), 1, Qt.DashLine))
            p.drawLine(QPointF(L, y), QPointF(L + pw, y))
        pts = []
        for d, v in self.points:
            x = L + pw * (1 - (now - d).total_seconds() / span)
            if x < L - 1:
                continue
            pts.append(QPointF(min(x, L + pw), T + ph * (1 - max(0.0, min(100.0, v)) / 100)))
        if not pts:
            self._ring_at = None
            p.setPen(QColor(theme.c("muted")))
            p.drawText(QRectF(L, T, pw, ph), Qt.AlignCenter, "Sem dados no período")
            p.end()
            return
        last = self.points[-1][1]
        col = QColor(theme.c("bad") if self.limit is not None and last >= self.limit else theme.c("accent"))
        path = QPainterPath(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        fill = QPainterPath(path)
        fill.lineTo(QPointF(pts[-1].x(), T + ph))
        fill.lineTo(QPointF(pts[0].x(), T + ph))
        fill.closeSubpath()
        # revelação progressiva: recorta até x = L + pw * reveal
        rx = L + pw * max(0.0, min(1.0, self._reveal))
        p.save()
        p.setClipRect(QRectF(0, 0, rx + 1, h))
        top = min(q.y() for q in pts)
        grad = QLinearGradient(QPointF(0, top), QPointF(0, T + ph))
        c0, c1 = QColor(col), QColor(col)
        c0.setAlpha(70)
        c1.setAlpha(0)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(1.0, c1)
        p.fillPath(fill, grad)
        pen = QPen(col, 1.6)
        pen.setJoinStyle(Qt.MiterJoin)
        p.setPen(pen)
        p.drawPath(path)
        p.restore()
        if self._reveal < 1.0:  # cursor de varredura
            cur = QColor(col)
            cur.setAlpha(140)
            p.fillRect(QRectF(rx, T, 1, ph), cur)
        else:
            self._ring_at, self._ring_col = QPointF(pts[-1]), QColor(col)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawRect(QRectF(pts[-1].x() - 3, pts[-1].y() - 3, 6, 6))
        f2 = QFont(theme.head_family())
        f2.setPixelSize(15)
        f2.setBold(True)
        p.setFont(f2)
        p.setPen(col)
        p.drawText(QRectF(w - 110, 6, 98, 20), Qt.AlignRight | Qt.AlignVCenter, f"{last:.0f}%")
        p.end()


class SevBadge(QLabel):
    """Etiqueta quadrada com o número de incidentes críticos; pulsa enquanto houver algum."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedHeight(18)
        self.setMinimumWidth(20)
        self._glow = 0.0
        from app.ui.fx import Pulse
        self._pulse = Pulse(self, self._set_glow)
        self.hide()

    def _set_glow(self, v):
        self._glow = float(v)
        self.update()

    def set_count(self, n: int):
        self.setText(str(n) if n < 100 else "99+")
        f = QFont(theme.mono_family())
        f.setPixelSize(11)
        f.setBold(True)
        self.setFont(f)
        self.setStyleSheet("background: transparent; padding: 0 5px;")
        self.setVisible(n > 0)
        self._pulse.set_running(n > 0)

    def paintEvent(self, e):
        p = QPainter(self)
        bad = QColor(theme.c("bad"))
        halo = QColor(bad)
        halo.setAlpha(int(90 * self._glow))
        p.fillRect(self.rect(), halo)
        p.fillRect(self.rect().adjusted(2, 2, -2, -2), bad)
        p.setPen(QColor("#000" if theme.current_name in ("matrix", "dark") else "#fff"))
        p.setFont(self.font())
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        p.end()

    def sizeHint(self):
        fm = self.fontMetrics()
        return QSize(max(20, fm.horizontalAdvance(self.text()) + 14), 18)


# ---------------------------------------------------------------- responsividade
from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import QGridLayout, QLayout, QSplitter, QWidgetItem  # noqa: E402


class FlowLayout(QLayout):
    """Layout que quebra linha quando os itens não cabem (com heightForWidth). addWidget aceita 'stretch'
    (itens com stretch>0 dividem a sobra de cada linha). addStretch/addSpacing são ignorados."""

    def __init__(self, parent=None, hspacing: int = 8, vspacing: int = 8):
        super().__init__(parent)
        self._items: list = []
        self._stretch: list[int] = []
        self._h, self._v = hspacing, vspacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, it):
        self._items.append(it)
        self._stretch.append(0)

    def addWidget(self, w, stretch: int = 0, alignment=None):
        self.addChildWidget(w)
        self._items.append(QWidgetItem(w))
        self._stretch.append(int(stretch or 0))
        self.invalidate()

    def addLayout(self, lay, stretch: int = 0):
        self.addChildLayout(lay)
        self._items.append(lay)
        self._stretch.append(int(stretch or 0))
        self.invalidate()

    def addStretch(self, *_):
        pass

    def addSpacing(self, *_):
        pass

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        if 0 <= i < len(self._items):
            self._stretch.pop(i)
            return self._items.pop(i)
        return None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        w = h = 0
        n = 0
        for it in self._items:
            if it.isEmpty():
                continue
            s = it.sizeHint()
            w += s.width()
            h = max(h, s.height())
            n += 1
        m = self.contentsMargins()
        return QSize(w + max(0, n - 1) * self._h + m.left() + m.right(), h + m.top() + m.bottom())

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            if not it.isEmpty():
                s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do(self, rect, test):
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        avail = max(1, eff.width())
        lines: list[list] = [[]]
        x = 0
        for i, it in enumerate(self._items):
            if it.isEmpty():
                continue
            w = min(it.sizeHint().width(), avail)
            if lines[-1] and x + self._h + w > avail:
                lines.append([])
                x = 0
            x += (self._h if lines[-1] else 0) + w
            lines[-1].append([i, w])
        y = 0
        for ln in lines:
            if not ln:
                continue
            used = sum(w for _, w in ln) + self._h * (len(ln) - 1)
            extra = max(0, avail - used)
            tot = sum(self._stretch[i] for i, _ in ln)
            if tot and extra:
                for e in ln:
                    e[1] += extra * self._stretch[e[0]] // tot
            hs = []
            for i, w in ln:
                it = self._items[i]
                hs.append(it.heightForWidth(w) if it.hasHeightForWidth() else it.sizeHint().height())
            lh = max(hs)
            xx = 0
            for (i, w), hh in zip(ln, hs):
                if not test:
                    self._items[i].setGeometry(QRect(eff.x() + xx, eff.y() + y + (lh - hh) // 2, w, hh))
                xx += w + self._h
            y += lh + self._v
        if y:
            y -= self._v
        return y + m.top() + m.bottom()


class ResponsiveGrid(QWidget):
    """Grade que reorganiza as colunas conforme a largura (ex.: 4 -> 2 -> 1)."""

    def __init__(self, min_col: int = 220, max_cols: int = 4, spacing: int = 14, parent=None):
        super().__init__(parent)
        self.min_col, self.max_cols = min_col, max_cols
        self._w: list[QWidget] = []
        self._cols = 0
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(spacing)
        self.setMinimumWidth(min(min_col, 160))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

    def add(self, w):
        self._w.append(w)
        self._cols = 0
        self._reflow()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._reflow()

    def _reflow(self):
        sp = self.grid.spacing()
        cols = max(1, min(self.max_cols, len(self._w) or 1, (self.width() + sp) // (self.min_col + sp)))
        while cols > 2 and len(self._w) % cols:
            cols -= 1
        if cols == self._cols:
            return
        self._cols = cols
        while self.grid.count():
            self.grid.takeAt(0)
        for c in range(self.max_cols + 1):
            self.grid.setColumnStretch(c, 0)
        for i, w in enumerate(self._w):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)
        self.updateGeometry()


class AdaptiveSplitter(QSplitter):
    """Splitter horizontal que vira vertical em larguras estreitas."""

    def __init__(self, threshold: int = 720, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.threshold = threshold
        self.setChildrenCollapsible(False)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        want = Qt.Horizontal if self.width() >= self.threshold else Qt.Vertical
        if self.orientation() != want:
            self.setOrientation(want)
            # ao trocar de orientação os tamanhos antigos ficam inválidos: redistribui pelos fatores
            n = self.count()
            if n:
                self.setSizes([1000 if self.widget(i) is not None else 0 for i in range(n)])
                for i in range(n):
                    self.setStretchFactor(i, 3 if i == n - 1 else 1)


def relayout(root: QWidget):
    """Força o recálculo de todos os layouts sob root (equivale ao que um redimensionamento faz).
    Necessário após diálogos modais e carga assíncrona de dados, que deixam FlowLayout/grades com medidas velhas."""
    if root is None:
        return
    try:
        for g in root.findChildren(ResponsiveGrid):
            g._cols = 0
            g._reflow()
        for w in [root, *root.findChildren(QWidget)]:
            lay = w.layout()
            if lay is not None:
                lay.invalidate()
            w.updateGeometry()
        lay = root.layout()
        if lay is not None:
            lay.activate()
    except RuntimeError:  # widget destruído durante o agendamento
        pass
