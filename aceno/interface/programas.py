from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from .ponte import programa_hospedado

_user32 = ctypes.WinDLL("user32")
_kernel32 = ctypes.WinDLL("kernel32")
_dwmapi = ctypes.WinDLL("dwmapi")
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
_user32.GetWindow.restype = wintypes.HWND
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.EnumWindows.argtypes = [_ENUM, wintypes.LPARAM]
_user32.EnumChildWindows.argtypes = [wintypes.HWND, _ENUM, wintypes.LPARAM]
_dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

_MOLDURA_DE_APPS = "applicationframehost.exe"


def _processo(janela) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(janela, ctypes.byref(pid))
    return pid.value


def _executavel(pid: int) -> str:
    alca = _kernel32.OpenProcess(0x1000, False, pid)
    if not alca:
        return ""
    try:
        nome, tamanho = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = _kernel32.QueryFullProcessImageNameW(alca, 0, nome, ctypes.byref(tamanho))
        return os.path.basename(nome.value).lower() if ok else ""
    finally:
        _kernel32.CloseHandle(alca)


def _oculta(janela) -> bool:
    valor = wintypes.DWORD()
    _dwmapi.DwmGetWindowAttribute(janela, 14, ctypes.byref(valor), 4)
    return bool(valor.value)


def abertos() -> list[tuple[str, str]]:
    achados: dict[str, str] = {}
    meu = os.getpid()

    def ver(janela, _dado):
        if (not _user32.IsWindowVisible(janela) or _user32.GetWindow(janela, 4)
                or _user32.GetWindowLongW(janela, -20) & 0x80 or _oculta(janela)):
            return True
        titulo = ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(janela, titulo, 256)
        pid = _processo(janela)
        if not titulo.value or pid == meu:
            return True
        exe = _executavel(pid)
        if exe == _MOLDURA_DE_APPS:
            exe = _dentro_da_moldura(janela, pid)
        classe = ctypes.create_unicode_buffer(256)
        _user32.GetClassNameW(janela, classe, 256)
        exe = programa_hospedado(exe, classe.value)
        if exe:
            achados.setdefault(exe, titulo.value)
        return True

    _user32.EnumWindows(_ENUM(ver), 0)
    return sorted(achados.items(), key=lambda par: par[1].lower())


def _dentro_da_moldura(janela, pid_da_moldura: int) -> str:
    achado = []

    def ver(filha, _dado):
        pid = _processo(filha)
        if pid != pid_da_moldura:
            achado.append(_executavel(pid))
            return False
        return True

    _user32.EnumChildWindows(janela, _ENUM(ver), 0)
    return achado[0] if achado else ""
