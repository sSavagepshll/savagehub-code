from __future__ import annotations

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QStackedWidget,
                               QSystemTrayIcon, QTableWidget, QTabWidget, QVBoxLayout, QWidget)

from app.ui import theme
from app.ui.keyboard import KeyboardNavFilter, configure_keyboard_tree
from app.ui.pages.alertas import AlertasPage
from app.ui.pages.auditoria import AuditoriaPage
from app.ui.pages.configuracoes import ConfiguracoesPage
from app.ui.pages.inventario import InventarioPage
from app.ui.pages.sessoes import SessoesPage
from app.ui.pages.estacoes import EstacoesPage
from app.ui.pages.logs import LogsPage
from app.ui.pages.painel import PainelPage
from app.ui.pages.seguranca import SegurancaPage
from app.ui.pages.servicos import ServicosPage
from app.ui.pages.wallpaper import WallpaperPage
from app.ui.matrix import MatrixRain
from app.ui.widgets import SevBadge, make_icon

MIN_W, MIN_H, SIDE_W, SIDE_COMPACT, COMPACT_BELOW = 720, 480, 210, 64, 1000
APP_NAME = "SavageHub"
SUBTITLE = "Central de Controles de TI - Empresa Exemplo"
TITLE = f"{APP_NAME} | {SUBTITLE}"
NAV = [("Painel", "dashboard", PainelPage), ("Alertas", "bell", AlertasPage), ("Segurança", "radar", SegurancaPage),
       ("Serviços", "gear", ServicosPage), ("Logs", "list", LogsPage), ("Estações", "monitor", EstacoesPage),
       ("Sessões RDP", "users", SessoesPage), ("Inventário", "server", InventarioPage), ("Wallpaper", "image", WallpaperPage),
       ("Auditoria", "shield", AuditoriaPage), ("Configurações", "sliders", ConfiguracoesPage)]


class MainWindow(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.parent_window = self
        ctx.nav_to = self.nav_to
        self._quitting = False
        self.badge = None
        self.setWindowTitle(TITLE)
        self.compact = False
        self.badge_lay = None
        _sc = QGuiApplication.primaryScreen()
        av = _sc.availableGeometry() if _sc else None
        self.setMinimumSize(min(MIN_W, av.width()) if av else MIN_W, min(MIN_H, av.height()) if av else MIN_H)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(SIDE_W)
        self.side = side
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        self.side_scroll = QScrollArea()
        self.side_scroll.setWidgetResizable(True)
        self.side_scroll.setFrameShape(QFrame.NoFrame)
        self.side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.side_scroll.setObjectName("sideScroll")
        self.side_scroll.viewport().setObjectName("sideInner")
        inner = QWidget()
        inner.setObjectName("sideInner")
        self.side_scroll.setWidget(inner)
        sl.addWidget(self.side_scroll)
        sv = self.sv = QVBoxLayout(inner)
        sv.setContentsMargins(12, 18, 12, 14)
        sv.setSpacing(4)
        brand = self.brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        corp = QLabel("CENTRAL DE TI\nEMPRESA EXEMPLO")
        corp.setObjectName("brandSub")
        self.corp = corp
        sv.addWidget(brand)
        sv.addWidget(corp)
        sv.addSpacing(16)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.stack = QStackedWidget()
        self.pages = []
        self.navs = []
        for i, (name, icon, cls) in enumerate(NAV):
            b = QPushButton("  " + name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setIconSize(QSize(20, 20))
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b, i)
            sv.addWidget(b)
            if name == "Alertas":
                bl = QHBoxLayout(b)
                bl.setContentsMargins(0, 2, 8, 2)
                bl.addStretch(1)
                self.badge = SevBadge()
                bl.addWidget(self.badge)
                self.badge_lay = bl
            self.navs.append((b, icon))
            page = cls(ctx)
            self.pages.append(page)
            self.stack.addWidget(page)
        self.nav_ind = QFrame(inner)
        self.nav_ind.setObjectName("navIndicator")
        self.nav_ind.setGeometry(0, 0, 3, 0)
        self.nav_ind.raise_()
        self._side_inner = inner
        for i, p in enumerate(self.pages):
            p.set_index(i + 1, len(self.pages))
        for p in self.pages:
            for lb in p.findChildren(QLabel):
                if lb.objectName() in ("muted", "sub", "banner"):
                    lb.setWordWrap(True)
            for sb in p.findChildren(QAbstractSpinBox):
                sb.setMinimumWidth(100)
        self.rain = MatrixRain()
        from app.ui import motion
        motion.notifier.changed.connect(self._on_motion_changed)
        sv.addWidget(self.rain, 1)
        self._cursor_on = True
        self._blink = QTimer(self)
        self._blink.setInterval(550)
        self._blink.timeout.connect(self._blink_brand)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("nav")
        self.theme_btn.setIconSize(QSize(20, 20))
        self.theme_btn.clicked.connect(self.toggle_theme)
        sv.addWidget(self.theme_btn)
        ver = QLabel("v" + str(ctx.config.get("Versao", "")) + ("  (demonstração)" if ctx.demo else ""))
        ver.setObjectName("muted")
        self.ver = ver
        sv.addWidget(ver)
        h.addWidget(side)
        h.addWidget(self.stack, 1)

        self.group.idClicked.connect(self.go)
        self.s_user = QLabel()
        self.s_srv = QLabel()
        self.s_cred = QLabel()
        self.s_keys = QLabel("Atalhos: F5 atualizar | Ctrl+F filtrar | Alt+M menu | F1 ajuda")
        self.s_keys.setObjectName("muted")
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        for w in (self.s_user, self.s_srv, self.s_cred):
            sb.addWidget(w)
        sb.addPermanentWidget(self.s_keys)
        ctx.credentials_changed.connect(self.update_status)
        ctx.theme_changed.connect(self.restyle)
        self.restyle()
        self.update_status()
        self.navs[0][0].setChecked(True)
        self.go(0)
        self._init_keyboard()
        self._init_geometry()
        self._watch_screens()
        self._init_tray()
        svc = ctx.alert_service
        if svc:
            svc.counts_changed.connect(self._counts)
            svc.new_incidents.connect(self._notify)
            self._counts(svc.counts)

    # ---- navegação e teclado ----
    def _init_keyboard(self):
        configure_keyboard_tree(self)
        self._kb_filter = KeyboardNavFilter(self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._kb_filter)
        self._shortcuts: list[QShortcut] = []

        def bind(seq: str, fn):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.WindowShortcut)
            sc.activated.connect(fn)
            self._shortcuts.append(sc)

        bind("F5", self._refresh_current)
        bind("Ctrl+R", self._refresh_current)
        bind("Ctrl+F", self.focus_current_filter)
        bind("Alt+M", self.focus_sidebar)
        bind("Ctrl+Tab", lambda: self._cycle_tab(+1))
        bind("Ctrl+Shift+Tab", lambda: self._cycle_tab(-1))
        bind("Ctrl+S", self._save_current)
        bind("F1", self.show_shortcuts_help)

        keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-"]
        for i, ((b, _), (name, _, _)) in enumerate(zip(self.navs, NAV)):
            if i < len(keys):
                k = keys[i]
                bind(f"Alt+{k}", lambda idx=i: self._nav_idx(idx))
                if not self.compact:
                    b.setToolTip(f"{name} (Alt+{k})")

    def _nav_idx(self, idx: int):
        if 0 <= idx < len(self.navs):
            self.navs[idx][0].setChecked(True)
            self.go(idx)
            self.focus_current_page()

    def _refresh_current(self):
        p = self.stack.currentWidget()
        if p is not None and not getattr(p, "is_busy", False) and hasattr(p, "refresh"):
            p.refresh()

    def _save_current(self):
        p = self.stack.currentWidget()
        if p is not None and not getattr(p, "is_busy", False) and hasattr(p, "save"):
            p.save()

    def _cycle_tab(self, step: int):
        p = self.stack.currentWidget()
        if p is not None:
            tabs = p.findChild(QTabWidget)
            if tabs is not None and tabs.count() > 1:
                tabs.setCurrentIndex((tabs.currentIndex() + step) % tabs.count())
                return
        cur = self.stack.currentIndex()
        self._nav_idx((cur + step) % len(self.navs))

    def focus_sidebar(self):
        idx = self.stack.currentIndex()
        if 0 <= idx < len(self.navs):
            self.navs[idx][0].setFocus(Qt.ShortcutFocusReason)

    def _active_container(self) -> QWidget | None:
        p = self.stack.currentWidget()
        if p is None:
            return None
        tabs = p.findChild(QTabWidget)
        if tabs is not None and tabs.currentWidget() is not None:
            return tabs.currentWidget()
        return p

    def focus_current_filter(self):
        cont = self._active_container()
        if cont is None:
            return
        for le in cont.findChildren(QLineEdit):
            if le.isVisible() and le.isEnabled():
                le.setFocus(Qt.ShortcutFocusReason)
                le.selectAll()
                return

    def focus_current_table(self):
        cont = self._active_container()
        if cont is None:
            return
        for tbl in cont.findChildren(QTableWidget):
            if tbl.isVisible() and tbl.isEnabled():
                tbl.setFocus(Qt.ShortcutFocusReason)
                if tbl.rowCount() > 0 and tbl.currentRow() < 0:
                    tbl.selectRow(0)
                return

    def focus_current_page(self):
        cont = self._active_container()
        if cont is None:
            return
        for cls in (QLineEdit, QTableWidget, QPushButton):
            for w in cont.findChildren(cls):
                if w.isVisible() and w.isEnabled() and w.focusPolicy() != Qt.NoFocus:
                    w.setFocus(Qt.TabFocusReason)
                    return

    def show_shortcuts_help(self):
        QMessageBox.information(
            self,
            "Atalhos de teclado — SavageHub",
            "Navegação geral:\n"
            "  Tab / Shift+Tab   — avançar / voltar entre controles\n"
            "  Enter / Espaço    — ativar botão, alternar checkbox ou abrir menu\n"
            "  Setas (no menu)   — navegar na barra lateral (Direita entra na tela)\n"
            "  Alt+M             — focar menu lateral\n"
            "  Alt+1..0 / Alt+-  — abrir tela diretamente\n"
            "  Ctrl+Tab          — alternar abas (Segurança) ou telas\n\n"
            "Ações na tela atual:\n"
            "  F5 / Ctrl+R       — atualizar / varrer\n"
            "  Ctrl+F            — focar campo de filtro\n"
            "  Esc               — limpar filtro ou fechar diálogo\n"
            "  Ctrl+S            — salvar configurações\n"
            "  Ctrl+Enter        — enviar nos diálogos de mensagem",
        )

    def nav_to(self, name: str):
        for i, (n, _, _) in enumerate(NAV):
            if n == name:
                self.navs[i][0].setChecked(True)
                self.go(i)
                return

    # ---- alertas / bandeja ----
    def _counts(self, c: dict):
        n = int(c.get("crit", 0))
        if self.badge:
            self.badge.set_count(n)
        if self.tray:
            self.tray.setToolTip(TITLE + (f" - {n} incidente(s) crítico(s)" if n else " - sem incidentes críticos"))

    def _init_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self._tray_icon(), self)
        menu = QMenu()
        a_open = QAction("Abrir", menu)
        a_chk = QAction("Verificar agora", menu)
        a_quit = QAction("Sair", menu)
        a_open.triggered.connect(self.show_from_tray)
        a_chk.triggered.connect(lambda: self.ctx.alert_service and self.ctx.alert_service.run_now())
        a_quit.triggered.connect(self.quit_app)
        for a in (a_open, a_chk):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(a_quit)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) and self.show_from_tray())
        self.tray.messageClicked.connect(lambda: (self.show_from_tray(), self.nav_to("Alertas")))
        self.tray.show()

    def _tray_icon(self) -> QIcon:
        from app.ui.app_icon import app_icon
        return app_icon()

    def _notify(self, new: list):
        if not self.tray or not self.ctx.config.get("Alertas", {}).get("Notificar", True):
            return
        crit = [i for i in new if i.get("severity") == "crit"]
        icon = QSystemTrayIcon.Critical if crit else QSystemTrayIcon.Warning
        if len(new) == 1:
            self.tray.showMessage(new[0]["title"], new[0].get("detail") or "Novo incidente detectado.", icon, 10000)
        else:
            self.tray.showMessage(f"{len(new)} novos incidentes", "; ".join(i["title"] for i in new[:3]) + ("..." if len(new) > 3 else ""),
                                  icon, 10000)

    def show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self._quitting = True
        if self.ctx.alert_service:
            self.ctx.alert_service.stop()
        if self.tray:
            self.tray.hide()
        self.close()
        QApplication.quit()

    def closeEvent(self, e):
        if self.tray and self.tray.isVisible() and not self._quitting:
            self._save_geometry()
            e.ignore()
            self.hide()
            if not getattr(self, "_told", False):
                self._told = True
                self.tray.showMessage(TITLE, "O aplicativo continua vigiando em segundo plano. Use o ícone da bandeja para abrir ou sair.",
                                      QSystemTrayIcon.Information, 6000)
            return
        self._save_geometry()
        super().closeEvent(e)
        QApplication.quit()

    def relayout_all(self):
        from app.ui.widgets import relayout
        for p in self.pages:
            p.relayout()
        relayout(self.centralWidget())

    def go(self, i: int):
        from app.ui import fx
        if self.stack.currentIndex() != i:
            fx.crossfade(self.stack, 220, slide=18)
        self.stack.setCurrentIndex(i)
        self.pages[i].on_show()
        self._place_indicator(animated=True)

    def _place_indicator(self, animated: bool = False):
        """Barra de destaque do menu: desliza até o item ativo."""
        from app.ui import fx
        from PySide6.QtCore import QRect
        idx = self.stack.currentIndex()
        if not (0 <= idx < len(self.navs)) or not hasattr(self, "nav_ind"):
            return
        b = self.navs[idx][0]
        r = QRect(b.x(), b.y(), 3, b.height())
        if b.height() <= 0:
            QTimer.singleShot(0, self._place_indicator)
            return
        self.nav_ind.raise_()
        if animated and self.nav_ind.height() > 0:
            fx.slide_geometry(self.nav_ind, r, 280)
        else:
            self.nav_ind.setGeometry(r)

    def toggle_theme(self):
        from app.ui import fx
        cw = self.centralWidget()
        order = theme.ORDER
        nxt = order[(order.index(theme.current_name) + 1) % len(order)]
        # snapshot da tela atual; o restyle pesado roda com repaints suspensos
        # e a animação só começa depois, já sobre o conteúdo novo
        fx.crossfade(cw, 380, start=False)
        cw.setUpdatesEnabled(False)
        try:
            self.ctx.set_theme(nxt)
        finally:
            cw.setUpdatesEnabled(True)
        fx.crossfade_start(cw)

    def restyle(self):
        col = theme.c("muted")
        for b, icon in self.navs:
            b.setIcon(make_icon(icon, col))
        order = theme.ORDER
        nxt = order[(order.index(theme.current_name) + 1) % len(order)]
        self.theme_btn.setIcon(make_icon("moon" if nxt == "dark" else "sun", col))
        self.theme_btn.setText("" if self.compact else f"  Tema: {theme.LABELS[nxt]}")
        self.theme_btn.setToolTip(f"Tema: {theme.LABELS[nxt]}")
        matrix = theme.current_name == "matrix"
        self.rain.set_active(matrix and not self.compact and getattr(self, "_anim_on", True))
        self.rain.setVisible(not self.compact)
        if matrix:
            self._blink.start()
        else:
            self._blink.stop()
        self._cursor_on = True
        self._blink_brand()
        self.update_status()

    def _blink_brand(self):
        if self.compact:
            self.brand.setText("SH")
        elif theme.current_name == "matrix":
            self.brand.setText("> SAVAGEHUB" + ("█" if self._cursor_on else " "))
            self._cursor_on = not self._cursor_on
        else:
            self.brand.setText(APP_NAME.upper())

    def update_status(self):
        c = self.ctx
        narrow = self.width() < 900
        self.s_user.setText(f"Operador: {c.operator}")
        self.s_srv.setText(f"Servidor: {c.config.get('Servidor', {}).get('Nome', '?')}")
        self.s_user.setVisible(self.width() >= 760)
        self.s_srv.setVisible(not narrow)
        if hasattr(self, "s_keys"):
            self.s_keys.setVisible(self.width() >= 1120)

        def dot(ok):
            return f"<span style='color:{theme.c('ok') if ok else theme.c('warn')}'>■</span>"
        sv_ok, es_ok = c.store.has("servidor"), c.store.has("estacoes")
        if narrow:
            self.s_cred.setText(f"Cred.: srv {dot(sv_ok)}  est {dot(es_ok)}")
        else:
            self.s_cred.setText(f"Credenciais: servidor {dot(sv_ok)} {'ativa' if sv_ok else 'pendente'}  |  "
                                f"estações {dot(es_ok)} {'ativa' if es_ok else 'pendente'}")

    # ---- responsividade ----
    def _default_geometry(self):
        av = (QGuiApplication.primaryScreen() or QGuiApplication.screens()[0]).availableGeometry()
        w = max(self.minimumWidth(), min(1400, int(av.width() * 0.8), av.width()))
        h = max(self.minimumHeight(), min(860, int(av.height() * 0.8), av.height()))
        self.resize(w, h)
        self.move(av.x() + (av.width() - w) // 2, av.y() + (av.height() - h) // 2)

    def _init_geometry(self):
        self._default_geometry()
        st = QSettings("SavageHub", "CentralTI")
        geo = st.value("geometry")
        self._start_max = False
        try:
            if geo is not None and self.restoreGeometry(geo):
                fg = self.frameGeometry()
                ok = False
                for sc in QGuiApplication.screens():
                    r = sc.availableGeometry().intersected(fg)
                    if r.width() >= 150 and r.height() >= 100:
                        ok = True
                if not ok or self.width() < self.minimumWidth() or self.height() < self.minimumHeight():
                    self.setWindowState(Qt.WindowNoState)
                    self._default_geometry()
                else:
                    self._start_max = str(st.value("maximized", "false")).lower() == "true"
        except Exception:
            self._default_geometry()

    def _save_geometry(self):
        st = QSettings("SavageHub", "CentralTI")
        st.setValue("maximized", self.isMaximized())
        if not self.isMinimized() and self.isVisible() and self.width() >= self.minimumWidth() and self.height() >= self.minimumHeight():
            st.setValue("geometry", self.saveGeometry())

    # ---- blindagem contra mudança de monitor/resolução/DPI ----
    def _screen_for_window(self):
        sc = None
        wh = self.windowHandle()
        if wh is not None:
            sc = wh.screen()
        return sc or QGuiApplication.primaryScreen() or (QGuiApplication.screens() or [None])[0]

    def _watch_screens(self):
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(250)
        self._fit_timer.timeout.connect(self._fit_to_screen)
        app = QGuiApplication.instance()
        app.screenAdded.connect(self._on_screens_changed)
        app.screenRemoved.connect(self._on_screens_changed)
        app.primaryScreenChanged.connect(self._on_screens_changed)
        self._hooked = set(QGuiApplication.screens())
        for sc in self._hooked:
            self._hook_screen(sc)
        self._hooked_handle = None

    def _hook_screen(self, sc):
        try:
            sc.availableGeometryChanged.connect(self._on_screens_changed)
            sc.geometryChanged.connect(self._on_screens_changed)
            sc.logicalDotsPerInchChanged.connect(self._on_screens_changed)
        except Exception:
            pass

    def _on_screens_changed(self, *_):
        for sc in QGuiApplication.screens():
            if sc not in getattr(self, "_hooked", set()):
                self._hooked = getattr(self, "_hooked", set()) | {sc}
                self._hook_screen(sc)
        self._fit_timer.start()

    # ---- animações: pausa com a janela oculta/minimizada; reconfigura ao trocar o nível ----
    def set_animations_running(self, on: bool) -> None:
        from app.ui.radar import NetworkRadar
        from app.ui.widgets import TrendChart
        self._anim_on = on
        if not hasattr(self, "rain"):  # eventos de janela durante o __init__
            return
        self.rain.set_active(on and theme.current_name == "matrix" and not self.compact)
        for r in self.findChildren(NetworkRadar):
            r.set_running(on)
        for ch in self.findChildren(TrendChart):
            ch.set_running(on)

    def _on_motion_changed(self, *_):
        self.set_animations_running(getattr(self, "_anim_on", True))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            self.set_animations_running(not self.isMinimized() and self.isVisible())

    def hideEvent(self, e):
        super().hideEvent(e)
        self.set_animations_running(False)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.isMinimized():
            self.set_animations_running(True)
        wh = self.windowHandle()
        if wh is not None and wh is not getattr(self, "_hooked_handle", None):
            self._hooked_handle = wh
            wh.screenChanged.connect(self._on_screens_changed)
        self._fit_timer.start()
        QTimer.singleShot(0, self._place_indicator)

    def _fit_to_screen(self):
        """Garante tamanho e posição utilizáveis na tela atual (nunca maior que a área útil, nunca fora dela)."""
        try:
            if self.isMinimized() or self.isFullScreen() or not self.isVisible():
                return
            sc = self._screen_for_window()
            if sc is None:
                return
            av = sc.availableGeometry()
            self.setMinimumSize(min(MIN_W, av.width()), min(MIN_H, av.height()))
            if self.isMaximized():
                return
            fg = self.frameGeometry()
            w = max(self.minimumWidth(), min(self.width(), av.width() - (fg.width() - self.width())))
            h = max(self.minimumHeight(), min(self.height(), av.height() - (fg.height() - self.height())))
            if (w, h) != (self.width(), self.height()):
                self.resize(w, h)
                fg = self.frameGeometry()
            x = min(max(fg.x(), av.x()), av.x() + max(0, av.width() - fg.width()))
            y = min(max(fg.y(), av.y()), av.y() + max(0, av.height() - fg.height()))
            if (x, y) != (fg.x(), fg.y()):
                self.move(x, y)
        except Exception:
            self._default_geometry()

    def show_initial(self):
        if getattr(self, "_start_max", False):
            self.showMaximized()
        else:
            self.show()

    def set_compact(self, on: bool):
        if on == self.compact:
            return
        self.compact = on
        self.side.setFixedWidth(SIDE_COMPACT if on else SIDE_W)
        self.sv.setContentsMargins(*((8, 12, 8, 10) if on else (12, 18, 12, 14)))
        for (b, _), (name, _, _) in zip(self.navs, NAV):
            b.setText("" if on else "  " + name)
            b.setToolTip(name if on else "")
            b.setStyleSheet("padding: 8px 0px;" if on else "")
        self.corp.setVisible(not on)
        self.ver.setVisible(not on)
        self.theme_btn.setStyleSheet("padding: 8px 0px;" if on else "")
        if self.badge_lay is not None:
            self.badge_lay.setAlignment(self.badge, Qt.AlignRight | (Qt.AlignTop if on else Qt.AlignVCenter))
            self.badge_lay.setContentsMargins(0, 0 if on else 2, 2 if on else 8, 2)
        self.restyle()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.set_compact(self.width() < COMPACT_BELOW)
        self.update_status()
        QTimer.singleShot(0, self._place_indicator)
