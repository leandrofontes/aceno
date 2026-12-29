from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

from PySide6.QtCore import QObject, Qt, Signal

NOME = "Aceno-instancia-unica"
_JA_EXISTE = 183
_PARA_SEMPRE = 0xFFFFFFFF

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.SetEvent.argtypes = [wintypes.HANDLE]
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class Instancia(QObject):
    _chamou = Signal()

    def __init__(self, nome: str = NOME):
        super().__init__()
        self._evento = _kernel32.CreateEventW(None, False, False, nome)
        self.primeira = ctypes.get_last_error() != _JA_EXISTE
        self._fio: threading.Thread | None = None
        self._fim = False

    def chamar_a_primeira(self) -> None:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        _kernel32.SetEvent(self._evento)

    def ao_ser_chamada(self, acao) -> None:
        self._chamou.connect(acao, Qt.QueuedConnection)
        self._fio = threading.Thread(target=self._esperar, name="AcenoInstancia", daemon=True)
        self._fio.start()

    def _esperar(self) -> None:
        while _kernel32.WaitForSingleObject(self._evento, _PARA_SEMPRE) == 0 and not self._fim:
            self._chamou.emit()

    def liberar(self) -> None:
        if self._fio:
            self._fim = True
            _kernel32.SetEvent(self._evento)
            self._fio.join(1.0)
            self._fio = None
        if self._evento:
            _kernel32.CloseHandle(self._evento)
            self._evento = None
