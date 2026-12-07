"""API de alto nível usada pela UI (chamadas bloqueantes)."""
from __future__ import annotations

from typing import Any

from .backend import Backend, windows_operator
from .credentials import CredentialStore
from .errors import AuthError, BadParams, NeedCredentials

STATION_ACTIONS = ("restart", "shutdown", "message", "gpupdate", "spooler_restart")
MAX_TEXT = 500
MAX_TITLE = 60


class HubApi:
    def __init__(self, store: CredentialStore, backend: Any = None) -> None:
        self.store = store
        self.backend = backend if backend is not None else Backend()

    def _call(self, command: str, params: dict | None = None, scope: str | None = None,
              timeout: float | None = None) -> Any:
        creds: dict = {}
        if scope:
            cred = self.store.get(scope)
            if cred is None:
                raise NeedCredentials(scope)
            creds[scope] = {"user": cred[0], "password": cred[1]}
        try:
            if timeout is not None and isinstance(self.backend, Backend):
                return self.backend.call(command, params or {}, creds, windows_operator(), timeout=timeout)
            return self.backend.call(command, params or {}, creds, windows_operator())
        except AuthError:
            if scope:
                self.store.clear(scope)
            raise

    def test_hosts(self, names: list[str] | None = None) -> list[dict]:
        return self._call("hosts.test", {"names": list(names)} if names else {})

    def server_health(self) -> dict:
        return self._call("server.health", scope="servidor")

    def services_status(self) -> list[dict]:
        return self._call("services.status", scope="servidor")

    def services_action(self, action: str, names: list[str]) -> list[dict]:
        n = max(1, len(names))
        mult = 2 if action == "restart" else 1
        timeout = min(930.0, max(180.0, 95.0 * n * mult + 30.0))
        return self._call("services.action", {"action": action, "names": list(names)}, "servidor", timeout=timeout)

    def logs_query(self, source_index: int, hours: int = 24, max_events: int = 500) -> dict:
        return self._call("logs.query", {"source_index": source_index, "hours": hours,
                                         "max": max_events}, "servidor")

    def wallpaper_apply(self, names: list[str]) -> list[dict]:
        return self._call("wallpaper.apply", {"names": list(names)}, "estacoes")

    def audit_read(self, limit: int = 100) -> list[dict]:
        return self._call("audit.read", {"limit": limit})

    # ---- Fase 2 ----
    @staticmethod
    def _check_ids(session_ids: list[int]) -> list[int]:
        if not isinstance(session_ids, (list, tuple)) or not session_ids:
            raise BadParams("Selecione ao menos uma sessão.")
        if len(session_ids) > 200:
            raise BadParams("Sessões demais em uma única operação (máximo 200).")
        ids: list[int] = []
        for i in session_ids:
            if isinstance(i, bool) or not isinstance(i, int) or i <= 0:
                raise BadParams("ID de sessão inválido (a sessão 0/console não pode ser usada).")
            ids.append(i)
        return list(dict.fromkeys(ids))

    @staticmethod
    def _check_names(names: list[str]) -> list[str]:
        if not isinstance(names, (list, tuple)) or not names:
            raise BadParams("Selecione ao menos uma estação.")
        out = []
        for n in names:
            if not isinstance(n, str) or not n.strip() or len(n) > 100:
                raise BadParams("Nome de estação inválido.")
            out.append(n.strip())
        return list(dict.fromkeys(out))

    def sessions_list(self) -> list[dict]:
        return self._call("sessions.list", scope="servidor")

    def sessions_logoff(self, session_ids: list[int]) -> list[dict]:
        ids = self._check_ids(session_ids)
        return self._call("sessions.logoff", {"session_ids": ids}, "servidor")

    def sessions_message(self, session_ids: list[int], title: str, text: str) -> list[dict]:
        ids = self._check_ids(session_ids)
        title, text = (title or "").strip(), (text or "").strip()
        if not text:
            raise BadParams("Digite a mensagem.")
        if len(text) > MAX_TEXT:
            raise BadParams(f"Mensagem muito longa (máximo {MAX_TEXT} caracteres).")
        if len(title) > MAX_TITLE:
            raise BadParams(f"Título muito longo (máximo {MAX_TITLE} caracteres).")
        return self._call("sessions.message", {"session_ids": ids, "title": title or "Aviso",
                                               "text": text}, "servidor")

    def inventory_collect(self, names: list[str] | None = None) -> list[dict]:
        """Coleta inventário (não grava no store). names=None => todas do config."""
        params = {"names": self._check_names(names)} if names else {}
        return self._call("inventory.collect", params, "estacoes")

    def stations_action(self, names: list[str], action: str, text: str = "",
                        delay_s: int = 30) -> list[dict]:
        if action not in STATION_ACTIONS:
            raise BadParams("Ação inválida. Permitidas: " + ", ".join(STATION_ACTIONS) + ".")
        clean = self._check_names(names)
        text = (text or "").strip()
        if action == "message" and not text:
            raise BadParams("Digite a mensagem.")
        if len(text) > MAX_TEXT:
            raise BadParams(f"Texto muito longo (máximo {MAX_TEXT} caracteres).")
        if isinstance(delay_s, bool) or not isinstance(delay_s, int) or not 0 <= delay_s <= 3600:
            raise BadParams("O atraso deve estar entre 0 e 3600 segundos.")
        return self._call("stations.action", {"names": clean, "action": action, "text": text,
                                              "delay_s": delay_s}, "estacoes")

    # ---- Segurança (Fase 3) ----
    @staticmethod
    def _target_scope(target: str) -> tuple[str, str]:
        t = (target or "servidor").strip()
        if not t or len(t) > 100:
            raise BadParams("Alvo inválido.")
        scope = "servidor" if t.lower() == "servidor" else "estacoes"
        return t, scope

    @staticmethod
    def _check_hours(hours: int, hi: int = 168) -> int:
        if isinstance(hours, bool) or not isinstance(hours, int) or not 1 <= hours <= hi:
            raise BadParams(f"O período em horas deve estar entre 1 e {hi}.")
        return hours

    def security_processes(self, target: str = "servidor", whitelist: list[str] | None = None) -> dict:
        t, scope = self._target_scope(target)
        params: dict[str, Any] = {"target": t}
        if whitelist:
            params["whitelist"] = [str(x).strip() for x in whitelist if str(x).strip()]
        return self._call("security.processes", params, scope)

    def security_process_kill(self, pid: int, target: str = "servidor") -> dict:
        t, scope = self._target_scope(target)
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 4:
            raise BadParams("PID inválido (deve ser um inteiro maior que 4).")
        return self._call("security.process_kill", {"target": t, "pid": pid}, scope)

    def security_shadows(self) -> dict:
        return self._call("security.shadows", scope="servidor")

    def security_network(self, target: str = "servidor") -> dict:
        t, scope = self._target_scope(target)
        return self._call("security.network", {"target": t}, scope)

    def security_ransomware(self, paths: list[str] | None = None, window_min: int = 10) -> dict:
        if isinstance(window_min, bool) or not isinstance(window_min, int) or not 1 <= window_min <= 1440:
            raise BadParams("Janela em minutos deve estar entre 1 e 1440.")
        params: dict[str, Any] = {"window_min": window_min}
        if paths:
            clean = [p.strip() for p in paths if isinstance(p, str) and p.strip()]
            if clean:
                params["paths"] = clean
        return self._call("security.ransomware", params, "servidor")

    def security_accounts(self) -> dict:
        return self._call("security.accounts", scope="servidor")

    def security_auth_events(self, hours: int = 1) -> dict:
        return self._call("security.auth_events", {"hours": self._check_hours(hours)}, "servidor")

    def security_service_anomalies(self, hours: int = 1) -> dict:
        return self._call("security.service_anomalies", {"hours": self._check_hours(hours)}, "servidor")

    def security_dns(self, hours: int = 1) -> dict:
        return self._call("security.dns", {"hours": self._check_hours(hours)}, "servidor")
