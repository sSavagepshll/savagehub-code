"""Motor de alertas: roda os checks, abre/resolve incidentes e grava métricas.

Chaves dos incidentes (uma por condição; reabrir a mesma key não duplica):
  host:<Nome>      servidor (crit) ou estação (warn, só com AlertarEstacoesOffline) sem ping
  service:<nome>   serviço monitorado Stopped/NotFound (crit)
  disk:<unidade>   disco acima de DiscoPctAviso (warn) / DiscoPctCritico (crit), ex. "disk:C:"
  cpu | mem        acima do limite por CiclosParaAlertarCpuMem ciclos seguidos (warn)
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable

from .api import HubApi
from .config import load_config
from .errors import HubError, NeedCredentials
from .security import diff_accounts, diff_file_renames, diff_shadows
from .store import Store, now_iso

_DEFAULTS = {"DiscoPctAviso": 80, "DiscoPctCritico": 90, "CpuPct": 90, "MemPct": 92,
             "CiclosParaAlertarCpuMem": 2, "AlertarEstacoesOffline": False}
_SEC_DEFAULTS = {
    "Ativo": False,
    "VerificarProcessos": True,
    "VerificarShadowCopies": True,
    "VerificarRede": True,
    "VerificarRansomware": True,
    "VerificarContas": True,
    "VerificarAutenticacao": True,
    "VerificarServicosAnomalos": True,
    "VerificarDns": True,
    "LimiteFalhasLogon": 10,
    "LimiteRenamesRansomware": 20,
    "PastasRansomware": [],
    "ProcessosWhitelist": [],
}


class AlertEngine:
    """Executa os ciclos de verificação. `run_cycle` é bloqueante (usar via AsyncRunner)."""

    def __init__(self, api: HubApi, store: Store, config: dict | None = None) -> None:
        self.api = api
        self.store = store
        self.config = config if config is not None else load_config()
        self._cpu_streak = 0
        self._mem_streak = 0
        self._last_purge: datetime | None = None

    # ---- utilidades ----
    def _cfg(self, key: str) -> Any:
        return {**_DEFAULTS, **(self.config.get("Alertas") or {})}[key]

    def _sec_cfg(self, key: str) -> Any:
        return {**_SEC_DEFAULTS, **(self.config.get("Seguranca") or {})}[key]

    def _raise(self, key: str, sev: str, title: str, detail: str, active: set[str],
               new: list[dict]) -> None:
        active.add(key)
        inc_id, is_new = self.store.open_incident(key, sev, title, detail)
        if is_new:
            inc = self.store.get_incident(inc_id)
            if inc:
                new.append(inc)

    def _reconcile(self, prefix: str, active: set[str], resolved: list[str]) -> None:
        """Resolve incidentes abertos com o prefixo cuja key não está mais ativa."""
        for inc in self.store.incidents(limit=1000):
            k = inc["key"]
            if inc["state"] != "resolved" and k.startswith(prefix) and k not in active:
                if self.store.resolve_incident(k) and k not in resolved:
                    resolved.append(k)

    # ---- checks ----
    def _check_hosts(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        rows = self.api.test_hosts()
        server = str(self.config.get("Servidor", {}).get("Nome", "")).lower()
        alert_st = bool(self._cfg("AlertarEstacoesOffline"))
        active: set[str] = set()
        ctx["hosts_total"] = len(rows)
        ctx["hosts_online"] = sum(1 for r in rows if r.get("ping"))
        for r in rows:
            name = str(r.get("name", ""))
            if r.get("ping"):
                continue
            if name.lower() == server:
                self._raise(f"host:{name}", "crit", f"Servidor {name} offline",
                            "Sem resposta de ping.", active, new)
            elif alert_st:
                self._raise(f"host:{name}", "warn", f"Estação {name} offline",
                            "Sem resposta de ping.", active, new)
        self._reconcile("host:", active, resolved)

    def _check_services(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        rows = self.api.services_status()
        active: set[str] = set()
        monitored = [r for r in rows if r.get("monitor", True) is not False]
        ctx["services_total"] = len(monitored)
        ctx["services_running"] = sum(1 for r in monitored if r.get("status") == "Running")
        for r in monitored:
            if r.get("status") in ("Stopped", "NotFound"):
                n = str(r.get("name", ""))
                self._raise(f"service:{n}", "crit", f"Serviço {n} parado",
                            f"Estado: {r.get('status')}.", active, new)
        self._reconcile("service:", active, resolved)

    def _check_health(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        h = self.api.server_health()
        warn, crit = float(self._cfg("DiscoPctAviso")), float(self._cfg("DiscoPctCritico"))
        need = int(self._cfg("CiclosParaAlertarCpuMem"))
        active: set[str] = set()
        disk_max = 0.0
        for d in h.get("disks") or []:
            total, free = d.get("total_gb"), d.get("free_gb")
            if not total:
                continue
            pct = (total - (free or 0)) / total * 100
            disk_max = max(disk_max, pct)
            unit = str(d.get("unit", "?"))
            if pct >= crit:
                self._raise(f"disk:{unit}", "crit", f"Disco {unit} quase cheio",
                            f"{pct:.0f}% usado (crítico a partir de {crit:.0f}%).", active, new)
            elif pct >= warn:
                self._raise(f"disk:{unit}", "warn", f"Disco {unit} com pouco espaço",
                            f"{pct:.0f}% usado (aviso a partir de {warn:.0f}%).", active, new)
        self._reconcile("disk:", active, resolved)

        cpu = h.get("cpu_pct")
        mt, mf = h.get("mem_total_gb"), h.get("mem_free_gb")
        mem = (mt - (mf or 0)) / mt * 100 if mt else None
        self._cpu_streak = self._cpu_streak + 1 if cpu is not None and cpu >= float(self._cfg("CpuPct")) else 0
        self._mem_streak = self._mem_streak + 1 if mem is not None and mem >= float(self._cfg("MemPct")) else 0
        for key, streak, label, val, lim in (("cpu", self._cpu_streak, "CPU", cpu, self._cfg("CpuPct")),
                                             ("mem", self._mem_streak, "Memória", mem, self._cfg("MemPct"))):
            ka: set[str] = set()
            if streak >= need and val is not None:
                self._raise(key, "warn", f"{label} do servidor alta",
                            f"{val:.0f}% (limite {lim}%) por {streak} ciclos.", ka, new)
            if not ka and streak == 0:
                if self.store.resolve_incident(key):
                    resolved.append(key)
        ctx.update(cpu_pct=cpu, mem_pct=mem, disk_max_pct=disk_max if h.get("disks") else None)

    # ---- checks de segurança ----
    def _check_sec_processes(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        wl = list(self._sec_cfg("ProcessosWhitelist") or [])
        res = self.api.security_processes("servidor", wl or None)
        active: set[str] = set()
        for p in (res.get("processes") or []):
            risk = str(p.get("risk") or "ok")
            if risk not in ("crit", "warn"):
                continue
            name = str(p.get("name") or "?")
            pid = p.get("pid", 0)
            reason = str(p.get("reason") or "Processo suspeito")
            cmd = str(p.get("cmdline") or p.get("path") or "")[:160]
            detail = f"PID {pid} ({p.get('user') or 'n/d'}): {reason}" + (f" | {cmd}" if cmd else "")
            self._raise(f"sec:proc:{name.lower()}:{pid}", risk, f"Processo suspeito: {name}", detail, active, new)
        self._reconcile("sec:proc:", active, resolved)

    def _check_sec_shadows(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        res = self.api.security_shadows()
        base_row = self.store.get_baseline("shadows")
        base_data = base_row["data"] if base_row else None
        d = diff_shadows(base_data, res)
        cur_count = d["current_count"]
        if base_data is None or cur_count > int(base_data.get("count") or 0):
            self.store.set_baseline("shadows", {"count": cur_count, "ts": res.get("ts")})
        active: set[str] = set()
        if d["tamper_active"]:
            tp = ", ".join(f"{x.get('name')} (PID {x.get('pid')})" for x in d["tamper_processes"][:3])
            ev = f"{len(d['crit_events'])} evento(s) 4688" if d["crit_events"] else ""
            detail = "; ".join(x for x in (tp, ev) if x) or "Atividade suspeita em Shadow Copies."
            self._raise("sec:shadow:tamper", "crit", "Tentativa de remoção de Shadow Copies (vssadmin/wbadmin)", detail, active, new)
        if d["dropped"]:
            msg = (f"Shadow Copies zeradas (havia {d['baseline_count']}, agora 0)!" if d["dropped_to_zero"]
                   else f"Contagem caiu de {d['baseline_count']} para {cur_count} (-{d['delta']}).")
            self._raise("sec:shadow:drop", "crit", "Queda abrupta de Shadow Copies no servidor", msg, active, new)
        if d["vss_down"]:
            self._raise("sec:shadow:vss", "crit", "Serviço VSS indisponível", f"Estado atual: {res.get('vss_status')}", active, new)
        self._reconcile("sec:shadow:", active, resolved)

    def _check_sec_network(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        res = self.api.security_network("servidor")
        active: set[str] = set()
        for c in (res.get("connections") or []):
            risk = str(c.get("risk") or "ok")
            if risk not in ("crit", "warn"):
                continue
            proc = str(c.get("process") or "?")
            rem = f"{c.get('remote_addr')}:{c.get('remote_port')}"
            detail = f"{c.get('reason') or 'Conexão suspeita'} ({c.get('local_addr')}:{c.get('local_port')} -> {rem}, PID {c.get('pid')})"
            self._raise(f"sec:net:{proc.lower()}:{rem}", risk, f"Conexão suspeita: {proc} -> {rem}", detail, active, new)
        self._reconcile("sec:net:", active, resolved)

    def _check_sec_ransomware(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        paths = list(self._sec_cfg("PastasRansomware") or [])
        res = self.api.security_ransomware(paths or None, 10)
        base_row = self.store.get_baseline("ransomware_files")
        base_data = base_row["data"] if base_row else None
        lim = int(self._sec_cfg("LimiteRenamesRansomware") or 20)
        d = diff_file_renames(base_data, res, lim)
        self.store.set_baseline("ransomware_files", {"file_snapshot": res.get("file_snapshot") or {}, "ts": res.get("ts")})
        active: set[str] = set()
        if d["ransom_notes"]:
            sample = ", ".join(x.get("name", "?") for x in d["ransom_notes"][:3])
            self._raise("sec:ransomware:notes", "crit", "Possível nota de resgate (ransomware) detectada!",
                        f"{len(d['ransom_notes'])} arquivo(s): {sample}", active, new)
        if d["suspicious_extensions"]:
            sample = ", ".join(x.get("path", "?") for x in d["suspicious_extensions"][:2])
            self._raise("sec:ransomware:ext", "crit", "Arquivos com extensão típica de ransomware detectados!",
                        f"{len(d['suspicious_extensions'])} arquivo(s): {sample}", active, new)
        if d["exceeds_limit"]:
            self._raise("sec:ransomware:renames", "crit", "Renomeações em massa detectadas (possível criptografia)!",
                        f"{d['total_renames']} renames (snapshot: {d['snapshot_rename_count']}, auditoria 4663: {d['audit_rename_events']}; limite {lim}).",
                        active, new)
        self._reconcile("sec:ransomware:", active, resolved)

    def _check_sec_accounts(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        res = self.api.security_accounts()
        base_row = self.store.get_baseline("accounts")
        if base_row is None:
            self.store.set_baseline("accounts", {"users": res.get("users") or [], "groups": res.get("groups") or []})
            return
        d = diff_accounts(base_row["data"], res)
        active: set[str] = set()
        for u in d["added_users"]:
            self._raise(f"sec:account:user:{u.lower()}", "crit", f"Nova conta criada no servidor: {u}",
                        "Conta não estava presente no baseline de segurança.", active, new)
        for u in d["enabled_users"]:
            self._raise(f"sec:account:enabled:{u.lower()}", "warn", f"Conta reativada no servidor: {u}",
                        "Estava desabilitada no baseline de segurança.", active, new)
        for m in d["added_group_members"]:
            grp, mem = m["group"], m["member"]
            self._raise(f"sec:account:group:{grp.lower()}:{mem.lower()}", "crit",
                        f"Privilégio elevado: {mem} em {grp}",
                        "Membro adicionado a grupo privilegiado fora do baseline.", active, new)
        self._reconcile("sec:account:", active, resolved)

    def _check_sec_auth(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        res = self.api.security_auth_events(1)
        lim = int(self._sec_cfg("LimiteFalhasLogon") or 10)
        failed = int(res.get("failed_logons") or 0)
        summary = res.get("summary") or {}
        active: set[str] = set()
        if failed >= lim:
            top = ", ".join(f"{s['source']} ({s['count']})" for s in (res.get("top_failed_sources") or [])[:3])
            sev = "crit" if failed >= lim * 2 else "warn"
            self._raise("sec:auth:bruteforce", sev, f"Múltiplas falhas de logon (4625): {failed} na última hora",
                        f"Principais origens: {top}" if top else f"Limite configurado: {lim}", active, new)
        if int(summary.get("1102") or 0) > 0:
            self._raise("sec:auth:log_cleared", "crit", "Log de Segurança (Security) foi limpo (ID 1102)!",
                        f"{summary['1102']} ocorrência(s) na última hora.", active, new)
        if int(summary.get("4697") or 0) > 0:
            self._raise("sec:auth:service_install", "crit", "Novo serviço instalado registrado no Security (ID 4697)",
                        f"{summary['4697']} instalação(ões) na última hora.", active, new)
        priv_cnt = sum(int(summary.get(k) or 0) for k in ("4720", "4728", "4732", "4756"))
        if priv_cnt > 0:
            self._raise("sec:auth:priv_change", "crit", "Alteração de conta/grupo privilegiado no Security log",
                        f"{priv_cnt} evento(s) crítico(s) (4720/4728/4732/4756) na última hora.", active, new)
        self._reconcile("sec:auth:", active, resolved)

    def _check_sec_services(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        res = self.api.security_service_anomalies(1)
        active: set[str] = set()
        for sv in (res.get("security_services") or []):
            if sv.get("status") != "Running":
                n = str(sv.get("name") or "?")
                self._raise(f"sec:svc:security:{n.lower()}", "crit", f"Serviço de segurança parado: {n}",
                            f"{sv.get('display') or n} está {sv.get('status')} (início: {sv.get('start_type')}).", active, new)
        for ev in (res.get("unexpected_stops") or [])[:5]:
            sn = str(ev.get("service") or "desconhecido")
            self._raise(f"sec:svc:crash:{sn.lower()}", "warn", f"Parada anômala de serviço: {sn}",
                        f"Evento {ev.get('id')}: {str(ev.get('message') or '')[:180]}", active, new)
        for ev in (res.get("new_services") or [])[:5]:
            sn = str(ev.get("service") or "desconhecido")
            self._raise(f"sec:svc:install:{sn.lower()}", "crit", f"Novo serviço instalado (7045): {sn}",
                        str(ev.get("message") or "")[:180], active, new)
        self._reconcile("sec:svc:", active, resolved)

    def _check_sec_dns(self, new: list[dict], resolved: list[str], ctx: dict) -> None:
        res = self.api.security_dns(1)
        active: set[str] = set()
        for e in (res.get("entries") or []):
            risk = str(e.get("risk") or "ok")
            if risk not in ("crit", "warn"):
                continue
            dom = str(e.get("domain") or "?")
            self._raise(f"sec:dns:{dom.lower()}", risk, f"Domínio DNS suspeito: {dom}",
                        f"{e.get('reason') or 'Suspeito'} (origem: {e.get('source')}, dados: {e.get('data') or '-'})", active, new)
        nx = int(res.get("nxdomain_count") or 0)
        if nx >= 50:
            self._raise("sec:dns:nxdomain", "warn", f"Pico de erros NXDOMAIN no DNS ({nx})",
                        "Muitas consultas a domínios inexistentes na última hora (possível DGA).", active, new)
        self._reconcile("sec:dns:", active, resolved)

    # ---- ciclo ----
    def run_cycle(self) -> dict:
        """Roda todos os checks. Retorna {checked, skipped, new, resolved, errors, ts}."""
        res: dict = {"checked": [], "skipped": [], "new": [], "resolved": [], "errors": [], "ts": now_iso()}
        ctx: dict = {}
        checks: list[tuple[str, Callable]] = [
            ("hosts.test", self._check_hosts), ("services.status", self._check_services),
            ("server.health", self._check_health)]
        if bool(self._sec_cfg("Ativo")):
            sec_checks: list[tuple[str, str, Callable]] = [
                ("VerificarProcessos", "security.processes", self._check_sec_processes),
                ("VerificarShadowCopies", "security.shadows", self._check_sec_shadows),
                ("VerificarRede", "security.network", self._check_sec_network),
                ("VerificarRansomware", "security.ransomware", self._check_sec_ransomware),
                ("VerificarContas", "security.accounts", self._check_sec_accounts),
                ("VerificarAutenticacao", "security.auth_events", self._check_sec_auth),
                ("VerificarServicosAnomalos", "security.service_anomalies", self._check_sec_services),
                ("VerificarDns", "security.dns", self._check_sec_dns),
            ]
            for flag, cname, fn in sec_checks:
                if bool(self._sec_cfg(flag)):
                    checks.append((cname, fn))
        for name, fn in checks:
            try:
                fn(res["new"], res["resolved"], ctx)
                res["checked"].append(name)
            except NeedCredentials as e:
                res["skipped"].append({"check": name,
                                       "reason": f"Sem credencial do escopo '{e.scope}'; verificação pulada."})
            except HubError as e:
                res["errors"].append(f"{name}: {e.message or e.code}")
            except Exception as e:  # isola qualquer falha inesperada
                res["errors"].append(f"{name}: {e}")
        if "server.health" in res["checked"] or "services.status" in res["checked"]:
            try:
                self.store.add_metric({**ctx, "ts": res["ts"]})
            except Exception as e:
                res["errors"].append(f"metricas: {e}")
        self._maybe_purge(res)
        return res

    def _maybe_purge(self, res: dict) -> None:
        now = datetime.now()
        if self._last_purge is None or now - self._last_purge >= timedelta(days=1):
            try:
                self.store.purge()
                self._last_purge = now
            except Exception as e:
                res["errors"].append(f"purge: {e}")
