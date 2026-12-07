r"""Gera app/assets/savagehub.ico e savagehub_256.png.
Conceito: paralelogramo estilo PowerShell, verde Matrix, prompt ">_" neon,
tres garras rasgando o canto direito, chuva Matrix sutil (64px+). Sem texto, sem contorno.
Uso: .venv\Scripts\python tools/make_app_icon.py [preview.png]"""
import pathlib, struct, sys, random
from PySide6.QtCore import Qt, QPointF, QRectF, QBuffer, QByteArray, QIODevice
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient,
                           QPainter, QPen, QPainterPath, QPolygonF)

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "assets"
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
NEON = QColor("#39ff6a")
NEON2 = QColor("#8cffa5")
CHARS = "0123456789ABCDEFXZ:=+*<>"


def rounded_poly(pts, r):
    path = QPainterPath(); n = len(pts)
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        def toward(a, b, d):
            dx, dy = b[0] - a[0], b[1] - a[1]; L = (dx * dx + dy * dy) ** 0.5
            return QPointF(a[0] + dx / L * d, a[1] + dy / L * d)
        a = toward(p1, p0, r); b = toward(p1, p2, r)
        if i == 0: path.moveTo(a)
        else: path.lineTo(a)
        path.quadTo(QPointF(*p1), b)
    path.closeSubpath()
    return path


def snap(v, s):
    return round(v) if s <= 32 else v


def render(s: int) -> QImage:
    img = QImage(s, s, QImage.Format_ARGB32); img.fill(0)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    small = s <= 24
    m = 0.5 if s <= 24 else s * 0.02
    sk = 0.27 * s  # inclinacao
    T, B = m, s - m
    L, R = m, s - m
    poly = [(L + sk, T), (R, T), (R - sk, B), (L, B)]
    if s <= 32:
        poly = [(round(x), round(y)) for x, y in poly]
    shape = rounded_poly(poly, s * (0.07 if s > 16 else 0.06))
    g = QLinearGradient(0, T, 0, B)
    g.setColorAt(0, QColor("#0f5226")); g.setColorAt(1, QColor("#062010"))
    p.setPen(Qt.NoPen); p.setBrush(g); p.drawPath(shape)

    # chuva Matrix (so ASCII existente na Consolas)
    if s >= 64:
        p.save(); p.setClipPath(shape)
        rnd = random.Random(11)
        fpx = max(7, int(s * 0.07))
        f = QFont(); f.setFamilies(["Consolas"]); f.setPixelSize(fpx); p.setFont(f)
        fm = QFontMetricsF(f); ok = [c for c in CHARS if fm.inFontUcs4(ord(c))]
        cols = 10; step = s / cols
        for c in range(cols):
            x = c * step + step * 0.2
            n = rnd.randint(5, 10); head = T + (n + rnd.randint(0, 4)) * fpx * 1.1
            for k in range(n):
                y = head - (n - 1 - k) * fpx * 1.1
                a = int(18 + 70 * (k / (n - 1))) if k < n - 1 else 85
                col = QColor(140, 255, 165, a) if k == n - 1 else QColor(57, 255, 106, a)
                p.setPen(col); p.drawText(QPointF(x, y), rnd.choice(ok))
        p.restore()

    # garras: cortes preenchidos neon, rasgando alem da borda
    if s >= 20:
        n = 3 if s >= 32 else 2
        thin = s < 32
        w = 0.5 if thin else max(1.2, s * 0.026)
        for i in range(n):
            off = (i - (n - 1) / 2) * s * (0.085 if not thin else 0.1)
            x0, y0 = 0.89 * s + off, 0.16 * s
            x1, y1 = 0.63 * s + off, 0.99 * s
            dx, dy = x1 - x0, y1 - y0; Ln = (dx * dx + dy * dy) ** 0.5
            ux, uy2 = -dy / Ln, dx / Ln
            def claw(wd):
                mx, my = x0 + dx * 0.42, y0 + dy * 0.42
                return QPolygonF([QPointF(x0, y0), QPointF(mx + ux * wd, my + uy2 * wd), QPointF(x1, y1), QPointF(mx - ux * wd, my - uy2 * wd)])
            p.setPen(Qt.NoPen)
            if not thin:
                p.setBrush(QColor(57, 255, 106, 45)); p.drawPolygon(claw(w * 2.0))
            p.setBrush(NEON); p.drawPolygon(claw(w))
            if not thin:
                p.setBrush(QColor("#b6ffc8")); p.drawPolygon(claw(w * 0.45))

    # prompt ">_"
    lw = {16: 2.0, 20: 2.0, 24: 2.5}.get(s, s * 0.105)
    if s <= 20:
        cx0, cx1, cy, hh, uy, ux0, ux1 = 0.17, 0.46, 0.44, 0.27, 0.74, 0.50, 0.74
    else:
        cx0, cx1, cy, hh, uy, ux0, ux1 = 0.22, 0.43, 0.46, 0.20, 0.72, 0.45, 0.60
    cx0, cx1, cy, hh, uy, ux0, ux1 = [v * s for v in (cx0, cx1, cy, hh, uy, ux0, ux1)]
    if s <= 32:
        cx0, cx1, cy, hh, uy, ux0, ux1 = [round(v) for v in (cx0, cx1, cy, hh, uy, ux0, ux1)]
        uy = uy + (0.5 if round(lw) % 2 else 0) if False else uy
    path = QPainterPath()
    path.moveTo(cx0, cy - hh); path.lineTo(cx1, cy); path.lineTo(cx0, cy + hh)
    col = NEON2 if s >= 32 else NEON
    if s >= 32:
        p.save(); p.setClipPath(shape)
        p.setPen(QPen(QColor(57, 255, 106, 30), lw * 1.6, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
        p.setBrush(Qt.NoBrush); p.drawPath(path)
        p.restore()
    p.setPen(QPen(col, lw, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
    p.setBrush(Qt.NoBrush); p.drawPath(path)
    p.setPen(Qt.NoPen); p.setBrush(col)
    p.drawRect(QRectF(ux0, uy - lw * 0.4, ux1 - ux0, lw * 0.8))
    p.end()
    return img


def png_bytes(img):
    b = QByteArray(); buf = QBuffer(b); buf.open(QIODevice.WriteOnly); img.save(buf, "PNG"); return bytes(b)


def preview(imgs, path):
    sizes = [16, 20, 24, 32, 48, 64]
    w1 = sum(s + 12 for s in sizes) + 12
    w4 = sum(s * 4 + 12 for s in sizes) + 12
    W = max(w1 + 256 + 24, w4); H = 2 * (256 + 24 + 64 * 4 + 24)
    pv = QImage(W, H, QImage.Format_ARGB32); q = QPainter(pv)
    band = H // 2
    for bi, bg in enumerate([QColor("#202020"), QColor("#f3f3f3")]):
        y0 = bi * band; q.fillRect(0, y0, W, band, bg)
        x = 12
        for s in sizes:
            q.drawImage(x, y0 + 12, imgs[s]); x += s + 12
        q.drawImage(x + 12, y0 + 12, imgs[256])
        x = 12; y4 = y0 + 12 + 256 + 12
        for s in sizes:
            q.drawImage(x, y4, imgs[s].scaled(s * 4, s * 4, Qt.IgnoreAspectRatio, Qt.FastTransformation)); x += s * 4 + 12
    q.end(); pv.save(path)


def main():
    QGuiApplication.instance() or QGuiApplication([])
    OUT.mkdir(parents=True, exist_ok=True)
    imgs = {s: render(s) for s in SIZES}
    pngs = [png_bytes(imgs[s]) for s in SIZES]
    head = struct.pack("<HHH", 0, 1, len(SIZES)); off = 6 + 16 * len(SIZES); ent = b""
    for s, d in zip(SIZES, pngs):
        ent += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(d), off); off += len(d)
    (OUT / "savagehub.ico").write_bytes(head + ent + b"".join(pngs))
    imgs[256].save(str(OUT / "savagehub_256.png"))
    if len(sys.argv) > 1:
        preview(imgs, sys.argv[1])


if __name__ == "__main__":
    main()
