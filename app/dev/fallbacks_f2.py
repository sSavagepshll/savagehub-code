"""Fallbacks da fase 2: Store e AlertEngine mínimos, usados só se app.core.store/alerts não existirem."""
from __future__ import annotations

import threading
from datetime import datetime, timedelta

from app.dev.fallbacks import errors, load_config


def _now():
    return datetime.now().isoformat(timespec="seconds")


class Store:
    """Store em memória (mesmo contrato de app.core.store.Store)."""

    def __init__(self, path=None):
        self._lock = threading.Lock()
        self._inv: dict[str, dict] = {}
        self._metrics: list[dict] = []
        self._inc: list[dict] = []
        self._next = 1

    def upsert_inventory(self, items):
        with self._lock:
            for it in items:
                old = self._inv.get(it["name"])
                rec = {"name": it["name"], "status": it.get("status", "OK"), "collected_at": it.get("collected_at") or _now(),
                       "detail": it.get("detail", ""), "data": it.get("data") or {}, "last_seen": old.get("last_seen") if old else None}
                if rec["status"] == "OK":
                    rec["last_seen"] = rec["collected_at"]
                elif old and old.get("data"):
                    rec["data"] = old["data"]
                self._inv[it["name"]] = rec

    def list_inventory(self):
        with self._lock:
            return [dict(v) for v in sorted(self._inv.values(), key=lambda x: x["name"])]

    def add_metric(self, sample):
        s = dict(sample)
        s.setdefault("ts", _now())
        with self._lock:
            self._metrics.append(s)

    def metrics(self, hours=24):
        lim = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        with self._lock:
            return sorted((dict(m) for m in self._metrics if m["ts"] >= lim), key=lambda m: m["ts"])

    def open_incident(self, key, severity, title, detail=""):
        with self._lock:
            for i in self._inc:
                if i["key"] == key and i["state"] in ("open", "ack"):
                    i.update(severity=severity, detail=detail, title=title)
                    return i["id"], False
            i = {"id": self._next, "ts": _now(), "key": key, "severity": severity, "title": title, "detail": detail,
                 "state": "open", "ack_by": None, "ack_ts": None, "resolved_ts": None}
            self._next += 1
            self._inc.insert(0, i)
            return i["id"], True

    def resolve_incident(self, key):
        done = False
        with self._lock:
            for i in self._inc:
                if i["key"] == key and i["state"] in ("open", "ack"):
                    i["state"], i["resolved_ts"] = "resolved", _now()
                    done = True
        return done

    def ack_incident(self, incident_id, by):
        with self._lock:
            for i in self._inc:
                if i["id"] == incident_id and i["state"] == "open":
                    i.update(state="ack", ack_by=by, ack_ts=_now())

    def incidents(self, state=None, limit=200):
        with self._lock:
            return [dict(i) for i in self._inc if state is None or i["state"] == state][:limit]

    def count_open(self):
        with self._lock:
            act = [i for i in self._inc if i["state"] in ("open", "ack")]
        return {"crit": sum(1 for i in act if i["severity"] == "crit"), "warn": sum(1 for i in act if i["severity"] == "warn")}

    def purge(self, days=90):
        pass

    def get_baseline(self, kind):
        with self._lock:
            b = getattr(self, "_baselines", {}).get(kind)
            return dict(b) if b else None

    def set_baseline(self, kind, data):
        with self._lock:
            if not hasattr(self, "_baselines"):
                self._baselines = {}
            self._baselines[kind] = {"kind": kind, "updated_at": _now(), "data": dict(data or {})}


class AlertEngine:
    """Motor simplificado: hosts, serviços e saúde do servidor."""

    def __init__(self, api, store, config=None):
        self.api, self.store = api, store
        self.config = config or load_config()

    def run_cycle(self):
        cfg = self.config.get("Alertas", {})
        out = {"checked": [], "skipped": [], "new": [], "resolved": [], "errors": [], "ts": _now()}

        def opn(key, sev, title, detail=""):
            iid, new = self.store.open_incident(key, sev, title, detail)
            if new:
                out["new"].append({"id": iid, "key": key, "severity": sev, "title": title, "detail": detail})

        def res(key):
            if self.store.resolve_incident(key):
                out["resolved"].append(key)

        def skip(check, e):
            out["skipped"].append({"check": check, "reason": f"credencial do {e.scope} pendente"})
        sample = {}
        try:
            hosts = self.api.test_hosts()
            out["checked"].append("hosts")
            srv = self.config.get("Servidor", {}).get("Nome", "")
            on = 0
            for h in hosts:
                ok = h["ping"] and h["winrm"]
                on += ok
                key = "host:" + h["name"]
                if ok:
                    res(key)
                elif h["name"] == srv:
                    opn(key, "crit", f"Servidor {srv} offline")
                elif cfg.get("AlertarEstacoesOffline"):
                    opn(key, "warn", f"Estação {h['name']} offline")
            sample.update(hosts_online=on, hosts_total=len(hosts))
        except errors.NeedCredentials as e:
            skip("hosts", e)
        except Exception as e:
            out["errors"].append(f"hosts: {e}")
        try:
            svcs = self.api.services_status()
            out["checked"].append("services")
            for s in svcs:
                if s.get("monitor", True):
                    key = "service:" + s["name"]
                    if s["status"] in ("Stopped", "NotFound"):
                        opn(key, "crit", f"Serviço {s['name']} parado", s["status"])
                    else:
                        res(key)
            sample.update(services_running=sum(1 for s in svcs if s["status"] == "Running"), services_total=len(svcs))
        except errors.NeedCredentials as e:
            skip("services", e)
        except Exception as e:
            out["errors"].append(f"services: {e}")
        try:
            h = self.api.server_health()
            out["checked"].append("health")
            worst = 0
            for d in h.get("disks", []):
                p = (d["total_gb"] - d["free_gb"]) / d["total_gb"] * 100
                worst = max(worst, p)
                key = "disk:" + d["unit"]
                if p >= cfg.get("DiscoPctCritico", 90):
                    opn(key, "crit", f"Disco {d['unit']} com {p:.0f}% de uso")
                elif p >= cfg.get("DiscoPctAviso", 80):
                    opn(key, "warn", f"Disco {d['unit']} com {p:.0f}% de uso")
                else:
                    res(key)
            mem = (h["mem_total_gb"] - h["mem_free_gb"]) / h["mem_total_gb"] * 100
            sample.update(cpu_pct=h["cpu_pct"], mem_pct=round(mem, 1), disk_max_pct=round(worst, 1))
        except errors.NeedCredentials as e:
            skip("health", e)
        except Exception as e:
            out["errors"].append(f"health: {e}")
        if sample:
            self.store.add_metric(sample)
        return out
