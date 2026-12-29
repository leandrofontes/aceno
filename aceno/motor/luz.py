from __future__ import annotations

from typing import Any

ESCURO = 85.0
CLARO = 100.0
INTERVALO = 0.5
FIRMEZA = 3.0


class MedidorDeLuz:
    def __init__(self) -> None:
        self.pouca = False
        self._proxima = 0.0
        self._desde: float | None = None

    def medir(self, imagem: Any, agora: float) -> bool:
        if agora < self._proxima:
            return self.pouca
        self._proxima = agora + INTERVALO
        brilho = float(imagem[::16, ::16].mean())
        mudou = brilho > CLARO if self.pouca else brilho < ESCURO
        if not mudou:
            self._desde = None
        elif self._desde is None:
            self._desde = agora
        elif agora - self._desde >= FIRMEZA:
            self.pouca, self._desde = not self.pouca, None
        return self.pouca
