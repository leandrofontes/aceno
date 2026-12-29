from __future__ import annotations

import ctypes
import logging
import sys
import uuid
from ctypes import POINTER, byref, c_long, c_ulong, c_void_p

logger = logging.getLogger(__name__)

_ENUMERADOR = "62BE5D10-60EB-11d0-BD3B-00A0C911CE86"
_I_ENUMERADOR = "29840822-5B84-11D0-BD3B-00A0C911CE86"
_CATEGORIA_VIDEO = "860BB310-5D01-11d0-BD3B-00A0C911CE86"
_I_PROPRIEDADES = "55272A00-42CB-11CE-8135-00AA004BB851"
_VT_BSTR = 8


class _Guid(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


class _Variant(ctypes.Structure):
    _fields_ = [("tipo", ctypes.c_ushort), ("reservado", ctypes.c_ushort * 3),
                ("valor", c_void_p), ("resto", c_void_p)]


def _guid(texto: str) -> _Guid:
    return _Guid((ctypes.c_ubyte * 16)(*uuid.UUID(texto).bytes_le))


def _chamar(objeto: c_void_p, posicao: int, tipos: tuple, *argumentos) -> int:
    tabela = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
    metodo = ctypes.WINFUNCTYPE(c_long, c_void_p, *tipos)(tabela[posicao])
    return metodo(objeto, *argumentos)


def _soltar(objeto: c_void_p) -> None:
    if objeto:
        _chamar(objeto, 2, ())


def _nome(moniker: c_void_p, oleaut) -> str:
    propriedades, interface = c_void_p(), _guid(_I_PROPRIEDADES)
    if _chamar(moniker, 9, (c_void_p, c_void_p, c_void_p, c_void_p), None, None,
               ctypes.addressof(interface), ctypes.addressof(propriedades)) != 0:
        return ""
    try:
        valor = _Variant()
        lido = _chamar(propriedades, 3, (ctypes.c_wchar_p, c_void_p, c_void_p),
                       "FriendlyName", ctypes.addressof(valor), None)
        texto = ctypes.wstring_at(valor.valor) if lido == 0 and valor.tipo == _VT_BSTR and valor.valor else ""
        oleaut.VariantClear(byref(valor))
        return texto
    finally:
        _soltar(propriedades)


def _enumerar() -> list[str]:
    ole, oleaut = ctypes.WinDLL("ole32"), ctypes.WinDLL("oleaut32")
    iniciou = ole.CoInitializeEx(None, 0) in (0, 1)
    nomes: list[str] = []
    enumerador, classes, moniker = c_void_p(), c_void_p(), c_void_p()
    try:
        if ole.CoCreateInstance(byref(_guid(_ENUMERADOR)), None, 1,
                                byref(_guid(_I_ENUMERADOR)), byref(enumerador)) != 0:
            raise OSError("enumerador de dispositivos indisponível")
        categoria = _guid(_CATEGORIA_VIDEO)
        if _chamar(enumerador, 3, (c_void_p, c_void_p, c_ulong),
                   ctypes.addressof(categoria), ctypes.addressof(classes), 0) != 0:
            return []
        while _chamar(classes, 3, (c_ulong, c_void_p, c_void_p),
                      1, ctypes.addressof(moniker), None) == 0:
            nomes.append(_nome(moniker, oleaut))
            _soltar(moniker)
        return nomes
    finally:
        _soltar(classes)
        _soltar(enumerador)
        if iniciou:
            ole.CoUninitialize()


def listar() -> list[tuple[int, str]]:
    if sys.platform != "win32":
        return []
    try:
        nomes = _enumerar()
    except Exception as erro:
        logger.warning("Não foi possível listar as câmeras: %s", erro)
        return []
    return [(i, nome or f"Câmera {i + 1}") for i, nome in enumerate(nomes)]
