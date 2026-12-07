"""Chuva de caracteres estilo Matrix (usada na barra lateral quando o tema Matrix está ativo)."""
from __future__ import annotations

import random

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

GLYPHS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎ0123456789ABCDEF<>/\\|=+*"
TRAIL = 14


class MatrixRain(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._font = QFont("Cascadia Mono", 10)
        self._font.setStyleHint(QFont.Monospace)
        fm = QFontMetrics(self._font)
        self._cw = max(12, fm.horizontalAdvance("W") + 3)
        self._ch = fm.height()
        self._cols: list[dict] = []
        self._glyph_cache: dict = {}
        self._active = False
        self._timer = QTimer(self)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._tick)
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        policy.setRetainSizeWhenHidden(True)
        self.setSizePolicy(policy)
        self.setMinimumHeight(40)
        self.setMinimumWidth(0)

    def set_active(self, on: bool) -> None:
        self._active = on
        if on:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _rows(self) -> int:
        return max(1, self.height() // self._ch)

    def _reset_col(self, c: dict, initial: bool = False) -> None:
        rows = self._rows()
        c["head"] = random.uniform(-rows, rows) if initial else random.uniform(-TRAIL, 0)
        c["speed"] = random.uniform(0.25, 0.9)
        c["chars"] = [random.choice(GLYPHS) for _ in range(rows + TRAIL + 2)]

    def _sync_cols(self) -> None:
        want = max(1, self.width() // self._cw)
        while len(self._cols) < want:
            c: dict = {}
            self._reset_col(c, initial=True)
            self._cols.append(c)
        del self._cols[want:]

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self.step()
        self.update()

    def step(self) -> None:
        """Avança a chuva um passo (não exige o widget visível: a abertura usa uma instância fora da tela)."""
        self._sync_cols()
        rows = self._rows()
        for c in self._cols:
            c["head"] += c["speed"]
            if len(c["chars"]) < rows + TRAIL + 2:
                c["chars"] += [random.choice(GLYPHS) for _ in range(rows + TRAIL + 2 - len(c["chars"]))]
            if random.random() < 0.15:
                c["chars"][random.randrange(len(c["chars"]))] = random.choice(GLYPHS)
            if c["head"] - TRAIL > rows:
                self._reset_col(c)

    def paintEvent(self, _e) -> None:
        if not self._active:
            return
        p = QPainter(self)
        self.paint_on(p)
        p.end()

    def _glyph(self, ch: str, head: bool, dpr: float):
        """Caractere pré-renderizado (cabeça clara ou rastro verde opaco). drawText por caractere era o
        gargalo (~18 ms por quadro em 1080p); carimbar imagens prontas com opacidade custa uma fração."""
        key = (ch, head, dpr)
        pm = self._glyph_cache.get(key)
        if pm is None:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QPixmap
            pm = QPixmap(int(self._cw * dpr) + 1, int(self._ch * dpr) + 1)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setFont(self._font)
            q.setPen(QColor(215, 255, 225) if head else QColor(0, 255, 65))
            q.drawText(2, self._ch - 4, ch)
            q.end()
            self._glyph_cache[key] = pm
        return pm

    def paint_on(self, p: QPainter) -> None:
        """Desenha o quadro atual em qualquer painter (widget ou imagem)."""
        rows = self._rows()
        dpr = p.device().devicePixelRatioF() if p.device() is not None else 1.0
        for ci, c in enumerate(self._cols):
            x = ci * self._cw
            head = int(c["head"])
            for k in range(TRAIL):
                r = head - k
                if r < 0 or r >= rows:
                    continue
                if k == 0:
                    p.setOpacity(235 / 255)
                else:
                    p.setOpacity(max(14, int(190 * (1 - k / TRAIL) ** 1.6)) / 255)
                p.drawPixmap(x, r * self._ch, self._glyph(c["chars"][r], k == 0, dpr))
        p.setOpacity(1.0)
