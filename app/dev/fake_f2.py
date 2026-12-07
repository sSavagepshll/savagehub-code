"""Extensão da HubApi simulada para a fase 2 (sessões, inventário, ações) e dados de demonstração."""
from __future__ import annotations

import random
from datetime import datetime, timedelta

_MODELS = [("Dell", "OptiPlex 3080", "Intel Core i5-10500", 8), ("Dell", "OptiPlex 5090", "Intel Core i5-11500", 16),
           ("HP", "ProDesk 400 G6", "Intel Core i3-9100", 8), ("Lenovo", "ThinkCentre M720", "Intel Core i5-8400", 8),
           ("Dell", "Vostro 3470", "Intel Core i3-8100", 4), ("HP", "EliteDesk 800 G5", "Intel Core i7-9700", 16)]
_USERS = ["usuario%02d" % i for i in range(1, 13)]


class Fase2Mixin:
    def _init_f2(self):
        r = random.Random(5)
        now = datetime.now()
        self._sess = []
        for i, u in enumerate(_USERS[:9]):
            st = r.choice(["Active", "Active", "Active", "Disconnected", "Disconnected", "Idle"])
            self._sess.append({"id": 2 + i * 3, "user": u, "state": st, "session_name": "rdp-tcp#%d" % i if st == "Active" else "",
                               "idle_min": 0 if st == "Active" else r.randint(12, 540),
                               "logon_time": (now - timedelta(hours=r.randint(1, 30), minutes=r.randint(0, 59))).isoformat(timespec="seconds")})
        self._inv_seed = {}

    # ---- sessões ----
    def sessions_list(self):
        self._delay("servidor")
        with self._lock:
            return [dict(s) for s in self._sess]

    def sessions_logoff(self, session_ids):
        self._delay("servidor", flaky=False)
        res = []
        for sid in session_ids:
            with self._lock:
                s = next((x for x in self._sess if x["id"] == sid), None)
                if s is None:
                    r = {"id": sid, "ok": False, "error": "Sessão não encontrada."}
                else:
                    self._sess.remove(s)
                    r = {"id": sid, "ok": True, "error": None}
            self._log("sessions.logoff", str(sid), "OK" if r["ok"] else "ERRO", r["error"] or "")
            res.append(r)
        return res

    def sessions_message(self, session_ids, title, text):
        self._delay("servidor", flaky=False)
        res = [{"id": s, "ok": True, "error": None} for s in session_ids]
        self._log("sessions.message", ",".join(map(str, session_ids)), "OK", title)
        return res

    # ---- inventário ----
    def _inv_one(self, n):
        r = random.Random(sum(map(ord, n)))
        man, model, cpu, ram = r.choice(_MODELS)
        total = r.choice([237, 465, 238])
        now = datetime.now()
        return {"manufacturer": man, "model": model, "serial": "%s%07d" % (r.choice(["7XK", "5CG", "J3P"]), r.randint(0, 9999999)),
                "cpu": cpu, "ram_gb": ram, "os": "Microsoft Windows 10 Pro" if r.random() < .7 else "Microsoft Windows 11 Pro",
                "os_build": r.choice(["19045.4651", "22631.3880", "19045.3930"]),
                "last_boot": (now - timedelta(days=r.randint(0, 20), hours=r.randint(0, 20))).isoformat(timespec="seconds"),
                "uptime_s": r.randint(3600, 20 * 86400), "ip": "10.10.0.%d" % (int(n[-3:]) + 20 if n[-3:].isdigit() else 99),
                "mac": ":".join("%02X" % r.randint(0, 255) for _ in range(6)), "logged_user": r.choice(_USERS + [None]),
                "disks": [{"unit": "C:", "total_gb": float(total), "free_gb": round(total * r.uniform(.08, .6), 1)}],
                "defender": {"enabled": r.random() > .08, "signature_age_days": r.choice([0, 0, 1, 1, 2, 9, 21])},
                "last_hotfix": {"id": "KB50%05d" % r.randint(10000, 99999),
                                "installed_on": (now - timedelta(days=r.randint(3, 120))).isoformat(timespec="seconds")}}

    def inventory_collect(self, names=None):
        self._delay("estacoes", flaky=False)
        if names is None:
            names = [e["Nome"] for e in self.cfg["Estacoes"]]
        out = []
        for n in names:
            if n in self._down:
                out.append({"name": n, "status": "OFFLINE", "collected_at": datetime.now().isoformat(timespec="seconds"),
                            "detail": "Estação não respondeu ao ping.", "data": {}})
            elif n == "PC-033":
                d = self._inv_one(n)
                d["defender"] = {"enabled": None, "signature_age_days": None}
                d["last_hotfix"] = None
                out.append({"name": n, "status": "ERRO", "collected_at": datetime.now().isoformat(timespec="seconds"),
                            "detail": "Acesso negado ao consultar Defender e hotfixes (coleta parcial).", "data": d})
            else:
                out.append({"name": n, "status": "OK", "collected_at": datetime.now().isoformat(timespec="seconds"),
                            "detail": "", "data": self._inv_one(n)})
        self._log("inventory.collect", f"{len(names)} estações", "OK")
        return out

    # ---- ações em estações ----
    def stations_action(self, names, action, text="", delay_s=30):
        self._delay("estacoes", flaky=False)
        res = []
        for n in names:
            if n in self._down:
                r = {"name": n, "status": "OFFLINE", "detail": "Estação não respondeu ao ping."}
            elif n in self._half and action in ("gpupdate", "spooler_restart", "message"):
                r = {"name": n, "status": "ERRO", "detail": "WinRM indisponível na estação."}
            else:
                d = {"restart": f"Reinício agendado em {delay_s} s.", "shutdown": f"Desligamento agendado em {delay_s} s.",
                     "message": "Mensagem enviada.", "gpupdate": "Política atualizada.", "spooler_restart": "Spooler reiniciado."}[action]
                r = {"name": n, "status": "OK", "detail": d}
            self._log(f"stations.{action}", n, r["status"], r["detail"])
            res.append(r)
        return res


def seed_demo_store(store, config):
    """Semeia incidentes, inventário e 24 h de métricas no Store do modo demo."""
    from app.dev.fake_api import FakeHubApi  # noqa (apenas para tipos)
    r = random.Random(3)
    now = datetime.now()
    for k in range(24 * 6, 0, -1):
        ts = (now - timedelta(minutes=k * 10)).isoformat(timespec="seconds")
        base = 35 + 25 * max(0, 1 - abs(((now - timedelta(minutes=k * 10)).hour) - 14) / 6)
        store.add_metric({"ts": ts, "cpu_pct": round(min(98, base + r.uniform(-8, 12)), 1), "mem_pct": round(62 + 8 * (k % 40) / 40 + r.uniform(-2, 2), 1),
                          "disk_max_pct": round(78 + (144 - k) * 0.012, 1), "services_running": 13, "services_total": 15,
                          "hosts_online": 24, "hosts_total": 28})
    store.open_incident("service:ERP_APPSERVER_debug", "crit", "Serviço ERP_APPSERVER_debug parado", "Status: Stopped")
    store.open_incident("disk:E:", "warn", "Disco E: com 96% de uso", "38 GB livres de 931 GB")
    iid, _ = store.open_incident("cpu", "warn", "CPU acima de 90% por 2 ciclos", "Média 93%")
    store.ack_incident(iid, "EMPRESA\\ti.operador")
    for key, sev, t in (("service:NfeService", "crit", "Serviço NfeService parado"), ("host:Server", "crit", "Servidor Server offline")):
        store.open_incident(key, sev, t)
        store.resolve_incident(key)
    api = _SeedApi(config)
    store.upsert_inventory(api.inventory_collect())
    # as offline ganham last_seen antigo simulado
    old = (now - timedelta(days=3)).isoformat(timespec="seconds")
    store.upsert_inventory([{"name": "PC-011", "status": "OK", "collected_at": old, "detail": "", "data": api._inv_one("PC-011")},
                            {"name": "PC-019", "status": "OK", "collected_at": old, "detail": "", "data": api._inv_one("PC-019")}])
    store.upsert_inventory([x for x in api.inventory_collect(["PC-011", "PC-019"])])


class _SeedApi(Fase2Mixin):
    def __init__(self, config):
        import threading
        self.cfg = config
        self._lock = threading.Lock()
        self._down = {"PC-011", "PC-019", "PC-026"}
        self._half = set()
        self._init_f2()

    def _delay(self, *a, **k):
        pass

    def _log(self, *a, **k):
        pass
