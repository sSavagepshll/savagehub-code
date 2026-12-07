"""Abertura com tema hacker: chuva Matrix, terminal com verificações reais e logo 3D com glitch.

Fluxo (modo completo): terminal digita as linhas de boot.build_lines (dados reais do test_hosts, rodando em
segundo plano) e o logo SAVAGEHUB monta em perspectiva. Fecha quando boot.should_finish (mín. 3,5 s; espera o
teste de hosts; máx. 8 s). Esc/Enter/Espaço/clique pulam. Modo reduzido: só o logo (~1 s). Nunca impede o app
de abrir: qualquer erro fecha a abertura e chama on_done.

Desempenho (100 Hz): um único widget. A chuva Matrix roda fora da tela e vira uma imagem a cada passo dela
(70 ms); cada letra do logo (extrusão, brilho, degradê) é pré-renderizada uma vez como sprite e, por quadro,
só é posicionada/escalada. Assim cada quadro custa alguns blits, não centenas de contornos.
"""
from __future__ import annotations

import random
import traceback
from typing import Callable

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import QWidget

from app.ui import boot, motion, theme

LOGO = "SAVAGEHUB"
TERM_START_S = 0.8          # terminal começa a digitar
LINE_S = 0.42               # tempo de digitação por linha
LOGO_START_S = 2.6          # logo começa (modo completo)
LOGO_LAND_S = 0.9           # duração da montagem do logo
REDUCED_S = 1.0             # duração total no modo reduzido
FLASH_S = 0.18
FRAME_MS = 10               # 100 Hz
RAIN_MS = 70                # passo da chuva Matrix
GLITCH_MS = 80              # o glitch muda a cada 80 ms (a 100 Hz por quadro ficaria tremido)
EXTRUDE = 7                 # camadas da extrusão 3D do logo
# Bahnschrift vem com o Windows 10/11 (o .exe roda em qualquer PC); cai na fonte do tema se faltar.
LOGO_FONTS = ("Bahnschrift SemiBold SemiConden", "Bahnschrift SemiBold Condensed", "Bahnschrift SemiBold",
              "Bahnschrift")


def logo_family() -> str:
    fams = set(QFontDatabase.families())
    return next((f for f in LOGO_FONTS if f in fams), theme.head_family())


def _ease_out(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


class _Sprite:
    """Letra pré-renderizada: imagem principal + silhuetas vermelha/ciano (aberração) + âncora."""
    __slots__ = ("main", "red", "cyan", "ox", "oy", "adv")

    def __init__(self, main, red, cyan, ox, oy, adv):
        self.main, self.red, self.cyan, self.ox, self.oy, self.adv = main, red, cyan, ox, oy, adv


class BootSplash(QWidget):
    finished = Signal()

    def __init__(self, ctx, on_done: Callable[[], None]):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_OpaquePaintEvent)   # pintamos a tela toda: Qt não precisa limpar o fundo
        self.setFocusPolicy(Qt.StrongFocus)
        self.ctx = ctx
        self._on_done = on_done
        self._done = False
        self._mode = motion.level()
        self._hosts: list[dict] | None = None
        self._hosts_err: str | None = None
        self._hosts_done = self._mode != motion.FULL   # reduzido não espera hosts
        self._clock = QElapsedTimer()
        self._rng = random.Random(7)
        self._glitch = 0.0
        self._glitch_slot = -1
        self._rain_slot = -1
        self._sprites: tuple[int, list[_Sprite]] | None = None
        self._scan_cache: QPixmap | None = None
        self._rain_pm: QPixmap | None = None
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._tick)
        self._rain = None
        if self._mode == motion.FULL:
            from app.ui.matrix import MatrixRain
            self._rain = MatrixRain()      # fora da tela (sem pai): só fornece os quadros da chuva
            self._rain.set_active(True)

    # ---- ciclo ----
    def start(self) -> None:
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            self.setGeometry(scr.geometry())
        # pré-aquece os caches (sprites do logo, caracteres da chuva) antes do relógio: o 1º render custa
        # ~30 ms e, se acontecesse no meio da animação, apareceria como um tranco
        self._logo_sprites(max(56, self.height() // 7))
        if self._rain is not None:
            for _ in range(3):
                self._render_rain()
        self._clock.start()
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if self._mode == motion.FULL:
            self.ctx.runner.submit(self.ctx.api.test_hosts, on_success=self._hosts_ok, on_error=self._hosts_fail)
        self._timer.start()

    def _hosts_ok(self, rows) -> None:
        if self._done:
            return  # chegou depois do limite: o Painel faz a consulta dele
        self._hosts = list(rows or [])
        self.ctx.boot_hosts = self._hosts
        self._hosts_done = True

    def _hosts_fail(self, e) -> None:
        if self._done:
            return
        self._hosts_err = getattr(e, "message", "") or str(e) or "falha"
        self._hosts_done = True

    def _elapsed(self) -> float:
        return self._clock.elapsed() / 1000.0 if self._clock.isValid() else 0.0

    def _logo_start(self) -> float:
        return 0.0 if self._mode != motion.FULL else LOGO_START_S

    def _tick(self) -> None:
        try:
            t = self._elapsed()
            ms = int(t * 1000)
            if ms // GLITCH_MS != self._glitch_slot:
                self._glitch_slot = ms // GLITCH_MS
                self._glitch = self._rng.random() if self._rng.random() < 0.3 else 0.0
            full = False
            if self._rain is not None and ms // RAIN_MS != self._rain_slot:
                self._rain_slot = ms // RAIN_MS
                self._render_rain()
                full = True
            if self._mode != motion.FULL:
                if t >= REDUCED_S:
                    self.finish()
                    return
            elif t >= self._logo_start() + LOGO_LAND_S and boot.should_finish(t, self._hosts_done):
                self.finish()
                return
            land = LOGO_LAND_S if self._mode == motion.FULL else REDUCED_S * 0.6
            flashing = 0 <= t - (self._logo_start() + land) < FLASH_S
            if full or flashing:
                self.update()
            else:  # só o que muda neste quadro: copiar 1080p inteiro a 100 Hz custa mais que desenhar
                for r in self.dirty_rects():
                    self.update(r)
        except Exception:
            traceback.print_exc()
            self.finish()

    def dirty_rects(self) -> list:
        """Regiões que mudam entre passos da chuva: terminal (digitação/cursor) e a faixa do logo."""
        from PySide6.QtCore import QRect
        w, h = self.width(), self.height()
        out = []
        if self._mode == motion.FULL:
            lh = max(14, h // 48) * 2.0
            top = int(h * 0.16 - lh * 2)
            out.append(QRect(0, max(0, top), w, int(lh * 8)))
        if self._elapsed() >= self._logo_start():
            px = max(56, h // 7)
            cy = h * (0.72 if self._mode == motion.FULL else 0.5)
            # letra ~0,75·px de altura, chegando com escala até 2,6 → ~1,2·px acima; subtítulo até ~1,1·px abaixo
            top = int(max(0, cy - px * 1.2))
            out.append(QRect(0, top, w, int(min(h - top, px * 2.3))))
        return out

    def _render_rain(self) -> None:
        if self._rain.size() != self.size():
            self._rain.resize(self.size())
        self._rain.step()
        dpr = self.devicePixelRatioF()
        if self._rain_pm is None or self._rain_pm.size() != self.size() * dpr:
            self._rain_pm = QPixmap(self.size() * dpr)
            self._rain_pm.setDevicePixelRatio(dpr)
        self._rain_pm.fill(QColor("#000000"))
        q = QPainter(self._rain_pm)
        self._rain.paint_on(q)
        q.fillRect(self.rect(), QColor(0, 0, 0, 140))   # escurece: a chuva fica ao fundo
        q.end()

    def finish(self) -> None:
        if self._done:
            return
        self._done = True
        self._timer.stop()
        if self._rain is not None:
            self._rain.set_active(False)
            self._rain.deleteLater()
        self.hide()
        self.finished.emit()
        try:
            self._on_done()
        finally:
            self.deleteLater()

    # ---- entrada ----
    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.finish()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        self.finish()

    # ---- desenho ----
    def paintEvent(self, _):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.TextAntialiasing)
            t = self._elapsed()
            if self._rain_pm is not None:
                p.drawPixmap(0, 0, self._rain_pm)
            else:
                p.fillRect(self.rect(), QColor("#000000"))
            if self._mode == motion.FULL:
                self._paint_terminal(p, t)
            self._paint_logo(p, t)
            self._paint_scanlines(p)
        except Exception:
            traceback.print_exc()
        finally:
            p.end()

    def _paint_scanlines(self, p: QPainter) -> None:
        # textura de 3 px pré-calculada e repetida (1 chamada por quadro, em vez de ~360 retângulos)
        if self._scan_cache is None:
            pm = QPixmap(4, 3)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.fillRect(0, 0, 4, 1, QColor(0, 0, 0, 46))
            q.end()
            self._scan_cache = pm
        p.drawTiledPixmap(self.rect(), self._scan_cache)

    def _paint_terminal(self, p: QPainter, t: float) -> None:
        f = QFont(theme.mono_family())
        f.setPixelSize(max(14, self.height() // 48))
        p.setFont(f)
        fm = QFontMetricsF(f)
        lh = fm.height() * 1.45
        x = self.width() * 0.12
        y = self.height() * 0.16
        server = str(self.ctx.config.get("Servidor", {}).get("Nome", "SERVER"))
        lines = boot.build_lines(server, self._hosts, self._hosts_err, self.ctx.store.has("servidor"))
        colors = {"OK": theme.c("accent"), "WARN": theme.c("warn"), "FAIL": theme.c("bad"), "PEND": theme.c("muted")}
        p.setPen(QColor(theme.c("muted")))
        p.drawText(QRectF(x, y - lh * 1.6, self.width(), lh), Qt.AlignLeft | Qt.AlignVCenter,
                   "SAVAGEHUB // central de controles de TI  ::  boot sequence")
        for i, ln in enumerate(lines):
            start = TERM_START_S + i * LINE_S
            if t < start:
                break
            full = "> " + boot.format_line(ln, 52)
            n = int(len(full) * min(1.0, (t - start) / (LINE_S * 0.85)))
            body, tag = full[:-6], full[-6:]
            p.setPen(QColor(theme.c("text")))
            p.drawText(QRectF(x, y + i * lh, self.width(), lh), Qt.AlignLeft | Qt.AlignVCenter, full[:n][: len(body)])
            if n > len(body):
                p.setPen(QColor(colors.get(ln.status, theme.c("muted"))))
                p.drawText(QRectF(x + fm.horizontalAdvance(body), y + i * lh, self.width(), lh),
                           Qt.AlignLeft | Qt.AlignVCenter, tag[: n - len(body)])
        cur = min(len(lines), max(0, int((t - TERM_START_S) / LINE_S) + 1)) if t >= TERM_START_S else 0
        if int(t * 2.5) % 2 == 0:
            p.fillRect(QRectF(x, y + cur * lh + lh * 0.2, fm.horizontalAdvance("W"), lh * 0.6), QColor(theme.c("accent")))

    # ---- logo ----
    def _logo_sprites(self, px: int) -> list[_Sprite]:
        """Pré-renderiza cada letra (extrusão 3D, brilho neon, degradê, contorno) uma vez por tamanho/cor."""
        key = hash((px, theme.c("accent"), self.devicePixelRatioF()))
        if self._sprites is not None and self._sprites[0] == key:
            return self._sprites[1]
        f = QFont(logo_family())
        f.setPixelSize(px)
        f.setWeight(QFont.Bold)
        fm = QFontMetricsF(f)
        accent = QColor(theme.c("accent"))
        deep = QColor(accent).darker(380)
        dpr = self.devicePixelRatioF()
        d = max(1.0, px / 60)                         # passo da extrusão
        pad = px * 0.2 + EXTRUDE * d                  # margem para brilho + extrusão
        out = []
        for ch in LOGO:
            path = QPainterPath()
            path.addText(0, 0, f, ch)
            br = path.boundingRect()
            path.translate(pad - br.left(), pad - br.top())
            w, h = br.width() + pad * 2, br.height() + pad * 2

            def canvas():
                pm = QPixmap(int(w * dpr) + 1, int(h * dpr) + 1)
                pm.setDevicePixelRatio(dpr)
                pm.fill(Qt.transparent)
                q = QPainter(pm)
                q.setRenderHint(QPainter.Antialiasing)
                q.setPen(Qt.NoPen)
                return pm, q

            main, q = canvas()
            for k in range(EXTRUDE, 0, -1):            # extrusão: camadas escuras para baixo/direita
                c = QColor(deep)
                c.setAlphaF(0.35 + 0.65 * (1 - k / EXTRUDE))
                q.fillPath(path.translated(k * d, k * d), c)
            for wdt, al in ((px * 0.16, 28), (px * 0.08, 60)):   # brilho neon
                g = QColor(accent)
                g.setAlpha(al)
                q.strokePath(path, QPen(g, wdt, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            pb = path.boundingRect()
            grad = QLinearGradient(QPointF(0, pb.top()), QPointF(0, pb.bottom()))
            grad.setColorAt(0.0, QColor(accent).lighter(170))
            grad.setColorAt(0.55, accent)
            grad.setColorAt(1.0, QColor(accent).darker(140))
            q.fillPath(path, grad)
            q.strokePath(path, QPen(QColor(255, 255, 255, 120), max(1.0, px / 90)))
            q.end()
            red, q = canvas()
            q.fillPath(path, QColor(255, 40, 90, 150))
            q.end()
            cyan, q = canvas()
            q.fillPath(path, QColor(40, 230, 255, 150))
            q.end()
            # âncora: centro horizontal da letra e linha de base perto do meio vertical
            ox = pad + br.width() / 2
            oy = pad - br.top() - fm.ascent() * 0.36
            out.append(_Sprite(main, red, cyan, ox, oy, fm.horizontalAdvance(ch) + px * 0.06))
        self._sprites = (key, out)
        return out

    def _paint_logo(self, p: QPainter, t: float) -> None:
        t0 = self._logo_start()
        if t < t0:
            return
        px = max(56, self.height() // 7)
        sprites = self._logo_sprites(px)
        total = sum(s.adv for s in sprites)
        cx = self.width() / 2
        cy = self.height() * (0.72 if self._mode == motion.FULL else 0.5)
        land = LOGO_LAND_S if self._mode == motion.FULL else REDUCED_S * 0.6
        glitch_on = self._glitch > 0.72
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        x = cx - total / 2
        for i, s in enumerate(sprites):
            pi = _ease_out((t - t0 - i * 0.045) / (land * 0.6))
            if pi <= 0:
                x += s.adv
                continue
            scale = 2.6 - 1.6 * pi              # chega "de perto": profundidade simulada
            jx = (self._glitch - 0.5) * px * 0.18 if glitch_on and i % 3 == self._glitch_slot % 3 else 0.0
            sep = (1 - pi) * px * 0.22 + (px * 0.05 if self._glitch > 0.86 else 0.0)
            p.save()
            p.translate(x + s.adv / 2 + jx, cy)
            p.scale(scale, scale)
            p.translate(-s.ox, -s.oy)
            p.setOpacity(pi)
            if sep > 0.5:                        # aberração cromática (some ao pousar; volta nos glitches)
                p.drawPixmap(QPointF(-sep / scale, 0), s.red)
                p.drawPixmap(QPointF(sep / scale, 0), s.cyan)
            p.drawPixmap(QPointF(0, 0), s.main)
            if glitch_on and i % 2 == self._glitch_slot % 2:   # corte de glitch: faixa deslocada
                dpr = s.main.devicePixelRatio()
                h = s.main.height() / dpr
                band_y = h * (0.3 + 0.4 * self._glitch)
                src = QRectF(0, band_y * dpr, s.main.width(), h * 0.1 * dpr)
                p.drawPixmap(QRectF(px * 0.08, band_y, s.main.width() / dpr, h * 0.1), s.main, src)
            p.restore()
            x += s.adv
        p.setOpacity(1.0)
        tl = t - (t0 + land)                     # flash de scanline quando o logo pousa
        if 0 <= tl < FLASH_S:
            al = int(150 * (1 - tl / FLASH_S))
            p.fillRect(QRectF(0, cy, self.width(), 2), QColor(255, 255, 255, al))
            p.fillRect(self.rect(), QColor(255, 255, 255, al // 6))
        if t >= t0 + land:                       # subtítulo entra depois que o logo pousa
            sub = QFont(theme.mono_family())
            sub.setPixelSize(max(12, px // 6))
            sub.setLetterSpacing(QFont.AbsoluteSpacing, max(2, px // 14))
            p.setFont(sub)
            c = QColor(theme.c("muted"))
            c.setAlphaF(min(1.0, (t - t0 - land) / 0.3))
            p.setPen(c)
            p.drawText(QRectF(0, cy + px * 0.55, self.width(), px * 0.4), Qt.AlignHCenter | Qt.AlignTop,
                       "CENTRAL DE CONTROLES DE TI")


def run_with_splash(ctx, open_app: Callable[[], None]) -> None:
    """Mostra a abertura (se o nível permitir) e depois chama open_app() uma única vez."""
    opened = [False]

    def once():
        if not opened[0]:
            opened[0] = True
            open_app()

    if motion.level() == motion.OFF:
        once()
        return
    try:
        s = BootSplash(ctx, once)
        ctx._splash = s  # mantém referência viva
        s.start()
    except Exception:
        traceback.print_exc()
        once()
