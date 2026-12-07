"""Extensão da HubApi simulada para a camada de Segurança (modo --demo)."""
from __future__ import annotations

from datetime import datetime, timedelta


class SecurityMixin:
    def _init_sec(self):
        self._killed_pids: set[int] = set()

    def security_processes(self, target: str = "servidor", whitelist=None):
        scope = "servidor" if (target or "servidor").lower() == "servidor" else "estacoes"
        self._delay(scope, flaky=False)
        wl = {x.lower() for x in (whitelist or [])}
        now = datetime.now()
        host = self.cfg["Servidor"]["Nome"] if scope == "servidor" else target
        procs = [
            {"pid": 6412, "ppid": 4120, "name": "xmrig.exe", "user": "EMPRESA\\svc_temp",
             "path": "C:\\Users\\Public\\xmrig.exe", "cmdline": "C:\\Users\\Public\\xmrig.exe -o stratum+tcp://pool.supportxmr.com:3333 -u 44AFFq5",
             "mem_mb": 412.5, "created": (now - timedelta(minutes=18)).isoformat(timespec="seconds"),
             "risk": "crit", "reason": "Minerador de criptomoedas detectado"},
            {"pid": 5288, "ppid": 1184, "name": "powershell.exe", "user": "EMPRESA\\Administrator",
             "path": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
             "cmdline": "powershell.exe -NoP -w hidden -enc SQBFAFgAIAAoAE4AZQB3AC0ATwBiAGoAZQBjAHQAIABOAGUAdAAuAFcAZQBiAEMAbABpAGUAbgB0ACkA",
             "mem_mb": 84.2, "created": (now - timedelta(minutes=7)).isoformat(timespec="seconds"),
             "risk": "warn", "reason": "PowerShell ofuscado / download em memória"},
            {"pid": 2210, "ppid": 720, "name": "dbaccess64.exe", "user": "NT AUTHORITY\\SYSTEM",
             "path": "D:\\ERP\\DBAccess\\dbaccess64.exe", "cmdline": "D:\\ERP\\DBAccess\\dbaccess64.exe -service",
             "mem_mb": 9120.0, "created": (now - timedelta(days=12)).isoformat(timespec="seconds"), "risk": "ok", "reason": ""},
            {"pid": 3180, "ppid": 720, "name": "appserver.exe", "user": "NT AUTHORITY\\SYSTEM",
             "path": "D:\\ERP\\PRD\\bin\\appserver\\appserver.exe",
             "cmdline": "D:\\ERP\\PRD\\bin\\appserver\\appserver.exe -service",
             "mem_mb": 6840.0, "created": (now - timedelta(days=12)).isoformat(timespec="seconds"), "risk": "ok", "reason": ""},
            {"pid": 1844, "ppid": 720, "name": "sqlservr.exe", "user": "NT SERVICE\\MSSQLSERVER",
             "path": "C:\\Program Files\\Microsoft SQL Server\\MSSQL15\\MSSQL\\Binn\\sqlservr.exe",
             "cmdline": "sqlservr.exe -sMSSQLSERVER", "mem_mb": 5310.0,
             "created": (now - timedelta(days=12)).isoformat(timespec="seconds"), "risk": "ok", "reason": ""},
        ]
        out = []
        for p in procs:
            if p["pid"] in self._killed_pids:
                continue
            row = dict(p)
            if row["name"].lower() in wl:
                row["risk"], row["reason"] = "ok", ""
            out.append(row)
        crit = sum(1 for x in out if x["risk"] == "crit")
        warn = sum(1 for x in out if x["risk"] == "warn")
        return {
            "host": host, "ts": now.isoformat(timespec="seconds"), "total": len(out) + 118,
            "suspicious_count": crit + warn, "crit_count": crit, "warn_count": warn, "processes": out,
        }

    def security_process_kill(self, pid: int, target: str = "servidor"):
        scope = "servidor" if (target or "servidor").lower() == "servidor" else "estacoes"
        self._delay(scope, flaky=False)
        self._killed_pids.add(int(pid))
        host = self.cfg["Servidor"]["Nome"] if scope == "servidor" else target
        self._log("seguranca.process_kill", f"{host}#{pid}", "OK", "Processo encerrado (simulado)")
        return {"host": host, "pid": int(pid), "name": f"pid_{pid}", "ok": True, "error": None}

    def security_shadows(self):
        self._delay("servidor", flaky=False)
        now = datetime.now()
        return {
            "host": self.cfg["Servidor"]["Nome"], "ts": now.isoformat(timespec="seconds"),
            "count": 4, "vss_status": "Running", "swprv_status": "Running",
            "copies": [
                {"id": "{A1B2C3D4-0001}", "volume": "\\\\?\\Volume{d-dados}\\", "install_date": (now - timedelta(hours=3)).isoformat(timespec="seconds"), "originating": "Server"},
                {"id": "{A1B2C3D4-0002}", "volume": "\\\\?\\Volume{d-dados}\\", "install_date": (now - timedelta(hours=15)).isoformat(timespec="seconds"), "originating": "Server"},
                {"id": "{A1B2C3D4-0003}", "volume": "\\\\?\\Volume{c-sys}\\", "install_date": (now - timedelta(days=1)).isoformat(timespec="seconds"), "originating": "Server"},
                {"id": "{A1B2C3D4-0004}", "volume": "\\\\?\\Volume{d-dados}\\", "install_date": (now - timedelta(days=2)).isoformat(timespec="seconds"), "originating": "Server"},
            ],
            "storage": [{"volume": "D:", "used_gb": 18.4, "allocated_gb": 24.0, "max_gb": 100.0}],
            "tamper_processes": [],
            "tamper_events": [],
        }

    def security_network(self, target: str = "servidor"):
        scope = "servidor" if (target or "servidor").lower() == "servidor" else "estacoes"
        self._delay(scope, flaky=False)
        now = datetime.now()
        host = self.cfg["Servidor"]["Nome"] if scope == "servidor" else target
        conns = [
            {"local_addr": "10.10.0.2", "local_port": 51422, "remote_addr": "185.220.101.45", "remote_port": 4444,
             "state": "Established", "pid": 5288, "process": "powershell.exe", "path": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
             "is_external": True, "risk": "crit", "reason": "Conexão externa em porta típica de C2/minerador/Tor (:4444)"},
            {"local_addr": "10.10.0.2", "local_port": 51488, "remote_addr": "104.21.55.90", "remote_port": 3333,
             "state": "Established", "pid": 6412, "process": "xmrig.exe", "path": "C:\\Users\\Public\\xmrig.exe",
             "is_external": True, "risk": "crit", "reason": "Conexão externa em porta típica de C2/minerador/Tor (:3333)"},
            {"local_addr": "10.10.0.2", "local_port": 3389, "remote_addr": "10.10.0.35", "remote_port": 58901,
             "state": "Established", "pid": 912, "process": "svchost.exe", "path": "C:\\Windows\\System32\\svchost.exe",
             "is_external": False, "risk": "ok", "reason": ""},
            {"local_addr": "10.10.0.2", "local_port": 1433, "remote_addr": "10.10.0.2", "remote_port": 49812,
             "state": "Established", "pid": 1844, "process": "sqlservr.exe", "path": "C:\\Program Files\\Microsoft SQL Server\\sqlservr.exe",
             "is_external": False, "risk": "ok", "reason": ""},
            {"local_addr": "0.0.0.0", "local_port": 5985, "remote_addr": "0.0.0.0", "remote_port": 0,
             "state": "Listen", "pid": 4, "process": "System", "path": "",
             "is_external": False, "risk": "ok", "reason": ""},
        ]
        return {
            "host": host, "ts": now.isoformat(timespec="seconds"), "total": 48, "established": 19, "listen": 29,
            "external_count": 2, "suspicious_count": 2, "crit_count": 2, "warn_count": 0, "connections": conns,
        }

    def security_ransomware(self, paths=None, window_min: int = 10):
        self._delay("servidor", flaky=False)
        now = datetime.now()
        return {
            "host": self.cfg["Servidor"]["Nome"], "ts": now.isoformat(timespec="seconds"),
            "window_min": window_min, "scanned_paths": paths or ["D:\\Compartilhado", "D:\\ERP\\Dados"],
            "recent_changes": 6, "audit_rename_events": 0, "auditing_enabled": False,
            "suspicious_extensions": [], "ransom_notes": [],
            "sample_files": [
                {"path": "D:\\Compartilhado\\Financeiro\\fechamento_nov.xlsx", "ext": ".xlsx", "size_kb": 142.3,
                 "modified": (now - timedelta(minutes=2)).isoformat(timespec="seconds")},
                {"path": "D:\\Compartilhado\\PCP\\ordem_producao_884.pdf", "ext": ".pdf", "size_kb": 88.0,
                 "modified": (now - timedelta(minutes=5)).isoformat(timespec="seconds")},
            ],
            "file_snapshot": {
                "D:\\Compartilhado\\Financeiro|fechamento_nov": ".xlsx",
                "D:\\Compartilhado\\PCP|ordem_producao_884": ".pdf",
            },
        }

    def security_accounts(self):
        self._delay("servidor", flaky=False)
        now = datetime.now()
        return {
            "host": self.cfg["Servidor"]["Nome"], "ts": now.isoformat(timespec="seconds"), "is_dc": False,
            "users": [
                {"name": "Administrator", "enabled": True, "last_logon": (now - timedelta(hours=2)).isoformat(timespec="seconds"),
                 "password_last_set": (now - timedelta(days=45)).isoformat(timespec="seconds"), "sid": "S-1-5-21-500", "description": "Conta interna de administração"},
                {"name": "ti", "enabled": True, "last_logon": (now - timedelta(hours=1)).isoformat(timespec="seconds"),
                 "password_last_set": (now - timedelta(days=30)).isoformat(timespec="seconds"), "sid": "S-1-5-21-1001", "description": "Equipe de TI"},
                {"name": "svc_erp", "enabled": True, "last_logon": (now - timedelta(days=1)).isoformat(timespec="seconds"),
                 "password_last_set": (now - timedelta(days=90)).isoformat(timespec="seconds"), "sid": "S-1-5-21-1002", "description": "Serviço do ERP"},
                {"name": "Guest", "enabled": False, "last_logon": None, "password_last_set": None, "sid": "S-1-5-21-501", "description": "Convidado"},
            ],
            "groups": [
                {"name": "Administrators", "members": ["SERVER\\Administrator", "EMPRESA\\ti"]},
                {"name": "Remote Desktop Users", "members": ["EMPRESA\\ti", "EMPRESA\\GrupoERP"]},
                {"name": "Backup Operators", "members": ["SERVER\\svc_backup"]},
            ],
        }

    def security_auth_events(self, hours: int = 1):
        self._delay("servidor", flaky=False)
        now = datetime.now()
        return {
            "host": self.cfg["Servidor"]["Nome"], "ts": now.isoformat(timespec="seconds"), "hours": hours,
            "total": 15, "failed_logons": 14, "summary": {"4625": 14, "4740": 1},
            "top_failed_sources": [{"source": "10.10.0.77", "count": 11}, {"source": "10.10.0.42", "count": 3}],
            "events": [
                {"time": (now - timedelta(minutes=6)).isoformat(timespec="seconds"), "id": 4740,
                 "category": "Conta bloqueada (lockout)", "severity": "warn",
                 "message": "Uma conta de usuário foi bloqueada. Nome da Conta: financeiro02. Origem: PC-021."},
                {"time": (now - timedelta(minutes=8)).isoformat(timespec="seconds"), "id": 4625,
                 "category": "Falha de logon", "severity": "warn",
                 "message": "Falha ao fazer logon em uma conta. Nome da Conta: Administrator. Endereço de Rede de Origem: 10.10.0.77"},
            ],
            "error": None,
        }

    def security_service_anomalies(self, hours: int = 1):
        self._delay("servidor", flaky=False)
        now = datetime.now()
        return {
            "host": self.cfg["Servidor"]["Nome"], "ts": now.isoformat(timespec="seconds"), "hours": hours,
            "security_services": [
                {"name": "WinDefend", "display": "Microsoft Defender Antivirus", "status": "Running", "start_type": "Automatic"},
                {"name": "EventLog", "display": "Windows Event Log", "status": "Running", "start_type": "Automatic"},
                {"name": "VSS", "display": "Volume Shadow Copy", "status": "Running", "start_type": "Manual"},
                {"name": "MpsSvc", "display": "Windows Defender Firewall", "status": "Running", "start_type": "Automatic"},
                {"name": "Schedule", "display": "Task Scheduler", "status": "Running", "start_type": "Automatic"},
            ],
            "unexpected_stops": [
                {"time": (now - timedelta(minutes=34)).isoformat(timespec="seconds"), "id": 7031,
                 "service": "ErpDbAccess", "message": "O serviço ErpDbAccess terminou inesperadamente pela 1a vez."},
            ],
            "new_services": [],
            "start_type_changes": [],
        }

    def security_dns(self, hours: int = 1):
        self._delay("servidor", flaky=False)
        now = datetime.now()
        return {
            "host": self.cfg["Servidor"]["Nome"], "ts": now.isoformat(timespec="seconds"), "hours": hours,
            "log_enabled": True, "total_queries": 182, "cache_count": 46, "nxdomain_count": 7, "suspicious_count": 2,
            "entries": [
                {"time": (now - timedelta(minutes=4)).isoformat(timespec="seconds"), "source": "DNS-Client Log",
                 "domain": "update-node.duckdns.org", "data": "185.220.101.45",
                 "risk": "crit", "reason": "Domínio de túnel/DDNS/exfiltração frequentemente abusado"},
                {"time": (now - timedelta(minutes=11)).isoformat(timespec="seconds"), "source": "Cache DNS",
                 "domain": "xk9p2m7q4w8z1v6r3t.top", "data": "91.214.124.19",
                 "risk": "warn", "reason": "TLD de alto risco (.top)"},
                {"time": (now - timedelta(minutes=1)).isoformat(timespec="seconds"), "source": "Cache DNS",
                 "domain": "erp.exemplo.com.br", "data": "200.150.10.22", "risk": "ok", "reason": ""},
                {"time": (now - timedelta(minutes=2)).isoformat(timespec="seconds"), "source": "Cache DNS",
                 "domain": "windowsupdate.microsoft.com", "data": "20.190.151.7", "risk": "ok", "reason": ""},
            ],
        }
