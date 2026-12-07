"""Ponte com o backend PowerShell (hubcli.ps1) via subprocess + JSON."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any, Callable, Sequence

from .config import hub_root
from .errors import (AuthError, BackendError, HubError, NeedCredentials,
                     RemoteError, UnreachableError)

DEFAULT_TIMEOUT = 120.0
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")

_ERRORS: dict[str, type[HubError]] = {
    "AUTH": AuthError,
    "UNREACHABLE": UnreachableError,
    "REMOTE": RemoteError,
}


def windows_operator() -> str:
    """DOMINIO\\usuario do Windows atual."""
    import getpass
    domain = os.environ.get("USERDOMAIN") or os.environ.get("COMPUTERNAME") or ""
    user = os.environ.get("USERNAME") or getpass.getuser()
    return f"{domain}\\{user}" if domain else user


class Backend:
    """Executa comandos do hubcli.ps1. `command` (injetável) recebe o nome do
    comando e devolve o argv a executar."""

    def __init__(self, timeout: float = DEFAULT_TIMEOUT,
                 command: Callable[[str], Sequence[str]] | None = None) -> None:
        self.timeout = timeout
        self._command = command or self._default_command

    @staticmethod
    def _default_command(cmd: str) -> list[str]:
        script = hub_root() / "Backend" / "hubcli.ps1"
        return ["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(script), "-Command", cmd]

    def call(self, command: str, params: dict | None = None,
             credentials: dict | None = None, operator: str | None = None,
             timeout: float | None = None) -> Any:
        """Executa o comando e devolve `data`; levanta HubError em falhas."""
        payload = {"params": params or {}, "credentials": credentials or {},
                   "operator": operator if operator is not None else windows_operator()}
        stdin = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        argv = list(self._command(command))
        eff_timeout = self.timeout if timeout is None else float(timeout)
        kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, **kwargs)
        except OSError as e:
            raise BackendError(f"Não foi possível iniciar o backend (pwsh ausente?): {e}")
        try:
            out, err = proc.communicate(stdin, timeout=eff_timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.communicate(timeout=5)
            except Exception:
                pass
            raise BackendError(f"Tempo esgotado ({eff_timeout:g}s) executando '{command}'.")
        return self._parse(out, err, command)

    @staticmethod
    def _find_response(lines: list[str]) -> dict | None:
        """Linha JSON {ok,...} do hubcli. Procura de baixo para cima: avisos/progresso de
        cmdlets remotos (Start/Stop-Service etc.) podem vazar no stdout antes da resposta."""
        for ln in reversed(lines):
            s = _ANSI.sub("", ln).strip()
            for start in dict.fromkeys((s.find('{"ok"'), s.find("{"))):
                if start < 0:
                    continue
                try:
                    resp = json.loads(s[start:])
                except ValueError:
                    continue
                if isinstance(resp, dict) and "ok" in resp:
                    return resp
        return None

    @staticmethod
    def _log_raw(command: str, text: str, err: bytes) -> None:
        """Guarda a saída bruta em Logs\\backend-raw.log para diagnóstico (nunca derruba o app)."""
        try:
            import datetime
            path = hub_root() / "Logs" / "backend-raw.log"
            path.parent.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().isoformat(timespec="seconds")
            e = err.decode("utf-8", errors="replace").strip()
            with path.open("a", encoding="utf-8") as f:
                f.write(f"--- {stamp} {command}\n[stdout]\n{text[:4000]}\n[stderr]\n{e[:2000]}\n")
        except Exception:
            pass

    @staticmethod
    def _parse(out: bytes, err: bytes, command: str) -> Any:
        text = out.decode("utf-8-sig", errors="replace").strip()
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if not lines:
            detail = err.decode("utf-8", errors="replace").strip()[:300]
            raise BackendError(f"O backend não retornou resposta para '{command}'. {detail}".strip())
        resp = Backend._find_response(lines)
        if resp is None or len(lines) > 1:
            Backend._log_raw(command, text, err)
        if resp is None:
            raise BackendError(f"Resposta inválida do backend para '{command}'. "
                               "Saída registrada em Logs\\backend-raw.log.")
        if resp["ok"]:
            return resp.get("data")
        e = resp.get("error") or {}
        code = str(e.get("code") or "INTERNAL")
        msg = str(e.get("message") or "Erro desconhecido no backend.")
        if code == "NO_CREDENTIAL":
            raise NeedCredentials(str(e.get("scope") or ""), msg)
        cls = _ERRORS.get(code, BackendError)
        raise cls(msg, code=code)
