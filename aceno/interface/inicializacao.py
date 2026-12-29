from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .. import NOME
from .caminhos import CONGELADO, RAIZ

CHAVE = r"Software\Microsoft\Windows\CurrentVersion\Run"
ARGUMENTO = "--bandeja"


def comando() -> str:
    if CONGELADO:
        return subprocess.list2cmdline([sys.executable, ARGUMENTO])
    python = Path(sys.executable)
    sem_console = python.with_name("pythonw.exe")
    return subprocess.list2cmdline([str(sem_console if sem_console.exists() else python), str(RAIZ / "main.py"), ARGUMENTO])


def _registro():
    import winreg
    return winreg


def ligado(registro=None) -> bool:
    reg = registro or _registro()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, CHAVE) as chave:
            return reg.QueryValueEx(chave, NOME)[0] == comando()
    except OSError:
        return False


def definir(sim: bool, registro=None) -> None:
    reg = registro or _registro()
    if sim:
        with reg.CreateKey(reg.HKEY_CURRENT_USER, CHAVE) as chave:
            reg.SetValueEx(chave, NOME, 0, reg.REG_SZ, comando())
        return
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, CHAVE, 0, reg.KEY_SET_VALUE) as chave:
            reg.DeleteValue(chave, NOME)
    except FileNotFoundError:
        pass
