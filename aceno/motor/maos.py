from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from core.hand_arbiter import LEFT, RIGHT, HandArbiter
from core.hand_tracker import HandLandmarks, palm_point

ESQUECER = 0.25
ESQUECER_PRESA = 0.45
ASSUMIR = 0.15
PESO_VOTO = 0.2


@dataclass
class _Canal:
    voto: float = 0.0
    visto: float = -math.inf
    mao: Optional[HandLandmarks] = None
    pronta_desde: Optional[float] = None


class SeletorMaos:
    def __init__(self, dominante: str = "direita") -> None:
        self.dominante = dominante
        self._arbitro = HandArbiter()
        self._canais = {LEFT: _Canal(), RIGHT: _Canal()}
        self.principal: Optional[str] = None

    def reiniciar(self) -> None:
        self.__init__(self.dominante)

    def associar(self, maos: Sequence[HandLandmarks], agora: float) -> dict[str, HandLandmarks]:
        divisao = self._arbitro.assign(maos, agora)
        for nome, mao in ((LEFT, divisao.left), (RIGHT, divisao.right)):
            canal = self._canais[nome]
            canal.mao = mao
            if mao is None:
                if agora - canal.visto > ESQUECER:
                    canal.voto = 0.0
                    canal.pronta_desde = None
                continue
            canal.visto = agora
            rotulo = -1.0 if mao.handedness.lower().startswith("l") else 1.0
            canal.voto = rotulo if canal.voto == 0.0 else canal.voto + PESO_VOTO * (rotulo - canal.voto)
        return {nome: c.mao for nome, c in self._canais.items() if c.mao is not None}

    def lado(self, nome: str) -> str:
        canal = self._canais[nome]
        outro = self._canais[LEFT if nome == RIGHT else RIGHT]
        if canal.mao is not None and outro.mao is not None and (canal.voto > 0) == (outro.voto > 0):
            esquerda = palm_point(canal.mao)[0] < palm_point(outro.mao)[0]
            return "esquerda" if esquerda else "direita"
        return "direita" if canal.voto >= 0 else "esquerda"

    def escolher(self, prontas: Mapping[str, bool], presa: bool, agora: float) -> Optional[str]:
        for nome, canal in self._canais.items():
            if canal.mao is None or not prontas.get(nome, False):
                canal.pronta_desde = None
            elif canal.pronta_desde is None:
                canal.pronta_desde = agora

        atual = self.principal
        if atual is not None:
            prazo = ESQUECER_PRESA if presa else ESQUECER
            if agora - self._canais[atual].visto > prazo:
                atual = None
        visiveis = [n for n, c in self._canais.items() if c.mao is not None]
        if atual is None and visiveis:
            atual = next((n for n in visiveis if self.lado(n) == self.dominante), visiveis[0])
        elif atual is not None and not presa and self.lado(atual) != self.dominante:
            outro = LEFT if atual == RIGHT else RIGHT
            desde = self._canais[outro].pronta_desde
            if desde is not None and agora - desde >= ASSUMIR - 1e-6 and self.lado(outro) == self.dominante:
                atual = outro
        self.principal = atual
        return atual
