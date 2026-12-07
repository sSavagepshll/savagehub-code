"""Exceções do núcleo."""
from __future__ import annotations


class HubError(Exception):
    """Erro base. `code` identifica a categoria; `message` é legível (pt-BR)."""

    code: str = "INTERNAL"

    def __init__(self, message: str = "", code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class NeedCredentials(HubError):
    """Falta credencial para o escopo; a UI deve pedir a senha e repetir."""

    code = "NO_CREDENTIAL"

    def __init__(self, scope: str, message: str = "") -> None:
        super().__init__(message or f"Credenciais necessárias para '{scope}'.")
        self.scope = scope


class AuthError(HubError):
    code = "AUTH"


class UnreachableError(HubError):
    code = "UNREACHABLE"


class RemoteError(HubError):
    code = "REMOTE"


class BackendError(HubError):
    code = "INTERNAL"


class BadParams(HubError):
    """Parâmetros inválidos detectados antes de chamar o backend."""

    code = "BAD_PARAMS"
