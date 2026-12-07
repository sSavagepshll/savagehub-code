"""Banco local SQLite (incidentes, métricas, inventário). Nunca grava senhas."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Iterator

from .config import hub_root

_SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory (
    name TEXT PRIMARY KEY, status TEXT NOT NULL, collected_at TEXT,
    last_seen TEXT, detail TEXT NOT NULL DEFAULT '', data TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS metrics (
    ts TEXT NOT NULL, cpu_pct REAL, mem_pct REAL, disk_max_pct REAL,
    services_running INTEGER, services_total INTEGER,
    hosts_online INTEGER, hosts_total INTEGER);
CREATE INDEX IF NOT EXISTS idx_metrics_ts ON metrics(ts);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, key TEXT NOT NULL,
    severity TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'open', ack_by TEXT, ack_ts TEXT, resolved_ts TEXT);
CREATE INDEX IF NOT EXISTS idx_inc_key_state ON incidents(key, state);
CREATE INDEX IF NOT EXISTS idx_inc_state_ts ON incidents(state, ts);
CREATE TABLE IF NOT EXISTS security_baselines (
    kind TEXT PRIMARY KEY, updated_at TEXT NOT NULL, data TEXT NOT NULL DEFAULT '{}');
"""
_METRIC_FIELDS = ("cpu_pct", "mem_pct", "disk_max_pct", "services_running",
                  "services_total", "hosts_online", "hosts_total")


def now_iso() -> str:
    """Hora local atual em ISO (segundos)."""
    return datetime.now().isoformat(timespec="seconds")


class Store:
    """Persistência local. Conexão por chamada (thread-safe); ':memory:' usa conexão única com lock."""

    def __init__(self, path: str | pathlib.Path | None = None) -> None:
        if path is None:
            path = hub_root() / "data" / "central.db"
        self._memory = str(path) == ":memory:"
        self._lock = threading.RLock()
        self._shared: sqlite3.Connection | None = None
        if self._memory:
            self._path = ":memory:"
            self._shared = sqlite3.connect(":memory:", check_same_thread=False)
            self._shared.row_factory = sqlite3.Row
        else:
            p = pathlib.Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            self._path = str(p)
        with self._conn() as c:
            if not self._memory:
                c.execute("PRAGMA journal_mode=WAL")
            c.executescript(_SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        if self._shared is not None:
            with self._lock:
                with self._shared:
                    yield self._shared
            return
        c = sqlite3.connect(self._path, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    # ---- inventário ----
    def upsert_inventory(self, items: list[dict]) -> None:
        """Grava por name; OFFLINE/ERRO mantém o último data OK e last_seen."""
        with self._conn() as c:
            for it in items:
                name = str(it.get("name", "")).strip()
                if not name:
                    continue
                status = str(it.get("status", "ERRO"))
                at = it.get("collected_at") or now_iso()
                detail = str(it.get("detail") or "")
                row = c.execute("SELECT 1 FROM inventory WHERE name=?", (name,)).fetchone()
                if status == "OK":
                    data = json.dumps(it.get("data") or {}, ensure_ascii=False)
                    if row:
                        c.execute("UPDATE inventory SET status=?, collected_at=?, last_seen=?, "
                                  "detail=?, data=? WHERE name=?", (status, at, at, detail, data, name))
                    else:
                        c.execute("INSERT INTO inventory VALUES (?,?,?,?,?,?)",
                                  (name, status, at, at, detail, data))
                elif row:
                    c.execute("UPDATE inventory SET status=?, collected_at=?, detail=? WHERE name=?",
                              (status, at, detail, name))
                else:
                    c.execute("INSERT INTO inventory VALUES (?,?,?,?,?,?)",
                              (name, status, at, None, detail, "{}"))

    def list_inventory(self) -> list[dict]:
        """[{name,status,collected_at,last_seen,detail,data}] ordenado por nome."""
        with self._conn() as c:
            rows = c.execute("SELECT * FROM inventory ORDER BY name").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["data"] = json.loads(d["data"] or "{}")
            out.append(d)
        return out

    # ---- métricas ----
    def add_metric(self, sample: dict) -> None:
        """Grava uma amostra de métricas (ts opcional)."""
        vals = [sample.get(k) for k in _METRIC_FIELDS]
        with self._conn() as c:
            c.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?)",
                      (sample.get("ts") or now_iso(), *vals))

    def metrics(self, hours: int = 24) -> list[dict]:
        """Amostras das últimas `hours` horas, ts crescente."""
        cutoff = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        with self._conn() as c:
            rows = c.execute("SELECT * FROM metrics WHERE ts >= ? ORDER BY ts", (cutoff,)).fetchall()
        return [dict(r) for r in rows]

    # ---- incidentes ----
    def open_incident(self, key: str, severity: str, title: str, detail: str = "") -> tuple[int, bool]:
        """(id, is_new). Key já open/ack: atualiza severidade/detalhe e is_new=False."""
        if severity not in ("warn", "crit"):
            raise ValueError("Severidade inválida: use 'warn' ou 'crit'.")
        with self._conn() as c:
            row = c.execute("SELECT id FROM incidents WHERE key=? AND state IN ('open','ack') "
                            "ORDER BY id DESC LIMIT 1", (key,)).fetchone()
            if row:
                c.execute("UPDATE incidents SET severity=?, detail=?, title=? WHERE id=?",
                          (severity, detail, title, row["id"]))
                return int(row["id"]), False
            cur = c.execute("INSERT INTO incidents (ts,key,severity,title,detail) VALUES (?,?,?,?,?)",
                            (now_iso(), key, severity, title, detail))
            return int(cur.lastrowid), True

    def resolve_incident(self, key: str) -> bool:
        """Fecha incidentes open/ack da key. True se havia algum."""
        with self._conn() as c:
            cur = c.execute("UPDATE incidents SET state='resolved', resolved_ts=? "
                            "WHERE key=? AND state IN ('open','ack')", (now_iso(), key))
            return cur.rowcount > 0

    def ack_incident(self, incident_id: int, by: str) -> None:
        """Reconhece um incidente aberto."""
        with self._conn() as c:
            c.execute("UPDATE incidents SET state='ack', ack_by=?, ack_ts=? WHERE id=? AND state='open'",
                      (by, now_iso(), incident_id))

    def get_incident(self, incident_id: int) -> dict | None:
        """Um incidente por id (extra, usado pelo AlertEngine)."""
        with self._conn() as c:
            r = c.execute("SELECT * FROM incidents WHERE id=?", (incident_id,)).fetchone()
        return dict(r) if r else None

    def incidents(self, state: str | None = None, limit: int = 200) -> list[dict]:
        """Incidentes mais recentes primeiro, filtrando por estado opcionalmente."""
        sql = "SELECT * FROM incidents"
        args: list[Any] = []
        if state:
            sql += " WHERE state=?"
            args.append(state)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(int(limit))
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def count_open(self) -> dict:
        """{"crit": n, "warn": n} de incidentes open + ack."""
        out = {"crit": 0, "warn": 0}
        with self._conn() as c:
            for r in c.execute("SELECT severity, COUNT(*) n FROM incidents "
                               "WHERE state IN ('open','ack') GROUP BY severity"):
                out[r["severity"]] = int(r["n"])
        return out

    def purge(self, days: int = 90) -> None:
        """Remove métricas e incidentes resolvidos mais antigos que `days`."""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
        with self._conn() as c:
            c.execute("DELETE FROM metrics WHERE ts < ?", (cutoff,))
            c.execute("DELETE FROM incidents WHERE state='resolved' AND resolved_ts < ?", (cutoff,))

    # ---- baselines de segurança ----
    def get_baseline(self, kind: str) -> dict | None:
        """Retorna {kind, updated_at, data} ou None se ainda não houver baseline."""
        with self._conn() as c:
            r = c.execute("SELECT kind, updated_at, data FROM security_baselines WHERE kind=?", (kind,)).fetchone()
        if not r:
            return None
        return {"kind": r["kind"], "updated_at": r["updated_at"], "data": json.loads(r["data"] or "{}")}

    def set_baseline(self, kind: str, data: dict) -> None:
        """Grava/atualiza um baseline de segurança (contas, shadow copies, snapshot de arquivos)."""
        ts = now_iso()
        raw = json.dumps(data or {}, ensure_ascii=False)
        with self._conn() as c:
            c.execute(
                "INSERT INTO security_baselines (kind, updated_at, data) VALUES (?,?,?) "
                "ON CONFLICT(kind) DO UPDATE SET updated_at=excluded.updated_at, data=excluded.data",
                (kind, ts, raw),
            )
