"""Stub do hubcli.ps1: fala o protocolo. Uso: stub_backend.py -Command <cmd>."""
import json
import sys
import time

cmd = sys.argv[sys.argv.index("-Command") + 1]
req = json.loads(sys.stdin.buffer.read().decode("utf-8"))


def out(obj):
    sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.flush()


def err(code, msg):
    out({"ok": False, "data": None, "error": {"code": code, "message": msg}})


if cmd == "hang":
    time.sleep(60)
elif cmd == "invalid":
    print("isto nao e json")
elif cmd == "empty":
    pass
elif cmd == "noisy":  # avisos/progresso remotos vazando antes da resposta (bug do services.action)
    print("WARNING: Waiting for service 'X' to start...")
    sys.stdout.write("\x1b[?25l\x1b[1A progresso \x1b[0m\n")
    sys.stdout.flush()
    out({"ok": True, "data": [{"name": "X", "error": None}], "error": None})
elif cmd in ("AUTH", "UNREACHABLE", "REMOTE", "INTERNAL", "BAD_PARAMS", "NO_CREDENTIAL"):
    err(cmd, "falha " + cmd)
elif cmd == "sessions.list":
    out({"ok": True, "error": None, "data": [
        {"id": 2, "user": "ana", "state": "Active", "session_name": "rdp-tcp#1", "idle_min": 0, "logon_time": None}]})
else:  # eco: devolve o que recebeu
    out({"ok": True, "data": {"cmd": cmd, "argv": sys.argv, "req": req}, "error": None})
