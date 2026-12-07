"""Lógica pura da abertura: linhas do terminal e regra de término (sem widgets, testável)."""
from __future__ import annotations

from dataclasses import dataclass

MIN_S, TARGET_S, MAX_S = 3.5, 4.0, 8.0
_TAG = {"OK": "[ OK ]", "WARN": "[WARN]", "FAIL": "[FAIL]", "PEND": "[....]"}


@dataclass
class BootLine:
    text: str
    status: str  # OK | WARN | FAIL | PEND


def _yn(ok: bool) -> str:
    return "ok" if ok else "falhou"


def build_lines(server: str, hosts: list[dict] | None, error: str | None, has_cred: bool) -> list[BootLine]:
    lines = [BootLine("loading config/hub.json", "OK")]
    target = f"target: {server} (ERP)"
    if error:
        msg = str(error)[:40]
        lines += [BootLine(f"{target} - {msg}", "FAIL"), BootLine(f"scanning workstations - {msg}", "FAIL")]
    elif hosts is None:
        lines += [BootLine(f"{target} - verificação em andamento", "PEND"),
                  BootLine("scanning workstations - verificação em andamento", "PEND")]
    else:
        key = server.lower()
        srv = next((h for h in hosts if str(h.get("name", "")).lower() == key), None)
        if srv is None:
            lines.append(BootLine(f"{target} - sem resposta", "FAIL"))
        else:
            ok = bool(srv.get("ping")) and bool(srv.get("winrm"))
            lines.append(BootLine(f"{target}  ping {_yn(srv.get('ping'))}  winrm {_yn(srv.get('winrm'))}",
                                  "OK" if ok else "FAIL"))
        st = [h for h in hosts if str(h.get("name", "")).lower() != key]
        on = sum(1 for h in st if h.get("ping") and h.get("winrm"))
        lines.append(BootLine(f"scanning workstations  {on}/{len(st)} online", "OK" if on == len(st) else "WARN"))
    lines.append(BootLine("credential vault" + ("" if has_cred else " - pendente"), "OK" if has_cred else "PEND"))
    return lines


def should_finish(elapsed_s: float, hosts_done: bool) -> bool:
    return elapsed_s >= MAX_S or (elapsed_s >= MIN_S and hosts_done)


def format_line(line: BootLine, width: int = 44) -> str:
    text = line.text if len(line.text) < width - 1 else line.text[: width - 2]
    return f"{text} {'.' * (width - len(text) - 1)} {_TAG.get(line.status, '[????]')}"
