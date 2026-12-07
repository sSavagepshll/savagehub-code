"""Fallbacks usados SOMENTE se os módulos reais de app.core ainda não existirem."""
from __future__ import annotations

import json
import pathlib
import types

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

try:
    from app.core import errors  # type: ignore
except Exception:  # pragma: no cover
    class HubError(Exception):
        code = "INTERNAL"

        def __init__(self, message="", code=None):
            super().__init__(message)
            self.message = message
            if code:
                self.code = code

    class NeedCredentials(HubError):
        code = "NO_CREDENTIAL"

        def __init__(self, scope):
            super().__init__(f"Credenciais necessárias ({scope}).")
            self.scope = scope

    class AuthError(HubError):
        code = "AUTH"

    class UnreachableError(HubError):
        code = "UNREACHABLE"

    class RemoteError(HubError):
        code = "REMOTE"

    class BackendError(HubError):
        code = "INTERNAL"

    errors = types.SimpleNamespace(
        HubError=HubError, NeedCredentials=NeedCredentials, AuthError=AuthError,
        UnreachableError=UnreachableError, RemoteError=RemoteError, BackendError=BackendError)

try:
    from app.core.async_runner import AsyncRunner  # type: ignore
except Exception:
    class _Sig(QObject):
        ok = Signal(object)
        err = Signal(object)
        fin = Signal()

    class _Job(QRunnable):
        def __init__(self, fn, args, sig):
            super().__init__()
            self.fn, self.args, self.sig = fn, args, sig

        def run(self):
            try:
                self.sig.ok.emit(self.fn(*self.args))
            except BaseException as e:  # noqa
                self.sig.err.emit(e)
            finally:
                self.sig.fin.emit()

    class AsyncRunner(QObject):  # type: ignore
        def __init__(self, parent=None):
            super().__init__(parent)
            self._pool = QThreadPool.globalInstance()
            self._live = set()

        def submit(self, fn, *args, on_success=None, on_error=None, on_finished=None):
            sig = _Sig()
            self._live.add(sig)
            if on_success:
                sig.ok.connect(on_success)
            if on_error:
                sig.err.connect(on_error)

            def done():
                if on_finished:
                    on_finished()
                self._live.discard(sig)
            sig.fin.connect(done)
            self._pool.start(_Job(fn, args, sig))


try:
    from app.core.credentials import CredentialStore  # type: ignore
except Exception:
    class CredentialStore:  # type: ignore
        def __init__(self, config_loader=None):
            self._d = {}
            self._loader = config_loader

        def has(self, scope):
            return scope in self._d

        def set(self, scope, user, password):
            self._d[scope] = (user, password)

        def get(self, scope):
            return self._d.get(scope)

        def clear(self, scope=None):
            if scope is None:
                self._d.clear()
            else:
                self._d.pop(scope, None)

        def default_user(self, scope):
            self._cfg = self._loader() if self._loader else load_config()
            if scope == "servidor":
                return self._cfg.get("Servidor", {}).get("Usuario", "Administrator")
            return self._cfg.get("UsuarioEstacoes", "")


def load_config() -> dict:
    try:
        from app.core.config import load_config as real  # type: ignore
        return real()
    except Exception:
        root = pathlib.Path(__file__).resolve().parents[2]
        return json.loads((root / "config" / "hub.json").read_text(encoding="utf-8-sig"))


try:
    from app.core.store import Store  # type: ignore
except Exception:
    from app.dev.fallbacks_f2 import Store  # noqa
try:
    from app.core.alerts import AlertEngine  # type: ignore
except Exception:
    from app.dev.fallbacks_f2 import AlertEngine  # noqa


def save_config_sections(patch: dict) -> None:
    from app.core.config import save_config_sections as real  # type: ignore
    real(patch)
