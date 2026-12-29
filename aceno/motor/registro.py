from __future__ import annotations

import logging
import os
import re
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from .armazenamento import caminho_padrao

TAMANHO = 500_000
_NIVEIS = {
    "aceno": logging.INFO,
    "core": logging.WARNING,
    "core.camera": logging.INFO,
}
_CAMINHO = re.compile(r"(?:\b[A-Za-z]:[\\/]|\\\\|\b[a-z][a-z0-9+.-]+://|%\w+%[\\/]).*", re.IGNORECASE)

_ativo: Optional[RotatingFileHandler] = None


class _Discreto(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")
        nomes = {os.environ.get("USERNAME", ""), Path.home().name}
        nomes = sorted((n for n in nomes if len(n) > 1), key=len, reverse=True)
        self._nomes = re.compile("|".join(map(re.escape, nomes)), re.IGNORECASE) if nomes else None

    def _limpar(self, texto: str) -> str:
        texto = _CAMINHO.sub("<caminho>", texto)
        return self._nomes.sub("<usuario>", texto) if self._nomes else texto

    def format(self, registro: logging.LogRecord) -> str:
        linhas = [self.formatTime(registro), registro.levelname, f"{registro.name}:",
                  self._limpar(registro.getMessage())]
        texto = " ".join(linhas)
        if registro.exc_info and registro.exc_info[0] is not None:
            tipo, _, rastro = registro.exc_info
            texto += f"\n  {tipo.__name__}"
            for quadro in traceback.extract_tb(rastro):
                arquivo = re.split(r"[\\/]", quadro.filename)[-1]
                texto += f"\n    {arquivo}:{quadro.lineno} {quadro.name}"
        return texto


def configurar() -> None:
    global _ativo
    if _ativo is not None:
        return
    arquivo = caminho_padrao().with_name("aceno.log")
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        destino = RotatingFileHandler(arquivo, maxBytes=TAMANHO, backupCount=1, encoding="utf-8",
                                      errors="replace")
    except OSError:
        return
    destino.setFormatter(_Discreto())
    for nome, nivel in _NIVEIS.items():
        logging.getLogger(nome).setLevel(nivel)
    for nome in ("aceno", "core"):
        logging.getLogger(nome).addHandler(destino)
    _ativo = destino


def encerrar() -> None:
    global _ativo
    if _ativo is None:
        return
    for nome in ("aceno", "core"):
        logging.getLogger(nome).removeHandler(_ativo)
    for nome in _NIVEIS:
        logging.getLogger(nome).setLevel(logging.NOTSET)
    _ativo.close()
    _ativo = None
