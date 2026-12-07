"""Testes da Fase 2: store, AlertEngine, novos métodos de HubApi, save_config_sections."""
import json
import threading
from datetime import datetime, timedelta

import pytest

from app.core.alerts import AlertEngine
from app.core.api import HubApi
from app.core.backend import Backend
from app.core.config import save_config_sections
from app.core.credentials import CredentialStore
from app.core.errors import BadParams, HubError, NeedCredentials
from app.core.store import Store
from tests.test_core import Recorder, stub_cmd


# ---------------- Store ----------------
@pytest.fixture
def st():
    return Store(":memory:")


def test_incident_open_dedupe(st):
    i1, new1 = st.open_incident("service:X", "crit", "t", "d1")
    i2, new2 = st.open_incident("service:X", "warn", "t", "d2")
    assert new1 and not new2 and i1 == i2
    inc = st.incidents()[0]
    assert inc["detail"] == "d2" and inc["severity"] == "warn" and len(st.incidents()) == 1
    with pytest.raises(ValueError):
        st.open_incident("k", "info", "t")


def test_incident_ack_resolve_count_reopen(st):
    a, _ = st.open_incident("a", "crit", "A")
    st.open_incident("b", "warn", "B")
    assert st.count_open() == {"crit": 1, "warn": 1}
    st.ack_incident(a, "dom\\op")
    ia = [i for i in st.incidents() if i["id"] == a][0]
    assert ia["state"] == "ack" and ia["ack_by"] == "dom\\op" and ia["ack_ts"]
    assert st.count_open() == {"crit": 1, "warn": 1}  # ack ainda conta
    _, new = st.open_incident("a", "crit", "A")  # ack => não duplica
    assert not new
    assert st.resolve_incident("a") is True and st.resolve_incident("a") is False
    assert st.count_open() == {"crit": 0, "warn": 1}
    assert [i["key"] for i in st.incidents("resolved")] == ["a"]
    assert st.incidents("resolved")[0]["resolved_ts"]
    _, new = st.open_incident("a", "crit", "A")  # resolvido => novo incidente
    assert new and len(st.incidents()) == 3
    assert st.incidents()[0]["id"] > st.incidents()[-1]["id"]
    assert len(st.incidents(limit=1)) == 1


def test_metrics_order_and_window(st):
    now = datetime.now()
    for h in (1, 30, 5):
        st.add_metric({"ts": (now - timedelta(hours=h)).isoformat(timespec="seconds"),
                       "cpu_pct": h, "mem_pct": 50, "disk_max_pct": 60, "services_running": 3,
                       "services_total": 4, "hosts_online": 2, "hosts_total": 2})
    st.add_metric({"cpu_pct": 1})
    ms = st.metrics(24)
    assert [m["cpu_pct"] for m in ms] == [5, 1, 1]  # 30h fora; ordem crescente por ts
    assert ms[0]["ts"] < ms[1]["ts"] <= ms[2]["ts"]
    assert len(st.metrics(48)) == 4


def test_purge(st):
    old = (datetime.now() - timedelta(days=100)).isoformat(timespec="seconds")
    st.add_metric({"ts": old, "cpu_pct": 1})
    st.add_metric({"cpu_pct": 2})
    i, _ = st.open_incident("k", "warn", "t")
    st.resolve_incident("k")
    with st._conn() as c:
        c.execute("UPDATE incidents SET resolved_ts=? WHERE id=?", (old, i))
    st.open_incident("aberto", "crit", "t")
    st.purge(90)
    assert len(st.metrics(24 * 365)) == 1
    assert [x["key"] for x in st.incidents()] == ["aberto"]


def test_inventory_keeps_last_ok(st):
    ok = {"name": "M1", "status": "OK", "collected_at": "2026-01-01T10:00:00", "detail": "",
          "data": {"model": "X", "disks": [{"unit": "C:", "total_gb": 100, "free_gb": 50}]}}
    st.upsert_inventory([ok, {"name": "M2", "status": "OFFLINE", "collected_at": "2026-01-01T10:00:00",
                              "detail": "sem ping", "data": {}}])
    st.upsert_inventory([{"name": "M1", "status": "OFFLINE", "collected_at": "2026-01-02T10:00:00",
                          "detail": "off", "data": {}}])
    inv = {i["name"]: i for i in st.list_inventory()}
    assert inv["M1"]["status"] == "OFFLINE" and inv["M1"]["data"]["model"] == "X"
    assert inv["M1"]["last_seen"] == "2026-01-01T10:00:00"
    assert inv["M1"]["collected_at"] == "2026-01-02T10:00:00" and inv["M1"]["detail"] == "off"
    assert inv["M2"]["last_seen"] is None and inv["M2"]["data"] == {}
    st.upsert_inventory([{**ok, "collected_at": "2026-01-03T10:00:00"}])
    m1 = [i for i in st.list_inventory() if i["name"] == "M1"][0]
    assert m1["status"] == "OK" and m1["last_seen"] == "2026-01-03T10:00:00"
    assert m1["data"]["disks"][0]["unit"] == "C:"


def test_store_file_wal_and_threads(tmp_path):
    s = Store(tmp_path / "sub" / "c.db")
    errs = []

    def work(n):
        try:
            for i in range(20):
                s.open_incident(f"k{n}-{i}", "warn", "t")
                s.add_metric({"cpu_pct": i})
        except Exception as e:  # pragma: no cover
            errs.append(e)

    ts = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and s.count_open()["warn"] == 80 and len(s.metrics()) == 80
    assert Store(tmp_path / "sub" / "c.db").count_open()["warn"] == 80  # persiste


# ---------------- AlertEngine ----------------
class FakeApi:
    """HubApi falso: cada atributo é dado ou exceção."""

    def __init__(self):
        self.store = CredentialStore()
        self.hosts = [{"name": "Server", "ping": True, "winrm": True},
                      {"name": "M1", "ping": True, "winrm": True}]
        self.services = [{"name": "S1", "status": "Running", "monitor": True},
                         {"name": "S2", "status": "Running", "monitor": True},
                         {"name": "S3", "status": "Stopped", "monitor": False}]
        self.health = {"cpu_pct": 10, "mem_total_gb": 16, "mem_free_gb": 8,
                       "disks": [{"unit": "C:", "total_gb": 100, "free_gb": 50}]}
        self.errors = {}

    def _r(self, k, v):
        if k in self.errors:
            raise self.errors[k]
        return v

    def test_hosts(self, names=None):
        return self._r("hosts", self.hosts)

    def services_status(self):
        return self._r("services", self.services)

    def server_health(self):
        return self._r("health", self.health)


CFG = {"Servidor": {"Nome": "Server"},
       "Alertas": {"DiscoPctAviso": 80, "DiscoPctCritico": 90, "CpuPct": 90, "MemPct": 92,
                   "CiclosParaAlertarCpuMem": 2, "AlertarEstacoesOffline": False}}


@pytest.fixture
def eng():
    api, store = FakeApi(), Store(":memory:")
    return api, store, AlertEngine(api, store, CFG)


def test_cycle_healthy(eng):
    api, store, e = eng
    r = e.run_cycle()
    assert r["checked"] == ["hosts.test", "services.status", "server.health"]
    assert r["new"] == r["resolved"] == r["errors"] == r["skipped"] == []
    m = store.metrics()[0]
    assert m["services_running"] == 2 and m["services_total"] == 2  # S3 não monitorado
    assert m["hosts_online"] == 2 and m["disk_max_pct"] == 50 and m["mem_pct"] == 50


def test_service_down_dedupe_resolve(eng):
    api, store, e = eng
    api.services[1]["status"] = "Stopped"
    r1 = e.run_cycle()
    assert [i["key"] for i in r1["new"]] == ["service:S2"] and r1["new"][0]["severity"] == "crit"
    r2 = e.run_cycle()
    assert r2["new"] == [] and len(store.incidents()) == 1
    api.services[1]["status"] = "Running"
    r3 = e.run_cycle()
    assert r3["resolved"] == ["service:S2"] and store.count_open() == {"crit": 0, "warn": 0}
    api.services[1]["status"] = "NotFound"
    assert len(e.run_cycle()["new"]) == 1  # reabre como novo


def test_disk_warn_crit_normalize(eng):
    api, store, e = eng
    api.health["disks"][0]["free_gb"] = 15  # 85%
    r = e.run_cycle()
    assert r["new"][0]["key"] == "disk:C:" and r["new"][0]["severity"] == "warn"
    api.health["disks"][0]["free_gb"] = 5  # 95% -> escala para crit sem duplicar
    r = e.run_cycle()
    assert r["new"] == [] and store.incidents()[0]["severity"] == "crit"
    api.health["disks"][0]["free_gb"] = 60
    assert e.run_cycle()["resolved"] == ["disk:C:"]


def test_cpu_needs_consecutive_cycles(eng):
    api, store, e = eng
    api.health["cpu_pct"] = 95
    assert e.run_cycle()["new"] == []
    api.health["cpu_pct"] = 10  # quebra a sequência
    e.run_cycle()
    api.health["cpu_pct"] = 95
    assert e.run_cycle()["new"] == []
    r = e.run_cycle()
    assert [i["key"] for i in r["new"]] == ["cpu"] and r["new"][0]["severity"] == "warn"
    api.health["cpu_pct"] = 5
    assert e.run_cycle()["resolved"] == ["cpu"]


def test_mem_alert(eng):
    api, store, e = eng
    api.health["mem_free_gb"] = 1
    e.run_cycle()
    assert [i["key"] for i in e.run_cycle()["new"]] == ["mem"]


def test_hosts_server_and_stations(eng):
    api, store, e = eng
    api.hosts[0]["ping"] = False
    api.hosts[1]["ping"] = False
    r = e.run_cycle()
    assert [i["key"] for i in r["new"]] == ["host:Server"]  # estação ignorada por config
    e.config = {**CFG, "Alertas": {**CFG["Alertas"], "AlertarEstacoesOffline": True}}
    r = e.run_cycle()
    assert [(i["key"], i["severity"]) for i in r["new"]] == [("host:M1", "warn")]
    api.hosts[0]["ping"] = api.hosts[1]["ping"] = True
    assert sorted(e.run_cycle()["resolved"]) == ["host:M1", "host:Server"]


def test_skipped_without_credential_keeps_incidents(eng):
    api, store, e = eng
    api.services[0]["status"] = "Stopped"
    e.run_cycle()
    for k in ("services", "health"):
        api.errors[k] = NeedCredentials("servidor")
    r = e.run_cycle()
    assert r["checked"] == ["hosts.test"]
    assert [s["check"] for s in r["skipped"]] == ["services.status", "server.health"]
    assert "servidor" in r["skipped"][0]["reason"]
    assert r["resolved"] == [] and store.count_open()["crit"] == 1  # nada resolvido às cegas
    assert len(store.metrics()) == 1  # sem novo ciclo de métricas (só o primeiro)


def test_error_isolated(eng):
    api, store, e = eng
    api.errors["hosts"] = HubError("boom", "REMOTE")
    api.errors["health"] = RuntimeError("inesperado")
    api.services[0]["status"] = "Stopped"
    r = e.run_cycle()
    assert len(r["errors"]) == 2 and "boom" in r["errors"][0] and "inesperado" in r["errors"][1]
    assert r["checked"] == ["services.status"]
    assert [i["key"] for i in r["new"]] == ["service:S1"]


def test_purge_called_daily(eng, monkeypatch):
    api, store, e = eng
    calls = []
    monkeypatch.setattr(store, "purge", lambda *a, **k: calls.append(1))
    e.run_cycle()
    e.run_cycle()
    assert len(calls) == 1
    e._last_purge -= timedelta(days=2)
    e.run_cycle()
    assert len(calls) == 2


# ---------------- HubApi novos métodos ----------------
def make_api(**kw):
    store, rec = CredentialStore(), Recorder(kw.get("result", []))
    store.set("servidor", "adm", "pw")
    store.set("estacoes", "ti", "pw2")
    return HubApi(store, rec), rec


def test_api_new_methods_scopes_and_payloads():
    api, rec = make_api()
    api.sessions_list()
    api.sessions_logoff([2, 3, 2])
    api.sessions_message([2], "Aviso", "Salve")
    api.inventory_collect()
    api.inventory_collect(["M1"])
    api.stations_action(["M1", "M2"], "restart", "texto", 60)
    cmds = [(c[0], list(c[2])) for c in rec.calls]
    assert cmds == [("sessions.list", ["servidor"]), ("sessions.logoff", ["servidor"]),
                    ("sessions.message", ["servidor"]), ("inventory.collect", ["estacoes"]), ("inventory.collect", ["estacoes"]),
                    ("stations.action", ["estacoes"])]
    assert rec.calls[1][1] == {"session_ids": [2, 3]}
    assert rec.calls[2][1] == {"session_ids": [2], "title": "Aviso", "text": "Salve"}
    assert rec.calls[3][1] == {} and rec.calls[4][1] == {"names": ["M1"]}
    assert rec.calls[5][1] == {"names": ["M1", "M2"], "action": "restart", "text": "texto", "delay_s": 60}


def test_api_new_methods_need_credentials():
    rec = Recorder([])
    api = HubApi(CredentialStore(), rec)
    cases = [(api.sessions_list, "servidor"), (lambda: api.sessions_logoff([1]), "servidor"),
             (lambda: api.sessions_message([1], "t", "x"), "servidor"),
             (api.inventory_collect, "estacoes"),
             (lambda: api.stations_action(["M1"], "gpupdate"), "estacoes")]
    for fn, scope in cases:
        with pytest.raises(NeedCredentials) as ei:
            fn()
        assert ei.value.scope == scope
    assert rec.calls == []


@pytest.mark.parametrize("fn", [
    lambda a: a.sessions_logoff([]), lambda a: a.sessions_logoff([0]),
    lambda a: a.sessions_logoff([-1]), lambda a: a.sessions_logoff(["1"]),
    lambda a: a.sessions_logoff([True]), lambda a: a.sessions_logoff(list(range(1, 300))),
    lambda a: a.sessions_message([1], "t", "  "), lambda a: a.sessions_message([], "t", "x"),
    lambda a: a.sessions_message([1], "t", "x" * 501), lambda a: a.sessions_message([1], "t" * 61, "x"),
    lambda a: a.inventory_collect([""]),
    lambda a: a.stations_action([], "restart"), lambda a: a.stations_action(["M1"], "format"),
    lambda a: a.stations_action(["M1"], "message", ""), lambda a: a.stations_action(["M1"], "restart", "", -1),
    lambda a: a.stations_action(["M1"], "restart", "", 3601), lambda a: a.stations_action(["M1"], "restart", "", "5"),
    lambda a: a.stations_action(["M1"], "shutdown", "x" * 501), lambda a: a.stations_action([5], "gpupdate"),
])
def test_api_validation_blocks_backend(fn):
    api, rec = make_api()
    with pytest.raises(BadParams) as ei:
        fn(api)
    assert ei.value.code == "BAD_PARAMS" and ei.value.message
    assert rec.calls == []


def test_api_validation_boundaries():
    api, rec = make_api()
    api.stations_action(["M1"], "restart", "", 0)
    api.stations_action(["M1"], "shutdown", "", 3600)
    for a in ("restart", "shutdown", "message", "gpupdate", "spooler_restart"):
        api.stations_action([" M1 "], a, "oi")
    assert rec.calls[-1][1]["names"] == ["M1"]
    assert len(rec.calls) == 7


def test_api_new_methods_end_to_end_stub():
    store = CredentialStore()
    store.set("servidor", "adm", "pw")
    api = HubApi(store, Backend(timeout=20, command=stub_cmd))
    assert api.sessions_list()[0]["user"] == "ana"
    assert api.sessions_logoff([4])["cmd"] == "sessions.logoff"


# ---------------- save_config_sections ----------------
@pytest.fixture
def cfgfile(tmp_path):
    p = tmp_path / "hub.json"
    p.write_text(json.dumps({"Versao": "x", "Empresa": "Plásticos",
                             "Alertas": {"IntervaloMinutos": 5, "DiscoPctAviso": 80, "DiscoPctCritico": 90,
                                         "Notificar": True}, "Backups": []}, ensure_ascii=False),
                 encoding="utf-8-sig")
    return p


def test_save_merges_and_makes_bak(cfgfile):
    original = cfgfile.read_bytes()
    save_config_sections({"Alertas": {"CpuPct": 75, "Notificar": False}}, cfgfile)
    raw = cfgfile.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf") and "Plásticos".encode() in raw
    d = json.loads(raw)
    assert d["Alertas"] == {"IntervaloMinutos": 5, "DiscoPctAviso": 80, "DiscoPctCritico": 90,
                            "Notificar": False, "CpuPct": 75}
    assert d["Backups"] == [] and d["Versao"] == "x"
    assert (cfgfile.parent / "hub.json.bak").read_bytes() == original


@pytest.mark.parametrize("patch", [
    {}, {"Servidor": {}}, {"Alertas": []}, {"Alertas": {"Foo": 1}},
    {"Alertas": {"CpuPct": 0}}, {"Alertas": {"CpuPct": 101}}, {"Alertas": {"CpuPct": "90"}},
    {"Alertas": {"CpuPct": True}}, {"Alertas": {"IntervaloMinutos": 1.5}},
    {"Alertas": {"IntervaloMinutos": 0}}, {"Alertas": {"Notificar": "sim"}},
    {"Alertas": {"DiscoPctAviso": 95}},  # >= crítico (90)
    {"Backups": []},
])
def test_save_invalid_leaves_file_untouched(cfgfile, patch):
    before = cfgfile.read_bytes()
    with pytest.raises(ValueError) as ei:
        save_config_sections(patch, cfgfile)
    assert str(ei.value)
    assert cfgfile.read_bytes() == before
    assert not (cfgfile.parent / "hub.json.bak").exists()
