"""Icone oficial do app (app/assets/savagehub.ico), compativel com PyInstaller."""
from __future__ import annotations

import pathlib
import sys

from PySide6.QtGui import QIcon

_cache: QIcon | None = None


def icon_path() -> pathlib.Path:
    base = getattr(sys, "_MEIPASS", None)
    root = pathlib.Path(base) / "app" if base else pathlib.Path(__file__).resolve().parents[1]
    return root / "assets" / "savagehub.ico"


def app_icon() -> QIcon:
    global _cache
    if _cache is None:
        _cache = QIcon(str(icon_path()))
    return _cache
