"""Leitura de config/hub.json."""
from __future__ import annotations

import json
import os
import shutil
import sys
import pathlib


def hub_root() -> pathlib.Path:
    """Raiz do projeto (pasta que contém Backend/, config/, Modules/).

    No .exe (PyInstaller) sobe a partir do executável até achar config/hub.json
    (layout padrão: <raiz>/bin/SavageHub/SavageHub.exe)."""
    if getattr(sys, "frozen", False):
        here = pathlib.Path(sys.executable).resolve().parent
        for cand in (here, *here.parents):
            if (cand / "config" / "hub.json").exists():
                return cand
        return here.parent
    return pathlib.Path(__file__).resolve().parents[2]


def load_config() -> dict:
    """Lê e devolve config/hub.json."""
    path = hub_root() / "config" / "hub.json"
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


_ALERT_RULES: dict[str, tuple[type | tuple, float, float]] = {
    "IntervaloMinutos": (int, 1, 1440),
    "DiscoPctAviso": ((int, float), 1, 100),
    "DiscoPctCritico": ((int, float), 1, 100),
    "CpuPct": ((int, float), 1, 100),
    "MemPct": ((int, float), 1, 100),
    "CiclosParaAlertarCpuMem": (int, 1, 100),
}
_ALERT_BOOLS = ("AlertarEstacoesOffline", "Notificar")
_SEC_BOOLS = (
    "Ativo", "VerificarProcessos", "VerificarShadowCopies", "VerificarRede",
    "VerificarRansomware", "VerificarContas", "VerificarAutenticacao",
    "VerificarServicosAnomalos", "VerificarDns",
)
_SEC_INTS: dict[str, tuple[int, int]] = {
    "LimiteFalhasLogon": (1, 10000),
    "LimiteRenamesRansomware": (1, 100000),
}
_SEC_LISTS = ("PastasRansomware", "ProcessosWhitelist")


def _is_num(v: object, kind: type | tuple) -> bool:
    return isinstance(v, kind) and not isinstance(v, bool)


def _validate_alertas(cur: dict, patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise ValueError("'Alertas' deve ser um objeto.")
    new = dict(cur)
    for k, v in patch.items():
        if k in _ALERT_RULES:
            kind, lo, hi = _ALERT_RULES[k]
            if not _is_num(v, kind):
                raise ValueError(f"Alertas.{k}: valor numérico inválido.")
            if not lo <= v <= hi:
                raise ValueError(f"Alertas.{k}: deve estar entre {lo} e {hi}.")
        elif k in _ALERT_BOOLS:
            if not isinstance(v, bool):
                raise ValueError(f"Alertas.{k}: deve ser verdadeiro ou falso.")
        else:
            raise ValueError(f"Alertas.{k}: campo desconhecido.")
        new[k] = v
    a, c = new.get("DiscoPctAviso"), new.get("DiscoPctCritico")
    if a is not None and c is not None and a >= c:
        raise ValueError("Alertas: DiscoPctAviso deve ser menor que DiscoPctCritico.")
    return new


def _validate_seguranca(cur: dict, patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise ValueError("'Seguranca' deve ser um objeto.")
    new = dict(cur)
    for k, v in patch.items():
        if k in _SEC_BOOLS:
            if not isinstance(v, bool):
                raise ValueError(f"Seguranca.{k}: deve ser verdadeiro ou falso.")
            new[k] = v
        elif k in _SEC_INTS:
            lo, hi = _SEC_INTS[k]
            if not _is_num(v, int):
                raise ValueError(f"Seguranca.{k}: valor numérico inválido.")
            if not lo <= v <= hi:
                raise ValueError(f"Seguranca.{k}: deve estar entre {lo} e {hi}.")
            new[k] = v
        elif k in _SEC_LISTS:
            if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
                raise ValueError(f"Seguranca.{k}: deve ser uma lista de textos.")
            new[k] = [x.strip() for x in v if x.strip()]
        else:
            raise ValueError(f"Seguranca.{k}: campo desconhecido.")
    return new


def save_config_sections(patch: dict, path: str | pathlib.Path | None = None) -> None:
    """Mescla 'Alertas' e/ou 'Seguranca' em hub.json (cria .bak antes). ValueError em pt-BR se inválido.

    `path` permite injetar outro arquivo (testes); padrão config/hub.json.
    """
    if not isinstance(patch, dict) or not patch:
        raise ValueError("Nada para salvar.")
    bad = set(patch) - {"Alertas", "Seguranca"}
    if bad:
        raise ValueError(f"Seção não permitida: {sorted(bad)[0]}.")
    target = pathlib.Path(path) if path else hub_root() / "config" / "hub.json"
    with open(target, encoding="utf-8-sig") as f:
        cfg = json.load(f)
    if "Alertas" in patch:
        cfg["Alertas"] = _validate_alertas(cfg.get("Alertas") or {}, patch["Alertas"])
    if "Seguranca" in patch:
        cfg["Seguranca"] = _validate_seguranca(cfg.get("Seguranca") or {}, patch["Seguranca"])
    text = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    shutil.copyfile(target, target.with_name(target.name + ".bak"))
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, target)
