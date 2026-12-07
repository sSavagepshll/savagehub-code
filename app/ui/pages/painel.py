from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox)

from app.ui.pages.base import BasePage
from app.ui import theme
from app.ui.widgets import ResponsiveGrid, BarRow, Card, StatCard, TrendChart, parse_dt, sev_state, usage_state


def fmt_uptime(s: int) -> str:
    d, r = divmod(int(s), 86400)
    h, r = divmod(r, 3600)
    return f"{d}d {h}h {r // 60}min"


class PainelPage(BasePage):
    title = "Painel"
    subtitle = "Visão geral do servidor, serviços e estações"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.btn = QPushButton("Atualizar")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self.refresh)
        self.auto = QCheckBox("Atualização automática a cada")
        self.auto.setChecked(True)
        self.secs = QSpinBox()
        self.secs.setRange(5, 3600)
        self.secs.setSuffix(" s")
        self.secs.setMinimumWidth(80)
        self.secs.setValue(30 if ctx.demo else int(ctx.config.get("Monitor", {}).get("IntervaloSegundos", 60)))
        self.actions.addWidget(self.auto)
        self.actions.addWidget(self.secs)
        self.actions.addWidget(self.btn)
        self.busy_widgets(self.btn)

        g = ResponsiveGrid(200, 4)
        self.c_run = StatCard("Serviços rodando", better="up")
        self.c_stop = StatCard("Serviços parados", better="down")
        self.c_on = StatCard("Máquinas online", better="up")
        self.c_off = StatCard("Máquinas offline", better="down")
        for c in (self.c_run, self.c_stop, self.c_on, self.c_off):
            g.add(c)
        self.body.addWidget(g)

        self.strip = QFrame()
        self.strip.setObjectName("card")
        sl = QHBoxLayout(self.strip)
        sl.setContentsMargins(16, 10, 16, 10)
        self.strip_lbl = QLabel("")
        self.strip_lbl.setTextFormat(Qt.RichText)
        self.strip_lbl.setWordWrap(True)
        self.strip_btn = QPushButton("Ver alertas")
        self.strip_btn.clicked.connect(lambda: self.ctx.nav_to and self.ctx.nav_to("Alertas"))
        sl.addWidget(self.strip_lbl, 1)
        sl.addWidget(self.strip_btn)
        self.body.addWidget(self.strip)
        self._inc: list[dict] = []
        crow = ResponsiveGrid(250, 3)
        self.ch_cpu = TrendChart("CPU - 24 h", limit=float(ctx.config.get("Alertas", {}).get("CpuPct", 90)))
        self.ch_mem = TrendChart("Memória - 24 h", limit=float(ctx.config.get("Alertas", {}).get("MemPct", 92)))
        self.ch_dsk = TrendChart("Disco (mais cheio) - 24 h", limit=float(ctx.config.get("Alertas", {}).get("DiscoPctAviso", 80)))
        for ch in (self.ch_cpu, self.ch_mem, self.ch_dsk):
            ch.setMinimumHeight(120)
            crow.add(ch)
        self.body.addWidget(crow)

        row = ResponsiveGrid(340, 3)
        self.srv = Card("Servidor")
        self.cpu = BarRow("CPU")
        self.mem = BarRow("Memória")
        self.srv.lay.addWidget(self.cpu)
        self.srv.lay.addWidget(self.mem)
        self.disk_rows: dict[str, BarRow] = {}
        self.disk_box = self.srv.lay
        self.up = QLabel("")
        self.up.setObjectName("muted")
        self.srv.lay.addStretch(1)
        self.srv.lay.addWidget(self.up)
        self.top = Card("Maiores consumos de memória")
        self.top_lbl = QLabel("--")
        self.top_lbl.setWordWrap(True)
        self.top.lay.addWidget(self.top_lbl)
        self.top.lay.addStretch(1)
        self.last = QLabel("")
        self.last.setObjectName("muted")
        self.top.lay.addWidget(self.last)
        from app.ui.radar import NetworkRadar
        self.radar_card = Card("Radar da rede")
        self.radar = NetworkRadar()
        self.radar_card.lay.addWidget(self.radar, 1)
        self.radar.set_running(True)
        row.add(self.srv)
        row.add(self.radar_card)
        row.add(self.top)
        self.body.addWidget(row)

        from app.ui.fx import Tilt3D
        self._tilts = [Tilt3D(c) for c in (self.c_run, self.c_stop, self.c_on, self.c_off, self.srv, self.top)]

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.auto.toggled.connect(self._retime)
        self.secs.valueChanged.connect(self._retime)
        self._retime()
        if ctx.alert_service:
            ctx.alert_service.cycle_done.connect(lambda *_: self._load_inc())
        self._load_inc()

    def on_theme(self):
        for c in (self.c_run, self.c_stop, self.c_on, self.c_off):
            if hasattr(c, '_last'):
                c.set(*c._last)
        self._draw_inc()
        for ch in (self.ch_cpu, self.ch_mem, self.ch_dsk):
            ch.update()

    def _retime(self, *_):
        if self.auto.isChecked():
            self.timer.start(self.secs.value() * 1000)
        else:
            self.timer.stop()

    def _tick(self):
        if self.isVisible() and not self.is_busy:
            self._do(interactive=False)

    def refresh(self):
        self._do(interactive=True)

    def _do(self, interactive: bool):
        self._load_inc()
        self.run(self.ctx.api.services_status, on_ok=self._svc, interactive=interactive)
        self.run(self.ctx.api.server_health, on_ok=self._health, interactive=interactive)
        boot_hosts, self.ctx.boot_hosts = getattr(self.ctx, "boot_hosts", None), None
        if boot_hosts is not None:  # a abertura já testou os hosts: não repete a consulta
            self._hosts(boot_hosts)
        else:
            self.run(self.ctx.api.test_hosts, on_ok=self._hosts, interactive=interactive)

    def _svc(self, rows):
        mon = [r for r in rows if r.get("monitor", True)]
        running = sum(1 for r in rows if r["status"] == "Running")
        stopped = [r for r in mon if r["status"] != "Running"]
        self.c_run.set(running, f"de {len(rows)} serviços configurados", "ok")
        names = ", ".join(r["name"] for r in stopped[:2]) + ("..." if len(stopped) > 2 else "")
        self.c_stop.set(len(stopped), names or "Todos os monitorados estão ativos", "bad" if stopped else "ok")
        self.last.setText("Última atualização: " + datetime.now().strftime("%H:%M:%S"))

    def _health(self, d):
        self.cpu.set(d["cpu_pct"], f"{d['cpu_pct']:.0f}%")
        used = d["mem_total_gb"] - d["mem_free_gb"]
        pct = used / d["mem_total_gb"] * 100
        self.mem.set(pct, f"{used:.1f} de {d['mem_total_gb']:.0f} GB ({pct:.0f}%)")
        for dk in d.get("disks", []):
            u = dk["unit"]
            if u not in self.disk_rows:
                r = BarRow(f"Disco {u}")
                self.disk_rows[u] = r
                self.disk_box.insertWidget(self.disk_box.count() - 2, r)
            used = dk["total_gb"] - dk["free_gb"]
            p = used / dk["total_gb"] * 100
            self.disk_rows[u].set(p, f"{dk['free_gb']:.0f} GB livres de {dk['total_gb']:.0f} GB ({p:.0f}% usado)")
        self.up.setText("Tempo ligado: " + fmt_uptime(d["uptime_s"]))
        self.top_lbl.setText("\n".join(f"{t['name']}   {t['mem_mb'] / 1024:.1f} GB" for t in d.get("top", [])) or "--")

    def _hosts(self, rows):
        on = [r for r in rows if r["ping"] and r["winrm"]]
        off = [r for r in rows if not (r["ping"] and r["winrm"])]
        self.c_on.set(len(on), f"de {len(rows)} máquinas", "ok")
        self.radar.set_hosts(rows, str(self.ctx.config.get("Servidor", {}).get("Nome", "SERVER")))
        self.c_off.set(len(off), ", ".join(r["name"] for r in off[:3]) + ("..." if len(off) > 3 else "") or "Nenhuma",
                       "warn" if off else "ok")

    # ---- incidentes e tendências (armazenados localmente) ----
    def _load_inc(self):
        def work():
            st = self.ctx.store_db
            return st.incidents(None, 100), st.metrics(24)
        self.run(work, on_ok=self._inc_ok, interactive=False)

    def _inc_ok(self, res):
        inc, met = res
        self._inc = [i for i in inc if i["state"] in ("open", "ack")]
        self._draw_inc()

        def pts(key):
            out = []
            for m in met:
                d, v = parse_dt(m.get("ts")), m.get(key)
                if d and v is not None:
                    out.append((d, float(v)))
            return out
        self.ch_cpu.set_points(pts("cpu_pct"))
        self.ch_mem.set_points(pts("mem_pct"))
        self.ch_dsk.set_points(pts("disk_max_pct"))

    def _draw_inc(self):
        crit = [i for i in self._inc if i["severity"] == "crit"]
        warn = [i for i in self._inc if i["severity"] != "crit"]
        if not self._inc:
            self.strip_lbl.setText(f"<span style='color:{theme.c('ok')}'>■</span>  Nenhum incidente aberto.")
            self._strip_state("")
            return
        top = sorted(self._inc, key=lambda i: (i["severity"] != "crit", i["ts"]))[:3]
        txt = "  |  ".join(i["title"] for i in top) + ("  ..." if len(self._inc) > 3 else "")
        self.strip_lbl.setText(f"<span style='color:{theme.c('bad')}'><b>■ {len(crit)} crítico(s)</b></span>  "
                               f"<span style='color:{theme.c('warn')}'><b>■ {len(warn)} aviso(s)</b></span>  —  {txt}")
        self._strip_state(sev_state("crit" if crit else "warn"))

    def _strip_state(self, state: str):
        self.strip.setProperty("state", state)
        self.strip.style().unpolish(self.strip)
        self.strip.style().polish(self.strip)
