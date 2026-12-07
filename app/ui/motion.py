"""Nível de animação do app: full (completo), reduced (reduzido) ou off (desligado).

Ordem de decisão: SAVAGEHUB_NO_ANIM=1 > preferência salva (QSettings 'animacoes') > sessão RDP > completo.
Todos os efeitos consultam level(); a troca em Configurações vale na hora (notifier.changed).
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QObject, QSettings, Signal

FULL, REDUCED, OFF = "full", "reduced", "off"
_PREF_KEY = "animacoes"
_PREF_TO_LEVEL = {"completo": FULL, "reduzido": REDUCED}


class _Notifier(QObject):
    changed = Signal(str)


notifier = _Notifier()
_cached: str | None = None


def decide(env_no_anim: str, pref: str | None, is_rdp: bool) -> str:
    if (env_no_anim or "").strip().lower() in ("1", "true", "yes"):
        return OFF
    if pref in _PREF_TO_LEVEL:
        return _PREF_TO_LEVEL[pref]
    return REDUCED if is_rdp else FULL


def is_rdp() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return ctypes.windll.user32.GetSystemMetrics(0x1000) != 0  # SM_REMOTESESSION
    except Exception:
        return False


def _settings() -> QSettings:
    return QSettings("SavageHub", "CentralTI")


def preference() -> str | None:
    v = _settings().value(_PREF_KEY, None)
    return v if v in _PREF_TO_LEVEL else None


def level() -> str:
    global _cached
    if _cached is None:
        _cached = decide(os.environ.get("SAVAGEHUB_NO_ANIM", ""), preference(), is_rdp())
    return _cached


def set_preference(value: str) -> None:
    global _cached
    if value not in _PREF_TO_LEVEL:
        raise ValueError(f"Preferência de animação inválida: {value!r}")
    _settings().setValue(_PREF_KEY, value)
    _cached = None
    notifier.changed.emit(level())
