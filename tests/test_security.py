"""Testes da camada de Segurança (Fase 3): baselines, diffs, HubApi, AlertEngine, config e modo demo."""
import json

import pytest

from app.core.alerts import AlertEngine
from app.core.api import HubApi
from app.core.config import load_config, save_config_sections
from app.core.credentials import CredentialStore
from app.core.errors import BadParams, NeedCredentials
from app.core.security import diff_accounts, diff_file_renames, diff_shadows
from app.core.store import Store
from app.dev.fake_api import FakeHubApi
from tests.test_core import Recorder


# ---------------- Store baselines ----------------
def test_store_baselines_memory_and_file(tmp_path):
    st = Store(":memory:")
    assert st.get_baseline("accounts") is None
    st.set_baseline("accounts", {"users": [{"name": "Administrator", "enabled": True}]})
    b = st.get_baseline("accounts")
    assert b["kind"] == "accounts" and b["updated_at"] and b["data"]["users"][0]["name"] == "Administrator"
    st.set_baseline("accounts", {"users": [{"name": "ti", "enabled": True}]})
    assert st.get_baseline("accounts")["data"]["users"][0]["name"] == "ti"

    p = tmp_path / "sec.db"
    Store(p).set_baseline("shadows", {"count": 5})
    assert Store(p).get_baseline("shadows")["data"]["count"] == 5


# ---------------- Pure diffs ----------------
def test_diff_accounts():
    base = {
        "users": [
            {"name": "Administrator", "enabled": True},
            {"name": "Guest", "enabled": False},
            {"name": "olduser", "enabled": True},
        ],
        "groups": [
            {"name": "Administrators", "members": ["SERVER\\Administrator", "EMPRESA\\ti"]},
        ],
    }
    assert diff_accounts(None, base)["has_baseline"] is False

    same = diff_accounts(base, base)
    assert same["has_baseline"] is True and same["has_changes"] is False

    cur = {
        "users": [
            {"name": "Administrator", "enabled": True},
            {"name": "Guest", "enabled": True},          # reativada!
            {"name": "backdoor$", "enabled": True},      # adicionada!
        ],
        "groups": [
            {"name": "Administrators", "members": ["SERVER\\Administrator", "SERVER\\backdoor$"]},
        ],
    }
    d = diff_accounts(base, cur)
    assert d["has_changes"] is True
    assert d["added_users"] == ["backdoor$"]
    assert d["removed_users"] == ["olduser"]
    assert d["enabled_users"] == ["Guest"]
    assert d["added_group_members"] == [{"group": "Administrators", "member": "SERVER\\backdoor$"}]
    assert d["removed_group_members"] == [{"group": "Administrators", "member": "EMPRESA\\ti"}]


def test_diff_shadows():
    cur_ok = {"count": 4, "vss_status": "Running", "tamper_processes": [], "tamper_events": []}
    d0 = diff_shadows(None, cur_ok)
    assert not d0["has_baseline"] and not d0["dropped"] and not d0["tamper_active"]

    d_drop = diff_shadows({"count": 4}, {**cur_ok, "count": 0, "tamper_processes": [{"pid": 99, "name": "vssadmin.exe"}]})
    assert d_drop["dropped"] and d_drop["dropped_to_zero"] and d_drop["delta"] == 4 and d_drop["tamper_active"]

    d_vss = diff_shadows({"count": 4}, {**cur_ok, "vss_status": "Disabled"})
    assert d_vss["vss_down"]


def test_diff_file_renames():
    base = {"file_snapshot": {f"D:\\Dados|doc{i}": ".docx" for i in range(25)}}
    cur = {
        "file_snapshot": {f"D:\\Dados|doc{i}": ".locked" for i in range(25)},
        "audit_rename_events": 3,
        "suspicious_extensions": [{"path": "D:\\Dados\\doc0.locked", "ext": ".locked"}],
        "ransom_notes": [{"path": "D:\\Dados\\README_DECRYPT.txt", "name": "README_DECRYPT.txt"}],
    }
    d = diff_file_renames(base, cur, rename_limit=20)
    assert d["snapshot_rename_count"] == 25
    assert d["total_renames"] == 28
    assert d["exceeds_limit"] and d["alert"]


# ---------------- HubApi security methods ----------------
def _mk_api():
    st = CredentialStore()
    st.set("servidor", "Administrator", "p1")
    st.set("estacoes", "ti", "p2")
    rec = Recorder({"ok": True})
    return HubApi(st, rec), rec


def test_api_security_validation_and_dispatch():
    api, rec = _mk_api()

    api.security_processes("servidor", ["ok.exe"])
    assert rec.calls[-1][0] == "security.processes" and rec.calls[-1][1] == {"target": "servidor", "whitelist": ["ok.exe"]}
    assert "servidor" in rec.calls[-1][2]

    api.security_processes("PC-010")
    assert "estacoes" in rec.calls[-1][2]

    api.security_process_kill(1234, "servidor")
    assert rec.calls[-1][0] == "security.process_kill" and rec.calls[-1][1] == {"target": "servidor", "pid": 1234}

    for bad_pid in (0, 4, -1, True, "123"):
        with pytest.raises(BadParams):
            api.security_process_kill(bad_pid)  # type: ignore

    api.security_shadows()
    assert rec.calls[-1][0] == "security.shadows"

    api.security_network("PC-012")
    assert rec.calls[-1][0] == "security.network" and "estacoes" in rec.calls[-1][2]

    api.security_ransomware(["D:\\Dados"], 15)
    assert rec.calls[-1][0] == "security.ransomware" and rec.calls[-1][1] == {"paths": ["D:\\Dados"], "window_min": 15}
    with pytest.raises(BadParams):
        api.security_ransomware(window_min=0)

    api.security_accounts()
    assert rec.calls[-1][0] == "security.accounts"

    api.security_auth_events(6)
    assert rec.calls[-1][0] == "security.auth_events" and rec.calls[-1][1] == {"hours": 6}
    with pytest.raises(BadParams):
        api.security_auth_events(0)

    api.security_service_anomalies(2)
    assert rec.calls[-1][0] == "security.service_anomalies"

    api.security_dns(4)
    assert rec.calls[-1][0] == "security.dns"

    # Sem credencial -> NeedCredentials
    no_cred = HubApi(CredentialStore(), rec)
    with pytest.raises(NeedCredentials) as ei:
        no_cred.security_shadows()
    assert ei.value.scope == "servidor"


# ---------------- AlertEngine with security layers ----------------
class FakeSecApi:
    def __init__(self):
        self.hosts = [{"name": "Server", "ping": True, "winrm": True}]
        self.services = [{"name": "S1", "status": "Running", "monitor": True}]
        self.health = {"cpu_pct": 15, "mem_total_gb": 32, "mem_free_gb": 16,
                       "disks": [{"unit": "C:", "total_gb": 200, "free_gb": 100}]}
        self.processes = {"host": "Server", "processes": []}
        self.shadows = {"host": "Server", "ts": "2026-11-26T12:00:00", "count": 4, "vss_status": "Running",
                        "tamper_processes": [], "tamper_events": []}
        self.network = {"host": "Server", "connections": []}
        self.ransomware = {"host": "Server", "ts": "2026-11-26T12:00:00", "audit_rename_events": 0,
                           "suspicious_extensions": [], "ransom_notes": [], "file_snapshot": {"D:\\A|f1": ".docx"}}
        self.accounts = {"host": "Server", "users": [{"name": "Administrator", "enabled": True}],
                         "groups": [{"name": "Administrators", "members": ["SERVER\\Administrator"]}]}
        self.auth = {"host": "Server", "failed_logons": 0, "summary": {}, "top_failed_sources": []}
        self.svc_anom = {"host": "Server", "security_services": [{"name": "WinDefend", "display": "Defender", "status": "Running", "start_type": "Automatic"}],
                         "unexpected_stops": [], "new_services": []}
        self.dns = {"host": "Server", "nxdomain_count": 0, "entries": []}

    def test_hosts(self, names=None): return self.hosts
    def services_status(self): return self.services
    def server_health(self): return self.health
    def security_processes(self, target="servidor", whitelist=None): return self.processes
    def security_shadows(self): return self.shadows
    def security_network(self, target="servidor"): return self.network
    def security_ransomware(self, paths=None, window_min=10): return self.ransomware
    def security_accounts(self): return self.accounts
    def security_auth_events(self, hours=1): return self.auth
    def security_service_anomalies(self, hours=1): return self.svc_anom
    def security_dns(self, hours=1): return self.dns


SEC_CFG = {
    "Servidor": {"Nome": "Server"},
    "Alertas": {"DiscoPctAviso": 80, "DiscoPctCritico": 90, "CpuPct": 90, "MemPct": 92, "CiclosParaAlertarCpuMem": 2},
    "Seguranca": {
        "Ativo": True, "VerificarProcessos": True, "VerificarShadowCopies": True, "VerificarRede": True,
        "VerificarRansomware": True, "VerificarContas": True, "VerificarAutenticacao": True,
        "VerificarServicosAnomalos": True, "VerificarDns": True,
        "LimiteFalhasLogon": 5, "LimiteRenamesRansomware": 1, "PastasRansomware": [], "ProcessosWhitelist": [],
    },
}


def test_alert_engine_security_lifecycle():
    api, st = FakeSecApi(), Store(":memory:")
    eng = AlertEngine(api, st, SEC_CFG)

    # Ciclo 1: saudável -> estabelece baselines de shadows, accounts e ransomware_files
    r1 = eng.run_cycle()
    assert r1["new"] == [] and r1["errors"] == []
    assert "security.processes" in r1["checked"] and "security.dns" in r1["checked"]
    assert st.get_baseline("shadows")["data"]["count"] == 4
    assert st.get_baseline("accounts") is not None

    # Ciclo 2: simula incidentes em todas as 8 camadas!
    api.processes["processes"] = [{"pid": 666, "name": "mimikatz.exe", "user": "SYSTEM", "risk": "crit", "reason": "Cred dumping", "cmdline": "mimikatz sekurlsa::logonpasswords"}]
    api.shadows["count"] = 0
    api.shadows["tamper_processes"] = [{"pid": 777, "name": "vssadmin.exe", "cmdline": "vssadmin delete shadows /all"}]
    api.network["connections"] = [{"local_addr": "10.10.0.2", "local_port": 50000, "remote_addr": "1.2.3.4", "remote_port": 4444, "pid": 888, "process": "powershell.exe", "risk": "crit", "reason": "C2"}]
    api.ransomware["file_snapshot"] = {"D:\\A|f1": ".locked"}
    api.ransomware["ransom_notes"] = [{"path": "D:\\A\\README_DECRYPT.txt", "name": "README_DECRYPT.txt"}]
    api.accounts["users"].append({"name": "hacker", "enabled": True})
    api.accounts["groups"][0]["members"].append("SERVER\\hacker")
    api.auth = {"failed_logons": 12, "summary": {"4625": 12, "1102": 1}, "top_failed_sources": [{"source": "10.10.0.99", "count": 12}]}
    api.svc_anom["security_services"][0]["status"] = "Stopped"
    api.svc_anom["new_services"] = [{"id": 7045, "service": "PSEXESVC", "message": "Installed"}]
    api.dns["entries"] = [{"domain": "bad.duckdns.org", "source": "DNS-Client Log", "data": "1.2.3.4", "risk": "crit", "reason": "DDNS"}]

    r2 = eng.run_cycle()
    keys = {i["key"] for i in r2["new"]}
    assert "sec:proc:mimikatz.exe:666" in keys
    assert "sec:shadow:drop" in keys and "sec:shadow:tamper" in keys
    assert "sec:net:powershell.exe:1.2.3.4:4444" in keys
    assert "sec:ransomware:notes" in keys and "sec:ransomware:renames" in keys
    assert "sec:account:user:hacker" in keys and "sec:account:group:administrators:server\\hacker" in keys
    assert "sec:auth:bruteforce" in keys and "sec:auth:log_cleared" in keys
    assert "sec:svc:security:windefend" in keys and "sec:svc:install:psexesvc" in keys
    assert "sec:dns:bad.duckdns.org" in keys

    # Ciclo 3: repete igual -> dedupe (nenhum incidente duplicado)
    r3 = eng.run_cycle()
    assert r3["new"] == []

    # Ciclo 4: normaliza -> incidentes resolvidos automaticamente
    api.processes["processes"] = []
    api.shadows["count"] = 4
    api.shadows["tamper_processes"] = []
    api.network["connections"] = []
    api.ransomware["ransom_notes"] = []
    api.accounts["users"] = [{"name": "Administrator", "enabled": True}]
    api.accounts["groups"][0]["members"] = ["SERVER\\Administrator"]
    api.auth = {"failed_logons": 0, "summary": {}, "top_failed_sources": []}
    api.svc_anom["security_services"][0]["status"] = "Running"
    api.svc_anom["new_services"] = []
    api.dns["entries"] = []

    r4 = eng.run_cycle()
    assert len(r4["resolved"]) >= 10
    assert st.count_open() == {"crit": 0, "warn": 0}


# ---------------- Config save_config_sections Seguranca ----------------
def test_save_config_seguranca(tmp_path):
    p = tmp_path / "hub.json"
    p.write_text(json.dumps({"Alertas": {"DiscoPctAviso": 80, "DiscoPctCritico": 90}, "Seguranca": {"Ativo": True}}), encoding="utf-8")
    save_config_sections({"Seguranca": {"Ativo": False, "LimiteFalhasLogon": 15, "PastasRansomware": [" D:\\Dados ", ""]}}, path=p)
    saved = json.loads(p.read_text(encoding="utf-8"))
    assert saved["Seguranca"]["Ativo"] is False
    assert saved["Seguranca"]["LimiteFalhasLogon"] == 15
    assert saved["Seguranca"]["PastasRansomware"] == ["D:\\Dados"]

    with pytest.raises(ValueError):
        save_config_sections({"Seguranca": {"CampoInvalido": 1}}, path=p)
    with pytest.raises(ValueError):
        save_config_sections({"Seguranca": {"LimiteFalhasLogon": 0}}, path=p)
    with pytest.raises(ValueError):
        save_config_sections({"Seguranca": {"Ativo": "sim"}}, path=p)


# ---------------- FakeHubApi demo smoke test ----------------
def test_fake_hub_api_security_demo():
    cfg = load_config()
    st = CredentialStore()
    st.set("servidor", "Administrator", "x")
    st.set("estacoes", "ti", "x")
    api = FakeHubApi(st, cfg, fail_rate=0.0, latency=(0.0, 0.0))

    p = api.security_processes()
    assert p["suspicious_count"] >= 1
    api.security_process_kill(6412)
    assert all(x["pid"] != 6412 for x in api.security_processes()["processes"])
    assert api.security_shadows()["count"] >= 1
    assert api.security_network()["suspicious_count"] >= 1
    assert len(api.security_ransomware()["scanned_paths"]) >= 1
    assert len(api.security_accounts()["users"]) >= 1
    assert api.security_auth_events()["failed_logons"] >= 1
    assert len(api.security_service_anomalies()["security_services"]) >= 1
    assert api.security_dns()["suspicious_count"] >= 1
    assert len(api.logs_query(2)["events"]) >= 1
    assert len(api.logs_query(3)["events"]) >= 1


def test_ui_seguranca_and_config_smoke():
    import os
    import subprocess
    import sys

    code = (
        "from PySide6.QtWidgets import QApplication\n"
        "from app.main import build_context\n"
        "from app.ui.main_window import MainWindow\n"
        "from app.ui.pages.configuracoes import ConfiguracoesPage\n"
        "from app.ui.pages.seguranca import SegurancaPage\n"
        "app = QApplication([])\n"
        "ctx = build_context(demo=True)\n"
        "ctx.store.set('servidor', 'Administrator', 'demo')\n"
        "ctx.store.set('estacoes', 'ti', 'demo')\n"
        "ctx.api.fail_rate = 0.0\n"
        "ctx.api.latency = (0.0, 0.0)\n"
        "w = MainWindow(ctx)\n"
        "w.nav_to('Segurança')\n"
        "page = SegurancaPage(ctx)\n"
        "assert page.tabs.count() == 7\n"
        "page._render_processes(ctx.api.security_processes())\n"
        "page._render_shadows(ctx.api.security_shadows())\n"
        "page._render_network(ctx.api.security_network())\n"
        "page._render_ransomware(ctx.api.security_ransomware())\n"
        "page._render_accounts(ctx.api.security_accounts())\n"
        "page._render_auth_svc({'auth': ctx.api.security_auth_events(), 'svc': ctx.api.security_service_anomalies()})\n"
        "page._render_dns(ctx.api.security_dns())\n"
        "page.on_theme()\n"
        "cfg_page = ConfiguracoesPage(ctx)\n"
        "patch = cfg_page._patch()\n"
        "assert 'Alertas' in patch and 'Seguranca' in patch and patch['Seguranca']['Ativo'] is True\n"
    )
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    proc = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr or proc.stdout
