"""HubApi simulada (mesma interface da real) para desenvolver/demonstrar sem servidor."""
from __future__ import annotations

import random
import threading
import time
from datetime import datetime, timedelta

from app.dev.fallbacks import errors


from app.dev.fake_f2 import Fase2Mixin
from app.dev.fake_security import SecurityMixin


class FakeHubApi(Fase2Mixin, SecurityMixin):
    def __init__(self, store, config: dict, fail_rate: float = 0.06, latency=(0.3, 1.5)):
        self.store = store
        self.cfg = config
        self.fail_rate = fail_rate
        self.latency = latency
        self._lock = threading.Lock()
        self._rng = random.Random(42)
        self._cpu = 34.0
        self._t0 = time.time()
        self.operator = "EMPRESA\\ti.operador"
        names = [s["Nome"] for s in config.get("Servicos", [])]
        self._mon = {s["Nome"]: s.get("Monitorar", True) for s in config.get("Servicos", [])}
        self._svc = {n: "Running" for n in names}
        if "ErpServerAtualizacao" in self._svc:
            self._svc["ErpServerAtualizacao"] = "Stopped"
        if "ERP_APPSERVER_debug" in self._svc:
            self._svc["ERP_APPSERVER_debug"] = "Stopped"
        self._down = {"PC-011", "PC-019", "PC-026"}
        self._half = {"PC-014", "PC-030"}
        self._audit = self._seed_audit()
        self._events = self._seed_events()
        self._init_f2()
        self._init_sec()

    # ---- utilidades ----
    def _delay(self, scope=None, flaky=True):
        if scope and not self.store.has(scope):
            raise errors.NeedCredentials(scope)
        time.sleep(self._rng.uniform(*self.latency))
        if flaky and self._rng.random() < self.fail_rate:
            raise errors.UnreachableError("Não foi possível conectar ao servidor 'Server' via WinRM (falha simulada). Tente novamente.")

    def _log(self, action, target, result, detail=""):
        with self._lock:
            self._audit.insert(0, {"time": datetime.now().isoformat(timespec="seconds"), "user": self.operator,
                                   "host": "Server", "action": action, "target": target,
                                   "result": result, "detail": detail})

    # ---- API ----
    def test_hosts(self, names=None):
        self._delay()
        if names is None:
            names = [self.cfg["Servidor"]["Nome"]] + [e["Nome"] for e in self.cfg["Estacoes"]]
        out = []
        for n in names:
            down = n in self._down
            half = n in self._half
            out.append({"name": n, "ping": not down, "winrm": not down and not half})
        return out

    def server_health(self):
        self._delay("servidor")
        with self._lock:
            self._cpu = min(97.0, max(4.0, self._cpu + self._rng.uniform(-9, 11)))
            cpu = self._cpu
        total = 128.0
        return {
            "uptime_s": int(time.time() - self._t0) + 12 * 86400 + 5400,
            "cpu_pct": round(cpu, 1), "mem_total_gb": total,
            "mem_free_gb": round(total * self._rng.uniform(0.18, 0.4), 1),
            "disks": [{"unit": "C:", "total_gb": 237.0, "free_gb": 61.4},
                      {"unit": "D:", "total_gb": 1862.0, "free_gb": 214.9},
                      {"unit": "E:", "total_gb": 931.0, "free_gb": 38.2}],
            "top": [{"name": "dbaccess64", "mem_mb": 9120}, {"name": "appserver", "mem_mb": 6840},
                    {"name": "sqlservr", "mem_mb": 5310}],
        }

    def services_status(self):
        self._delay("servidor")
        with self._lock:
            return [{"name": n, "status": s, "start_type": "Automatic", "monitor": self._mon[n]}
                    for n, s in self._svc.items()]

    def services_action(self, action, names):
        self._delay("servidor", flaky=False)
        res = []
        order = list(names) if action != "stop" else list(reversed(names))
        for n in order:
            with self._lock:
                before = self._svc.get(n, "NotFound")
                err = None
                after = before
                if before == "NotFound":
                    err = "Serviço não encontrado."
                elif n.endswith("EAI") and action in ("restart", "stop") and self._rng.random() < 0.35:
                    err = "Tempo esgotado aguardando o serviço parar (simulado)."
                    after = "StopPending"
                else:
                    after = "Stopped" if action == "stop" else "Running"
                self._svc[n] = after
            res.append({"name": n, "action": action, "before": before, "after": after, "error": err})
            self._log(f"services.{action}", n, "ERRO" if err else "OK", err or f"{before} -> {after}")
        return res

    def logs_query(self, source_index, hours=24, max_events=500):
        self._delay("servidor")
        limit = datetime.now() - timedelta(hours=hours)
        ev = [e for e in self._events if datetime.fromisoformat(e["time"]) >= limit]
        if source_index == 1:
            ev = [e for e in ev if e["log"].startswith("Microsoft-Windows-Remote")]
        elif source_index == 2:
            ev = [e for e in ev if e["log"] == "Security"]
        elif source_index == 3:
            ev = [e for e in ev if e["log"].startswith("Microsoft-Windows-DNS-Client")]
        else:
            ev = [e for e in ev if e["log"] in ("System", "Application")]
        return {"total": len(ev), "events": ev[:max_events]}

    def wallpaper_apply(self, names):
        self._delay("estacoes", flaky=False)
        res = []
        for n in names:
            if n in self._down:
                r = {"name": n, "status": "OFFLINE", "online": 0, "offline": 1, "detail": "Estação não respondeu ao ping."}
            elif n in self._half:
                r = {"name": n, "status": "PARCIAL", "online": 1, "offline": 1, "detail": "Aplicado em 1 de 2 sessões."}
            elif n == "PC-033":
                r = {"name": n, "status": "ERRO", "online": 1, "offline": 0, "detail": "Acesso negado ao copiar a imagem de origem."}
            else:
                r = {"name": n, "status": "OK", "online": 1, "offline": 0, "detail": "Papel de parede aplicado."}
            res.append(r)
            self._log("wallpaper.apply", n, r["status"], r["detail"])
        return res

    def audit_read(self, limit=100):
        self._delay(flaky=True)
        with self._lock:
            return list(self._audit[:limit])

    # ---- dados iniciais ----
    def _seed_audit(self):
        r = random.Random(7)
        now = datetime.now()
        acts = [("services.restart", "ErpServerMaster"), ("services.start", "NfeService"),
                ("services.stop", "ERP_APPSERVER_debug"), ("wallpaper.apply", "PC-012"),
                ("services.restart", "ERP_APPSERVER_02"), ("wallpaper.apply", "PC-040")]
        out = []
        for i in range(40):
            a, t = r.choice(acts)
            res = r.choices(["OK", "ERRO"], [9, 1])[0]
            out.append({"time": (now - timedelta(hours=i * 5 + r.randint(0, 3))).isoformat(timespec="seconds"),
                        "user": r.choice(["EMPRESA\\ti.operador", "EMPRESA\\admin"]), "host": "Server",
                        "action": a, "target": t, "result": res,
                        "detail": "" if res == "OK" else "Falha ao executar (simulado)."})
        return out

    def _seed_events(self):
        r = random.Random(11)
        now = datetime.now()
        msgs = [
            ("Error", "System", "Service Control Manager", 7031, "O serviço ERP DbAccess terminou inesperadamente. Ele terminou 1 vez(es). A seguinte ação corretiva será executada em 60000 milissegundos: Reiniciar o serviço."),
            ("Warning", "System", "Disk", 153, "A operação de E/S no deslocamento lógico de bloco 0x1a2b3c4 foi repetida para o disco 2."),
            ("Error", "Application", "Application Error", 1000, "Nome do aplicativo com falha: appserver.exe, versão: 20.1.1.4\nNome do módulo com falha: ntdll.dll\nCódigo de exceção: 0xc0000374"),
            ("Warning", "Application", "MSSQLSERVER", 17137, "Banco de dados ERP_PRD: autoclose está ativado e pode causar lentidão."),
            ("Error", "System", "Microsoft-Windows-DistributedCOM", 10016, "As configurações de permissão específicas do aplicativo não concedem permissão de Ativação Local para o aplicativo COM."),
            ("Warning", "System", "Tcpip", 4227, "TCP/IP falhou ao estabelecer uma conexão de saída porque a porta dinâmica estava esgotada."),
            ("Error", "Application", "ESENT", 455, "Erro -1032 ao abrir o arquivo de log C:\\Windows\\system32\\LogFiles\\Sum\\Svc.log."),
            ("Warning", "System", "Kerberos", 4, "Falha na autenticação do cliente Kerberos para a conta EMPRESA\\svc_erp."),
        ]
        out = []
        for i in range(260):
            lv, log, prov, eid, m = r.choice(msgs)
            out.append({"time": (now - timedelta(minutes=i * r.randint(4, 9))).isoformat(timespec="seconds"),
                        "log": log, "provider": prov, "id": eid, "level": lv, "message": m})
        for i in range(25):
            out.append({"time": (now - timedelta(minutes=i * 40 + 3)).isoformat(timespec="seconds"),
                        "log": "Microsoft-Windows-RemoteDesktopServices-RdpCoreTS/Operational",
                        "provider": "Microsoft-Windows-RemoteDesktopServices-RdpCoreTS",
                        "id": r.choice([131, 140, 226]), "level": r.choice(["Warning", "Error", "Information"]),
                        "message": r.choice(["O servidor aceitou uma nova conexão TCP do cliente 10.10.0.%d." % r.randint(10, 90),
                                             "A conexão do cliente 10.10.0.%d foi encerrada: o tempo limite foi excedido." % r.randint(10, 90)])})
        for i in range(16):
            eid = r.choice([4625, 4625, 4625, 4740, 4732, 4698])
            out.append({"time": (now - timedelta(minutes=i * 25 + 2)).isoformat(timespec="seconds"),
                        "log": "Security", "provider": "Microsoft-Windows-Security-Auditing",
                        "id": eid, "level": "Warning" if eid in (4625, 4740) else "Information",
                        "message": f"Evento de auditoria Security ID {eid} registrado no servidor (simulado)."})
        for i in range(12):
            dom = r.choice(["erp.exemplo.com.br", "update-node.duckdns.org", "windowsupdate.microsoft.com", "xk9p2m7q4w8z1v6r3t.top"])
            out.append({"time": (now - timedelta(minutes=i * 18 + 5)).isoformat(timespec="seconds"),
                        "log": "Microsoft-Windows-DNS-Client/Operational", "provider": "Microsoft-Windows-DNS-Client",
                        "id": r.choice([3006, 3008, 3020]), "level": "Information",
                        "message": f"Consulta DNS para o nome {dom} concluída."})
        out.sort(key=lambda e: e["time"], reverse=True)
        return out
