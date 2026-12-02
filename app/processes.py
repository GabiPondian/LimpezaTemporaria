# -*- coding: utf-8 -*-
"""
Utilidades de privilégio e de ambiente do Windows.

Este aplicativo NÃO encerra programas: ele apenas consulta permissões e, quando
o usuário autoriza, reabre a si mesmo elevado para alcançar %WINDIR%\\Temp.
"""

from __future__ import annotations

import ctypes
import os
import sys


def eh_administrador() -> bool:
    """Informa se o processo atual está elevado."""
    if not sys.platform.startswith("win"):
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def reiniciar_como_administrador() -> bool:
    """
    Reabre o programa elevado (UAC). O processo atual é encerrado pelo chamador.

    Retorna False quando o usuário recusa a elevação.
    """
    if not sys.platform.startswith("win"):
        return False
    try:
        if getattr(sys, "frozen", False):
            executavel = sys.executable
            parametros = ""
        else:
            executavel = sys.executable
            parametros = f'"{os.path.abspath(sys.argv[0])}"'
        resultado = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", executavel, parametros, os.getcwd(), 1
        )
        return int(resultado) > 32
    except (AttributeError, OSError, ValueError):
        return False


def espaco_livre(disco: str) -> int:
    """Espaço livre, em bytes, na unidade informada (ex.: 'C:')."""
    try:
        uso = os.statvfs(disco + os.sep) if hasattr(os, "statvfs") else None
        if uso is not None:
            return uso.f_bavail * uso.f_frsize
    except OSError:
        pass
    try:
        import shutil

        return shutil.disk_usage(disco + os.sep).free
    except OSError:
        return 0
