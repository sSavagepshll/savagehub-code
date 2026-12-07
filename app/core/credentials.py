"""Armazenamento de credenciais somente em memória."""
from __future__ import annotations

import threading
from typing import Callable


class CredentialStore:
    """Guarda (usuário, senha) por escopo. Nunca grava em disco nem em log."""

    def __init__(self, config_loader: Callable[[], dict] | None = None) -> None:
        self._data: dict[str, tuple[str, str]] = {}
        self._lock = threading.Lock()
        self._config_loader = config_loader

    def has(self, scope: str) -> bool:
        with self._lock:
            return scope in self._data

    def set(self, scope: str, user: str, password: str) -> None:
        with self._lock:
            self._data[scope] = (user, password)

    def get(self, scope: str) -> tuple[str, str] | None:
        with self._lock:
            return self._data.get(scope)

    def clear(self, scope: str | None = None) -> None:
        with self._lock:
            if scope is None:
                self._data.clear()
            else:
                self._data.pop(scope, None)

    def default_user(self, scope: str) -> str:
        """Usuário padrão do config (Servidor.Usuario / UsuarioEstacoes)."""
        loader = self._config_loader
        if loader is None:
            from .config import load_config
            loader = load_config
        try:
            cfg = loader()
        except (OSError, ValueError):
            return ""
        if scope == "servidor":
            return str(cfg.get("Servidor", {}).get("Usuario", ""))
        if scope == "estacoes":
            return str(cfg.get("UsuarioEstacoes", ""))
        return ""

    def __repr__(self) -> str:
        with self._lock:
            return f"CredentialStore(scopes={sorted(self._data)})"

    __str__ = __repr__
