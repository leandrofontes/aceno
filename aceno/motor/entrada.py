from __future__ import annotations

import ctypes
import ntpath
import os
import sys
from typing import Protocol, Sequence

_TECLADO, _MOUSE = 1, 0
_SOLTAR, _ESTENDIDA = 0x0002, 0x0001
_RODA = 0x0800
_ESTENDIDAS = frozenset({
    *range(0x21, 0x29), 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x6F, 0xA3, 0xA5, *range(0xA6, 0xB8),
})
_SHIFT, _CTRL, _ALT = 0x10, 0x11, 0x12
CTRL = _CTRL


class Saida(Protocol):
    def codigos(self, teclas: Sequence[str]) -> list[int]: ...
    def tecla(self, codigo: int, baixo: bool) -> None: ...
    def roda(self, unidades: int) -> None: ...
    def abrir(self, destino: str) -> None: ...


class _Teclado(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("extra", ctypes.c_size_t)]


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("data", ctypes.c_long),
                ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("extra", ctypes.c_size_t)]


class _Uniao(ctypes.Union):
    _fields_ = [("mi", _Mouse), ("ki", _Teclado)]


class _Entrada(ctypes.Structure):
    _fields_ = [("tipo", ctypes.c_ulong), ("u", _Uniao)]


def enviar(entrada: _Entrada) -> None:
    ctypes.windll.user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_Entrada))


def abrir_com_sistema(destino: str) -> None:
    if destino.lower().startswith(("http://", "https://")):
        os.startfile(destino)
        return
    if not ntpath.isabs(destino) or not os.path.exists(destino):
        raise FileNotFoundError(destino)
    os.startfile(destino, "open", "", ntpath.dirname(destino) or None)


def tempo_duplo_clique() -> float:
    if sys.platform != "win32":
        return 0.5
    return ctypes.windll.user32.GetDoubleClickTime() / 1000.0


class SaidaWindows:
    def codigos(self, teclas: Sequence[str]) -> list[int]:
        from pyautogui._pyautogui_win import keyboardMapping

        saida: list[int] = []
        for nome in teclas:
            codigo = keyboardMapping.get(nome)
            if codigo is None or codigo < 0:
                raise ValueError(f"tecla sem equivalente neste teclado: {nome}")
            extras = codigo >> 8
            for bit, modificadora in ((1, _SHIFT), (2, _CTRL), (4, _ALT)):
                if extras & bit and modificadora not in saida:
                    saida.append(modificadora)
            if codigo & 0xFF not in saida:
                saida.append(codigo & 0xFF)
        return saida

    def tecla(self, codigo: int, baixo: bool) -> None:
        flags = (0 if baixo else _SOLTAR) | (_ESTENDIDA if codigo in _ESTENDIDAS else 0)
        scan = ctypes.windll.user32.MapVirtualKeyW(codigo, 0)
        enviar(_Entrada(_TECLADO, _Uniao(ki=_Teclado(codigo, scan, flags, 0, 0))))

    def roda(self, unidades: int) -> None:
        enviar(_Entrada(_MOUSE, _Uniao(mi=_Mouse(0, 0, unidades, _RODA, 0, 0))))

    def abrir(self, destino: str) -> None:
        abrir_com_sistema(destino)
