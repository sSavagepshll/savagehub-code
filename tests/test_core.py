import pathlib
import sys
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEventLoop, QThread, QTimer

from app.core.api import HubApi
from app.core.async_runner import AsyncRunner
from app.core.backend import Backend
from app.core.config import hub_root, load_config
from app.core.credentials import CredentialStore
from app.core.errors import (AuthError, BackendError, HubError, NeedCredentials,
                             RemoteError, UnreachableError)

STUB = str(pathlib.Path(__file__).parent / "stub_backend.py")


def stub_cmd(cmd):
    return [sys.executable, STUB, "-Command", cmd]


@pytest.fixture
def backend():
    return Backend(timeout=20, command=stub_cmd)


def test_config_and_root():
    assert (hub_root() / "config" / "hub.json").exists()
    assert "Servidor" in load_config()


def test_parse_success_and_payload(backend):
    data = backend.call("echo", {"a": 1}, {"servidor": {"user": "u", "password": "s3cr€t"}}, "D\\op")
    assert data["cmd"] == "echo"
    assert data["req"] == {"params": {"a": 1},
                           "credentials": {"servidor": {"user": "u", "password": "s3cr€t"}},
                           "operator": "D\\op"}
    assert "s3cr€t" not in " ".join(data["argv"])  # senha nunca em argv


@pytest.mark.parametrize("cmd,exc", [("AUTH", AuthError), ("UNREACHABLE", UnreachableError),
                                     ("REMOTE", RemoteError), ("INTERNAL", BackendError),
                                     ("BAD_PARAMS", BackendError), ("invalid", BackendError),
                                     ("empty", BackendError)])
def test_error_mapping(backend, cmd, exc):
    with pytest.raises(exc) as ei:
        backend.call(cmd)
    assert type(ei.value) is exc
    assert ei.value.message


def test_noise_before_response_is_ignored(backend, monkeypatch):
    logged = []
    monkeypatch.setattr(Backend, "_log_raw", staticmethod(lambda *a: logged.append(a)))
    assert backend.call("noisy") == [{"name": "X", "error": None}]
    assert logged and "Waiting for service" in logged[0][1]  # saída extra fica registrada


def test_error_code_and_message(backend):
    with pytest.raises(AuthError) as ei:
        backend.call("AUTH")
    assert ei.value.code == "AUTH" and ei.value.message == "falha AUTH"


def test_no_credential_from_backend(backend):
    with pytest.raises(NeedCredentials):
        backend.call("NO_CREDENTIAL")


def test_timeout_kills():
    b = Backend(timeout=1, command=stub_cmd)
    t = time.time()
    with pytest.raises(BackendError, match="Tempo esgotado"):
        b.call("hang")
    assert time.time() - t < 15


def test_missing_executable():
    b = Backend(command=lambda c: ["nao-existe-xyz", c])
    with pytest.raises(BackendError):
        b.call("x")


def test_default_command_shape():
    argv = Backend._default_command("hosts.test")
    assert argv[:5] == ["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
    assert argv[5].endswith("hubcli.ps1") and argv[-2:] == ["-Command", "hosts.test"]


class Recorder:
    def __init__(self, result=None, exc=None):
        self.calls, self.result, self.exc = [], result, exc

    def call(self, command, params, credentials, operator):
        self.calls.append((command, params, credentials, operator))
        if self.exc:
            raise self.exc
        return self.result


def test_api_need_credentials_and_scopes():
    store, rec = CredentialStore(), Recorder([])
    api = HubApi(store, rec)
    api.test_hosts()
    api.audit_read(5)
    assert rec.calls[0][2] == {} and rec.calls[1][1] == {"limit": 5}
    for fn in (api.server_health, api.services_status, lambda: api.logs_query(0),
               lambda: api.services_action("start", ["a"])):
        with pytest.raises(NeedCredentials) as ei:
            fn()
        assert ei.value.scope == "servidor"
    with pytest.raises(NeedCredentials) as ei:
        api.wallpaper_apply(["M1"])
    assert ei.value.scope == "estacoes"
    assert len(rec.calls) == 2


def test_api_payload_scope_only():
    store, rec = CredentialStore(), Recorder([])
    store.set("servidor", "adm", "pw")
    store.set("estacoes", "ti", "pw2")
    api = HubApi(store, rec)
    api.services_action("stop", ["A", "B"])
    cmd, params, creds, op = rec.calls[0]
    assert cmd == "services.action" and params == {"action": "stop", "names": ["A", "B"]}
    assert creds == {"servidor": {"user": "adm", "password": "pw"}}
    assert op
    api.logs_query(1, 6, 10)
    assert rec.calls[1][1] == {"source_index": 1, "hours": 6, "max": 10}
    api.wallpaper_apply(["M1"])
    assert list(rec.calls[2][2]) == ["estacoes"]


def test_api_auth_error_clears_only_scope():
    store = CredentialStore()
    store.set("servidor", "adm", "pw")
    store.set("estacoes", "ti", "pw2")
    api = HubApi(store, Recorder(exc=AuthError("x")))
    with pytest.raises(AuthError):
        api.server_health()
    assert not store.has("servidor") and store.has("estacoes")


def test_api_end_to_end_with_stub(backend):
    store = CredentialStore()
    store.set("servidor", "adm", "pw")
    data = HubApi(store, backend).server_health()
    assert data["cmd"] == "server.health"


def test_credentials_store():
    s = CredentialStore(config_loader=lambda: {"Servidor": {"Usuario": "A"}, "UsuarioEstacoes": "ti"})
    assert not s.has("servidor") and s.get("servidor") is None
    s.set("servidor", "u", "SENHA-SECRETA")
    assert s.get("servidor") == ("u", "SENHA-SECRETA")
    assert "SENHA-SECRETA" not in repr(s) and "SENHA-SECRETA" not in str(s)
    assert s.default_user("servidor") == "A" and s.default_user("estacoes") == "ti"
    s.clear()
    assert not s.has("servidor")


# ---- AsyncRunner ----
@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QCoreApplication([])


def run_and_wait(app, runner, fn, *args):
    loop, got = QEventLoop(), {}
    ui = QThread.currentThread()

    def rec(k):
        def cb(v=None):
            got[k] = v
            got[k + "_ui"] = QThread.currentThread() is ui
        return cb

    runner.submit(fn, *args, on_success=rec("ok"), on_error=rec("err"),
                  on_finished=lambda: (got.setdefault("fin", True), loop.quit()))
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    return got


def test_runner_success_in_ui_thread(app):
    got = run_and_wait(app, AsyncRunner(), lambda a, b: a + b, 2, 3)
    assert got["ok"] == 5 and got["ok_ui"] and got["fin"] and "err" not in got


def test_runner_worker_not_ui_thread(app):
    ui = QThread.currentThread()
    got = run_and_wait(app, AsyncRunner(), lambda: QThread.currentThread() is ui)
    assert got["ok"] is False


def test_runner_error_goes_to_on_error(app):
    def boom():
        raise AuthError("nope")
    got = run_and_wait(app, AsyncRunner(), boom)
    assert isinstance(got["err"], AuthError) and got["err_ui"] and got["fin"] and "ok" not in got


def test_runner_callback_exception_does_not_crash(app):
    runner, loop = AsyncRunner(), QEventLoop()
    runner.submit(lambda: 1, on_success=lambda v: 1 / 0, on_finished=loop.quit)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
