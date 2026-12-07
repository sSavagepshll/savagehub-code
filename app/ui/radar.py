"""Radar da rede: o SERVER no centro e as estações em anéis num plano inclinado, com um feixe girando.

O posicionamento (layout_hosts) é puro e determinístico: a mesma máquina fica sempre no mesmo lugar,
qualquer que seja a ordem em que os hosts chegam. Cores lidas a cada paintEvent (troca de tema imediata).
"""
from __future__ import annotations

import math
import zlib

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from app.ui import motion, theme

RINGS = (0.45, 0.70, 0.95)        # raios normalizados dos anéis das estações
MIN_SEP = 0.12                    # separação angular mínima (rad) no mesmo anel
TILT = 0.42                       # altura da elipse / largura: simula o plano inclinado
TRAIL_DEG = 60                    # rastro do feixe
GLOW_DEG = 15                     # o ponto brilha quando o feixe passou há menos disso
HIT_PX = 10                       # tolerância do tooltip


def _ang_dist(a: float, b: float) -> float:
    d = abs(a - b) % (2 * math.pi)
    return min(d, 2 * math.pi - d)


def layout_hosts(names: list[str], server: str) -> dict[str, tuple[float, float]]:
    """nome -> (ângulo em rad, raio normalizado 0..1). Servidor no centro; estações em 3 anéis, com ângulo e
    anel vindos de crc32 do nome. Colisões: empurra o ângulo em passos de MIN_SEP; anel cheio, passa ao próximo."""
    out: dict[str, tuple[float, float]] = {}
    taken: dict[float, list[float]] = {r: [] for r in RINGS}
    srv = (server or "").lower()
    for name in sorted(set(names), key=str.lower):     # ordenado: independe da ordem de chegada
        if name.lower() == srv:
            out[name] = (0.0, 0.0)
            continue
        h = zlib.crc32(name.lower().encode("utf-8"))
        base = (h % 10000) / 10000 * 2 * math.pi
        ring0 = (h >> 16) % len(RINGS)
        placed = False
        for dr in range(len(RINGS)):
            r = RINGS[(ring0 + dr) % len(RINGS)]
            for step in range(int(2 * math.pi / MIN_SEP)):
                a = (base + step * MIN_SEP) % (2 * math.pi)
                if all(_ang_dist(a, b) >= MIN_SEP - 1e-9 for b in taken[r]):
                    taken[r].append(a)
                    out[name] = (a, r)
                    placed = True
                    break
            if placed:
                break
        if not placed:   # mais de ~150 estações: sobrepõe no anel externo
            out[name] = (base, RINGS[-1])
    return out


class NetworkRadar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)  # pinta o retângulo todo: o Qt não repinta os pais
        self._rows: dict[str, dict] = {}
        self._pos: dict[str, tuple[float, float]] = {}
        self._server = ""
        self._want = False
        self._bg, self._bg_key = None, None
        self._hosts_sig: tuple = ()
        self._px, self._px_key, self._server_pt = [], None, None
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self.update)

    # ---- dados ----
    def set_hosts(self, rows: list[dict], server: str) -> None:
        self._server = server or ""
        self._rows = {str(r.get("name", "")): r for r in rows or [] if r.get("name")}
        names = list(self._rows)
        if self._server and self._server.lower() not in (n.lower() for n in names):
            names.append(self._server)
        self._pos = layout_hosts(names, self._server)
        self._hosts_sig = tuple(sorted((n, self._status(n)) for n in self._pos))
        self.update()

    # ---- animação ----
    def period_ms(self) -> int:
        return {motion.FULL: 4000, motion.REDUCED: 12000}.get(motion.level(), 0)

    def set_running(self, on: bool) -> None:
        self._want = on
        self._sync()

    def _sync(self) -> None:
        period = self.period_ms()
        if self._want and period and self.isVisible():
            # 50 Hz divide os 100 Hz do monitor: cada quadro aparece 2x, ritmo uniforme (60 Hz trancaria);
            # a 100 Hz o radar custava ~18% de um núcleo com o Painel parado
            self._timer.setInterval(20 if motion.level() == motion.FULL else 33)
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._sync()

    def _sweep(self) -> float | None:
        period = self.period_ms()
        if not period or not self._timer.isActive():
            return None
        return (self._clock.elapsed() % period) / period * 2 * math.pi

    # ---- geometria ----
    def _ellipse(self) -> tuple[float, float, float, float]:
        w, h = self.width(), self.height()
        rx = max(10.0, min(w * 0.46, h * 0.46 / TILT))
        return w / 2, h / 2, rx, rx * TILT

    def host_point(self, name: str) -> QPointF:
        a, r = self._pos[name]
        cx, cy, rx, ry = self._ellipse()
        return QPointF(cx + rx * r * math.cos(a), cy + ry * r * math.sin(a))

    def host_at(self, pos: QPointF) -> str | None:
        best, bd = None, float(HIT_PX)
        for n in self._pos:
            q = self.host_point(n)
            d = math.hypot(q.x() - pos.x(), q.y() - pos.y())
            if d <= bd:
                best, bd = n, d
        return best

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            n = self.host_at(QPointF(e.pos()))
            if n is None:
                QToolTip.hideText()
                e.ignore()
            else:
                QToolTip.showText(e.globalPos(), f"{n} — {self._status_text(n)}", self)
            return True
        return super().event(e)

    def _status(self, name: str) -> str:
        r = self._rows.get(name)
        if r is None or r.get("ping") is None:
            return "unknown"
        return "on" if r.get("ping") and r.get("winrm") else "off"

    def _status_text(self, name: str) -> str:
        r = self._rows.get(name)
        if r is None:
            return "servidor" if name.lower() == self._server.lower() else "sem dados"
        if r.get("ping") is None:
            return "sem dados"
        return f"ping {'ok' if r.get('ping') else 'falhou'}, winrm {'ok' if r.get('winrm') else 'falhou'}"

    # ---- desenho ----
    def _hosts_px(self) -> list:
        """[(nome, ponto em px, ângulo, status)] das estações, em cache por tamanho/dados."""
        key = (self.width(), self.height(), self._hosts_sig)
        if self._px_key != key:
            out, self._server_pt = [], None
            for n, (a, r) in self._pos.items():
                if r == 0.0:
                    self._server_pt = self.host_point(n)
                else:
                    out.append((n, self.host_point(n), a, self._status(n)))
            self._px, self._px_key = out, key
        return self._px

    def _background(self):
        """Fundo estático (superfície, anéis, eixos) em cache por tamanho/tema."""
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr, theme.current_name, self._hosts_sig)
        if self._bg_key == key:
            return self._bg
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy, rx, ry = self._ellipse()
        line = QColor(theme.c("line"))
        p.fillRect(QRectF(0, 0, self.width(), self.height()), QColor(theme.c("surface")))
        for i, r in enumerate((*RINGS, 1.0)):
            c = QColor(line)
            c.setAlpha(70 if i < len(RINGS) else 120)
            p.setPen(QPen(c, 1, Qt.SolidLine if i == len(RINGS) else Qt.DotLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), rx * r, ry * r)
        c = QColor(line)
        c.setAlpha(50)
        p.setPen(QPen(c, 1))
        p.drawLine(QPointF(cx - rx, cy), QPointF(cx + rx, cy))
        p.drawLine(QPointF(cx, cy - ry), QPointF(cx, cy + ry))
        p.setPen(Qt.NoPen)
        for _n, q, _a, st in self._hosts_px():   # pontos parados (offline pisca: desenhado por quadro)
            if st != "off":
                p.setBrush(QColor(theme.c("ok") if st == "on" else theme.c("muted")))
                p.drawEllipse(q, 3.0, 3.0)
        p.end()
        self._bg, self._bg_key = pm, key
        return pm

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._background())
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy, rx, ry = self._ellipse()
        accent = QColor(theme.c("accent"))
        # feixe com rastro (desenhado num círculo e achatado para a elipse)
        sweep = self._sweep()
        if sweep is not None:
            p.save()
            p.translate(cx, cy)
            p.scale(1.0, TILT)
            deg = -math.degrees(sweep)                # Qt mede ângulos no sentido anti-horário
            g = QConicalGradient(QPointF(0, 0), deg)
            c0, c1 = QColor(accent), QColor(accent)
            c0.setAlpha(120)
            c1.setAlpha(0)
            g.setColorAt(0.0, c0)
            g.setColorAt(TRAIL_DEG / 360, c1)
            g.setColorAt(1.0, c1)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPie(QRectF(-rx, -rx, 2 * rx, 2 * rx), int(deg * 16), int(TRAIL_DEG * 16))
            edge = QColor(accent)
            edge.setAlpha(200)
            p.setPen(QPen(edge, 1.5))
            p.drawLine(QPointF(0, 0), QPointF(rx * math.cos(sweep), rx * math.sin(sweep)))
            p.restore()
        # hosts: online/sem dados já estão no fundo; aqui só os que piscam (offline) e os que brilham
        blink_on = (self._clock.elapsed() // 500) % 2 == 0 if self._timer.isActive() else True   # 1 Hz
        glow_rad = math.radians(GLOW_DEG)
        for n, q, a, st in self._hosts_px():
            col = None
            if st == "off":
                col = QColor(theme.c("bad"))
                if not blink_on:
                    col.setAlpha(70)
            glow = 0.0
            if sweep is not None:
                d = (sweep - a) % (2 * math.pi)     # quanto o feixe já passou deste ponto
                if d < glow_rad:
                    glow = 1 - d / glow_rad
            if glow <= 0 and col is None:
                continue
            if col is None:
                col = QColor(theme.c("ok") if st == "on" else theme.c("muted"))
            size = 3.0 + 2.5 * glow
            if glow > 0:
                rg = QRadialGradient(q, size * 3)
                gc = QColor(col)
                gc.setAlpha(int(150 * glow))
                rg.setColorAt(0.0, gc)
                gc2 = QColor(col)
                gc2.setAlpha(0)
                rg.setColorAt(1.0, gc2)
                p.setPen(Qt.NoPen)
                p.setBrush(rg)
                p.drawEllipse(q, size * 3, size * 3)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(q, size, size)
        # servidor por cima do feixe: quadrado no centro
        if self._server_pt is not None:
            q = self._server_pt
            p.setPen(QPen(accent, 1.5))
            p.setBrush(QColor(theme.c("bg")))
            p.drawRect(QRectF(q.x() - 6, q.y() - 6, 12, 12))
            p.fillRect(QRectF(q.x() - 2.5, q.y() - 2.5, 5, 5), accent)
        p.end()
