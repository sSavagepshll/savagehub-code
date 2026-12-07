"""Animações do painel (Qt puro, sem dependências).

Regras para não quebrar a renderização:
- Transições de página e de tema usam um *overlay* com a captura da tela anterior, que esmaece por cima.
  Assim nunca se aplica QGraphicsEffect em uma página inteira (efeitos aninhados quebram tabelas).
- Efeitos de opacidade só em widgets pequenos (cartões) e são removidos ao terminar.
- SAVAGEHUB_NO_ANIM=1 desliga tudo (máquinas lentas / acesso remoto).
"""
from __future__ import annotations


from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QObject, QPoint, QPropertyAnimation, QRect,
                            QTimer, QVariantAnimation, Qt)
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from app.ui import theme

OUT = QEasingCurve.OutCubic


def enabled() -> bool:
    from app.ui import motion
    return motion.level() != motion.OFF


def _keep(owner: QObject, anim: QAbstractAnimation, key: str = "_fx_anim") -> QAbstractAnimation:
    """Guarda referência (evita GC do Python) e substitui a animação anterior de mesma chave."""
    old = getattr(owner, key, None)
    if old is not None:
        try:
            old.stop()
        except RuntimeError:
            pass
    setattr(owner, key, anim)
    return anim


# ------------------------------------------------------------------ transições por captura
def crossfade(host: QWidget, ms: int = 240, slide: int = 0, start: bool = True) -> None:
    """Chame ANTES de trocar o conteúdo de `host`: captura a tela atual e a esmaece por cima do novo conteúdo."""
    if not enabled() or not host.isVisible() or host.width() < 2:
        return
    old = getattr(host, "_fx_overlay", None)
    if old is not None:
        try:
            old.deleteLater()
        except RuntimeError:
            pass
    pm = host.grab()
    ov = QLabel(host)
    ov.setAttribute(Qt.WA_TransparentForMouseEvents)
    ov.setPixmap(pm)
    ov.setGeometry(0, 0, host.width(), host.height())
    ov.show()
    ov.raise_()
    host._fx_overlay = ov
    eff = QGraphicsOpacityEffect(ov)
    ov.setGraphicsEffect(eff)
    a = QVariantAnimation(ov)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setDuration(ms)
    a.setEasingCurve(OUT)

    def step(v):
        try:
            eff.setOpacity(1.0 - v)
            if slide:
                ov.move(int(-slide * v), 0)
        except RuntimeError:
            pass
    a.valueChanged.connect(step)
    a.finished.connect(ov.deleteLater)
    if start:
        a.start(QAbstractAnimation.DeleteWhenStopped)
    else:
        host._fx_pending = a  # iniciada depois por crossfade_start()


def crossfade_start(host: QWidget) -> None:
    """Inicia a animação preparada por crossfade(start=False), após o custo da troca já ter sido pago."""
    a = getattr(host, "_fx_pending", None)
    host._fx_pending = None
    if a is not None:
        try:
            a.start(QAbstractAnimation.DeleteWhenStopped)
        except RuntimeError:
            pass


def fade_in(w: QWidget, ms: int = 260, delay: int = 0, dy: int = 0) -> None:
    """Entrada de um widget pequeno (opacidade 0->1, opcionalmente subindo dy px)."""
    if not enabled():
        return
    eff = QGraphicsOpacityEffect(w)
    eff.setOpacity(0.0)
    w.setGraphicsEffect(eff)
    a = QVariantAnimation(w)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setDuration(ms)
    a.setEasingCurve(OUT)
    base = {"y": None}

    def step(v):
        try:
            eff.setOpacity(v)
            if dy and base["y"] is not None:
                w.move(w.x(), int(base["y"] + dy * (1 - v)))
        except RuntimeError:
            pass

    def done():
        try:
            w.setGraphicsEffect(None)
            if dy and base["y"] is not None:
                w.move(w.x(), base["y"])
        except RuntimeError:
            pass

    def go():
        try:
            base["y"] = w.y()
        except RuntimeError:
            return
        a.start()
    a.valueChanged.connect(step)
    a.finished.connect(done)
    _keep(w, a, "_fx_fade")
    QTimer.singleShot(delay, go) if delay else go()


def stagger(widgets, ms: int = 280, gap: int = 55, dy: int = 10) -> None:
    for i, w in enumerate(widgets):
        fade_in(w, ms, delay=i * gap, dy=dy)


def tween(owner: QObject, start, end, ms: int, on_value, key: str = "_fx_tween", curve=OUT, on_done=None):
    """Interpola valores numéricos chamando on_value(v) a cada quadro."""
    if not enabled() or ms <= 0:
        on_value(end)
        if on_done:
            on_done()
        return None
    a = QVariantAnimation(owner)
    a.setStartValue(start)
    a.setEndValue(end)
    a.setDuration(ms)
    a.setEasingCurve(curve)

    def safe(v):
        try:
            on_value(v)
        except RuntimeError:
            a.stop()
    a.valueChanged.connect(safe)
    if on_done:
        a.finished.connect(on_done)
    _keep(owner, a, key)
    a.start()
    return a


def animate_value(bar, value: int, ms: int = 520) -> None:
    """Barra de progresso desliza até o novo valor."""
    if not enabled():
        bar.setValue(value)
        return
    a = QPropertyAnimation(bar, b"value", bar)
    a.setStartValue(bar.value())
    a.setEndValue(int(value))
    a.setDuration(ms)
    a.setEasingCurve(OUT)
    _keep(bar, a, "_fx_bar")
    a.start()


def slide_geometry(w: QWidget, rect: QRect, ms: int = 260) -> None:
    if not enabled() or not w.isVisible():
        w.setGeometry(rect)
        return
    a = QPropertyAnimation(w, b"geometry", w)
    a.setStartValue(w.geometry())
    a.setEndValue(rect)
    a.setDuration(ms)
    a.setEasingCurve(QEasingCurve.OutQuart)
    _keep(w, a, "_fx_geo")
    a.start()


def reveal_height(w: QWidget, ms: int = 200) -> None:
    """Abre um widget (ex.: banner) crescendo a altura de 0 até o natural."""
    if not enabled():
        w.show()
        return
    w.setMaximumHeight(0)
    w.show()
    target = max(1, w.sizeHint().height() + 4)

    def done():
        try:
            w.setMaximumHeight(16777215)
        except RuntimeError:
            pass
    tween(w, 0, target, ms, lambda v: w.setMaximumHeight(int(v)), key="_fx_reveal", on_done=done)


# ------------------------------------------------------------------ widgets animados
class ScanBar(QWidget):
    """Barra de carregamento: um segmento com rastro varre a largura (substitui a barra indeterminada genérica)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("loading")
        self.setFixedHeight(2)
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def setVisible(self, on: bool):  # noqa: N802 (API Qt)
        super().setVisible(on)
        if on:
            self._timer.start()
        else:
            self._timer.stop()

    def _tick(self):
        self._t = (self._t + 0.014) % 1.0
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(theme.c("surface2")))
        seg = max(80, w // 4)
        x = int(-seg + (w + seg) * QEasingCurve(QEasingCurve.InOutSine).valueForProgress(self._t))
        acc = QColor(theme.c("accent"))
        g = QLinearGradient(x, 0, x + seg, 0)
        clear = QColor(acc)
        clear.setAlpha(0)
        g.setColorAt(0.0, clear)
        g.setColorAt(0.85, acc)
        g.setColorAt(1.0, QColor(theme.c("accent_hover")))
        p.fillRect(QRect(x, 0, seg, h), g)
        p.end()


class TableSweep(QWidget):
    """Linha de varredura que desce uma vez sobre a tabela quando os dados chegam."""

    def __init__(self, table):
        super().__init__(table.viewport())
        self.table = table
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._p = -1.0
        self.hide()
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(30)
        self._debounce.timeout.connect(self._run)
        m = table.model()
        m.rowsInserted.connect(lambda *_: self.trigger())
        m.modelReset.connect(lambda *_: self.trigger())
        m.dataChanged.connect(lambda *_: self.trigger())

    def trigger(self):
        if enabled() and self.table.isVisible():
            self._debounce.start()

    def _run(self):
        vp = self.table.viewport()
        self.setGeometry(0, 0, vp.width(), vp.height())
        self.show()
        self.raise_()

        def done():
            try:
                self.hide()
            except RuntimeError:
                pass
        tween(self, 0.0, 1.0, 650, self._set, key="_fx_sweep", curve=QEasingCurve.InOutQuad, on_done=done)

    def _set(self, v):
        self._p = float(v)
        self.update()

    def paintEvent(self, _):
        if self._p < 0:
            return
        p = QPainter(self)
        h = self.height()
        y = int(h * self._p)
        acc = QColor(theme.c("accent"))
        band = 46
        g = QLinearGradient(0, y - band, 0, y)
        a0 = QColor(acc)
        a0.setAlpha(0)
        a1 = QColor(acc)
        a1.setAlpha(int(34 * (1 - self._p * 0.6)))
        g.setColorAt(0, a0)
        g.setColorAt(1, a1)
        p.fillRect(0, y - band, self.width(), band, g)
        line = QColor(acc)
        line.setAlpha(int(200 * (1 - self._p * 0.7)))
        p.fillRect(0, y, self.width(), 1, line)
        p.end()


class Pulse(QObject):
    """Valor 0..1 oscilando (para pulsar indicadores). Chama cb(v) a cada quadro."""

    def __init__(self, parent, cb, period_ms: int = 1400):
        super().__init__(parent)
        self.a = QVariantAnimation(self)
        self.a.setStartValue(0.0)
        self.a.setKeyValueAt(0.5, 1.0)
        self.a.setEndValue(0.0)
        self.a.setDuration(period_ms)
        self.a.setLoopCount(-1)
        self.a.setEasingCurve(QEasingCurve.InOutSine)
        self.a.valueChanged.connect(cb)

    def set_running(self, on: bool):
        if on and enabled():
            if self.a.state() != QAbstractAnimation.Running:
                self.a.start()
        else:
            self.a.stop()


# ------------------------------------------------------------------ 3D simulado (perspectiva)
def _full() -> bool:
    from app.ui import motion
    return motion.level() == motion.FULL


def _perspective(w: float, h: float, rx: float, ry: float, s: float = 1.0) -> "QTransform":
    """Rotação em torno do centro nos eixos X/Y com perspectiva (QTransform.rotate com eixo)."""
    from PySide6.QtGui import QTransform
    t = QTransform()
    t.translate(w / 2, h / 2)
    t.rotate(ry, Qt.YAxis)
    t.rotate(rx, Qt.XAxis)
    t.scale(s, s)
    t.translate(-w / 2, -h / 2)
    return t


class _CardOverlay(QWidget):
    """Cobre o cartão e desenha a captura dele transformada (o widget real continua por baixo)."""

    def __init__(self, card: QWidget):
        super().__init__(card)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self.pm = None
        self.rx = self.ry = 0.0
        self.scale = 1.0
        self.glare = None  # QPointF em coordenadas do cartão

    def paintEvent(self, _):
        if self.pm is None:
            return
        from PySide6.QtGui import QRadialGradient
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(theme.c("bg")))
        p.setTransform(_perspective(self.width(), self.height(), self.rx, self.ry, self.scale))
        p.drawPixmap(0, 0, self.pm)
        if self.glare is not None:
            g = QRadialGradient(self.glare, max(self.width(), self.height()) * 0.7)
            g.setColorAt(0.0, QColor(255, 255, 255, 38))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(self.rect(), g)
        p.end()


class Tilt3D(QObject):
    """Inclina o cartão em perspectiva seguindo o mouse (máx. max_deg) com reflexo de luz.

    Só no nível 'full'. Parado (sem hover) o overlay some e o cartão volta a ser o widget normal."""

    def __init__(self, card: QWidget, max_deg: float = 8.0):
        super().__init__(card)
        self.card = card
        self.max_deg = max_deg
        self._ov = _CardOverlay(card)
        self._target = (0.0, 0.0)
        self._hover = False
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(10)  # 100 Hz
        self._timer.timeout.connect(self._step)
        # Hover (e não MouseMove): sem mouse tracking o cartão só recebe movimento com botão pressionado,
        # e sobre os rótulos filhos o movimento nem chega a ele. HoverMove chega em qualquer caso.
        card.setAttribute(Qt.WA_Hover, True)
        card.installEventFilter(self)
        sig = getattr(card, "content_changed", None)
        if sig is not None:
            sig.connect(self._regrab)

    def active(self) -> bool:
        return _full()

    def _regrab(self, *_):
        if self._ov.isVisible():
            self._ov.hide()
            self._ov.pm = self.card.grab()
            self._ov.show()
        else:
            self._ov.pm = None

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        t = ev.type()
        if not self.active():
            return False
        if t in (QEvent.Enter, QEvent.HoverEnter) and not self._hover:
            self._hover = True
            self._ov.hide()
            self._ov.pm = self.card.grab()
            self._ov.setGeometry(self.card.rect())
            self._ov.raise_()
            self._ov.show()
            self._timer.start()
        elif t in (QEvent.HoverMove, QEvent.MouseMove) and self._hover:
            pos = ev.position()
            w, h = max(1, self.card.width()), max(1, self.card.height())
            nx, ny = pos.x() / w - 0.5, pos.y() / h - 0.5
            self._target = (-ny * 2 * self.max_deg, nx * 2 * self.max_deg)
            self._ov.glare = pos
            self._timer.start()
        elif t in (QEvent.Leave, QEvent.HoverLeave) and self._hover:
            self._hover = False
            self._target = (0.0, 0.0)
            self._ov.glare = None
            self._timer.start()
        elif t == QEvent.Resize:
            self._ov.setGeometry(self.card.rect())
            self._ov.pm = None if not self._ov.isVisible() else self.card.grab()
        return False

    def _step(self):
        ov = self._ov
        k = 0.18  # suavização exponencial por quadro (~300 ms para assentar)
        ov.rx += (self._target[0] - ov.rx) * k
        ov.ry += (self._target[1] - ov.ry) * k
        ov.scale = 1.0 - 0.03 * min(1.0, (abs(ov.rx) + abs(ov.ry)) / self.max_deg)
        settled = abs(ov.rx - self._target[0]) < 0.05 and abs(ov.ry - self._target[1]) < 0.05
        if settled and not self._hover:
            ov.rx = ov.ry = 0.0
            ov.hide()
            self._timer.stop()
            return
        if settled:
            self._timer.stop()
        ov.update()


def flip_card(w: QWidget, ms: int = 450) -> None:
    """Flip 3D rápido no eixo X (captura girando e voltando). No-op fora do nível 'full'."""
    if not _full() or not w.isVisible() or w.width() < 4:
        return
    old = getattr(w, "_fx_flip_ov", None)
    if old is not None:
        try:
            old.deleteLater()
        except RuntimeError:
            pass
    ov = _CardOverlay(w)
    ov.pm = w.grab()
    ov.setGeometry(w.rect())
    ov.raise_()
    ov.show()
    w._fx_flip_ov = ov

    def setv(v):
        import math
        ov.rx = 90.0 * math.sin(math.pi * float(v))  # 0 → 90 (de lado) → 0
        ov.scale = 1.0 - 0.06 * math.sin(math.pi * float(v))
        ov.update()

    def done():
        try:
            ov.hide()
            ov.deleteLater()
        except RuntimeError:
            pass
    tween(ov, 0.0, 1.0, ms, setv, key="_fx_flip", curve=QEasingCurve.InOutCubic, on_done=done)


__all__ = ["enabled", "crossfade", "fade_in", "stagger", "tween", "animate_value", "slide_geometry",
           "reveal_height", "ScanBar", "TableSweep", "Pulse", "QPoint", "Tilt3D", "flip_card"]
