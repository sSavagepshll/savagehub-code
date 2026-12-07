"""Página base: cabeçalho, banner de erro, barra de carregamento e execução assíncrona."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from app.dev.fallbacks import errors
from app.ui import theme
from app.ui.widgets import FlowLayout, loading_bar, relayout


def _ancestors(w, stop):
    p = w.parentWidget()
    while p is not None and p is not stop:
        yield p
        p = p.parentWidget()


class HeadRule(QWidget):
    """Régua sob o título: linha fina + segmento de destaque que cresce ao abrir a página."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self._k = 1.0

    def play(self):
        from app.ui import fx

        def setk(v):
            self._k = float(v)
            self.update()
        fx.tween(self, 0.0, 1.0, 520, setk, key="_fx_rule")

    def paintEvent(self, _):
        p = QPainter(self)
        w = self.width()
        p.fillRect(0, 1, w, 1, QColor(theme.c("border")))
        seg = int(min(96, w) * self._k)
        p.fillRect(0, 0, seg, 3, QColor(theme.c("accent")))
        # marcação de régua a cada 8 px, à direita do segmento
        tick = QColor(theme.c("line"))
        for x in range(seg + 8, min(seg + 8 + 8 * 6, w), 8):
            p.fillRect(x, 0, 1, 3, tick)
        p.end()


class BasePage(QWidget):
    title = ""
    subtitle = ""

    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("page")
        self.ctx = ctx
        self._busy = 0
        self._locking = 0  # operações que travam os busy_widgets (as demais rodam em paralelo)
        self._busy_widgets = []
        self._loaded = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.loading = loading_bar()
        outer.addWidget(self.loading)
        # banner fica fora da área rolável (sempre visível)
        self.banner = QLabel()
        self.banner.setObjectName("banner")
        self.banner.setWordWrap(True)
        self.banner.hide()
        bh = QWidget()
        bh.setObjectName("page")
        bl = QVBoxLayout(bh)
        bl.setContentsMargins(24, 8, 24, 0)
        bl.addWidget(self.banner)
        outer.addWidget(bh)
        # todo o conteúdo rola quando não cabe
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.viewport().setObjectName("page")
        content = QWidget()
        content.setObjectName("page")
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)
        inner = QVBoxLayout(content)
        inner.setContentsMargins(24, 20, 24, 18)
        inner.setSpacing(14)
        head = FlowLayout(hspacing=12, vspacing=8)
        tw = QWidget()
        tv = QVBoxLayout(tw)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(2)
        self.eyebrow = QLabel("")
        self.eyebrow.setObjectName("eyebrow")
        h = QLabel(self.title)
        h.setObjectName("h1")
        s = QLabel(self.subtitle)
        s.setObjectName("sub")
        s.setWordWrap(True)
        tv.addWidget(self.eyebrow)
        tv.addWidget(h)
        tv.addWidget(s)
        aw = QWidget()
        self.actions = FlowLayout(aw, hspacing=8, vspacing=6)
        head.addWidget(tw, 1)
        head.addWidget(aw)
        inner.addLayout(head)
        self.head_rule = HeadRule()
        inner.addWidget(self.head_rule)
        self.body = QVBoxLayout()
        self.body.setSpacing(14)
        inner.addLayout(self.body, 1)
        self._theme_dirty = False
        ctx.theme_changed.connect(self._on_theme_changed)

    # ---- ciclo de vida ----
    def _on_theme_changed(self):
        """Páginas ocultas só marcam o tema como pendente; aplicam ao serem exibidas."""
        if self.isVisible():
            self._apply_theme()
        else:
            self._theme_dirty = True

    def _apply_theme(self):
        self._theme_dirty = False
        self.on_theme()
        if hasattr(self, "_index"):
            self.set_index(*self._index)

    def on_show(self):
        """Chamado quando a página é exibida. Carrega na primeira vez."""
        if self._theme_dirty:
            self._apply_theme()
        self.head_rule.play()
        if not self._loaded:
            self._loaded = True
            from app.ui import fx
            from app.ui.widgets import Card
            cards = [c for c in self.findChildren(Card) if not any(isinstance(a, Card) for a in _ancestors(c, self))]
            fx.stagger([c for c in cards if c.isVisibleTo(self)][:12])
            self.refresh()

    def set_index(self, i: int, total: int):
        self._index = (i, total)
        mx = theme.current_name == "matrix"
        self.eyebrow.setText(f"> {i:02d}/{total:02d}" if mx else f"{i:02d} / {total:02d}")

    def refresh(self):
        pass

    def relayout(self):
        relayout(self)
        QTimer.singleShot(0, lambda: relayout(self))
        QTimer.singleShot(150, lambda: relayout(self))

    def showEvent(self, e):
        super().showEvent(e)
        self.relayout()

    def on_theme(self):
        pass

    # ---- estado ----
    def busy_widgets(self, *widgets):
        self._busy_widgets.extend(widgets)

    def show_error(self, text: str, kind: str = "error"):
        self.banner.setProperty("kind", kind)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        was_hidden = self.banner.isHidden()
        self.banner.setText(text)
        if was_hidden and self.isVisible():
            from app.ui import fx
            fx.reveal_height(self.banner)
        else:
            self.banner.show()

    def clear_error(self):
        self.banner.hide()

    def _set_busy(self, delta: int, lock: bool = True):
        self._busy += delta
        if lock:
            self._locking += delta
        busy = self._busy > 0
        self.loading.setVisible(busy)  # indicador global: há operação em andamento
        for w in self._busy_widgets:
            w.setEnabled(self._locking <= 0)
        self.on_busy(busy)

    def on_busy(self, busy: bool):
        pass

    @property
    def is_busy(self) -> bool:
        return self._busy > 0

    # ---- execução ----
    def run(self, fn, *args, on_ok, interactive: bool = True, on_fail=None, _tries: int = 0,
            lock: bool = True):
        """Executa fn(*args) no AsyncRunner. Trata NeedCredentials (diálogo + repetição) e HubError.

        lock=False: não desabilita os busy_widgets (a página controla o estado por item),
        permitindo várias operações simultâneas."""
        if self._busy == 0:
            self.clear_error()
        self._set_busy(+1, lock)

        def ok(res):
            try:
                on_ok(res)
            except Exception as e:  # nunca deixar vazar traceback para o usuário
                self.show_error(f"Falha ao exibir o resultado: {e}")
            self.relayout()

        def err(e):
            if isinstance(e, errors.NeedCredentials) and _tries < 2:
                if interactive:
                    def after(granted):
                        if granted:
                            self.run(fn, *args, on_ok=on_ok, interactive=interactive, on_fail=on_fail, _tries=_tries + 1, lock=lock)
                        else:
                            self.show_error("Operação cancelada: credenciais não informadas.", "info")
                            if on_fail:
                                on_fail(e)
                    self.ctx.request_credentials(e.scope, after)
                else:
                    self.show_error("Credenciais necessárias. Atualize manualmente para informar a senha.", "info")
                    if on_fail:
                        on_fail(e)
                return
            if isinstance(e, errors.AuthError):
                self.ctx.credentials_changed.emit()
                msg = (getattr(e, "message", "") or "Credencial recusada.") + " Tente novamente com a senha correta."
            elif isinstance(e, errors.HubError):
                msg = getattr(e, "message", "") or str(e) or "Erro ao executar a operação."
            else:
                msg = f"Erro inesperado: {e}"
            self.show_error(msg)
            if on_fail:
                on_fail(e)

        self.ctx.runner.submit(fn, *args, on_success=ok, on_error=err, on_finished=lambda: (self._set_busy(-1, lock), self.relayout()))
