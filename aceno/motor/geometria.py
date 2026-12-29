from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from core.finger_posture import (
    FINGER_CHAIN_INDEX,
    FINGER_CHAIN_MIDDLE,
    FINGER_CHAIN_PINKY,
    FINGER_CHAIN_RING,
    finger_extension,
    thumb_extension,
)
from core.hand_tracker import HandLandmarks

PULSO, POLEGAR, INDICADOR, MEDIO = 0, 4, 8, 12
DEDOS_LONGOS = (
    FINGER_CHAIN_INDEX, FINGER_CHAIN_MIDDLE, FINGER_CHAIN_RING, FINGER_CHAIN_PINKY,
)

Ponto3 = tuple[float, float, float]


def limitar(valor: float, minimo: float = 0.0, maximo: float = 1.0) -> float:
    return max(minimo, min(maximo, valor))


def faixa(valor: float, inicio: float, fim: float) -> float:
    return limitar((valor - inicio) / (fim - inicio))


def distancia(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def corrigir(pontos: Sequence[Ponto3], proporcao: float) -> tuple[Ponto3, ...]:
    return tuple((x * proporcao, y, z * proporcao) for x, y, z in pontos)


def tamanho_da_mao(pontos: Sequence[Ponto3]) -> float:
    return max(1e-4, distancia(pontos[0], pontos[9]), 1.5 * distancia(pontos[5], pontos[17]))


def _extensao_dedo(pontos: Sequence[Ponto3], cadeia: tuple[int, int, int, int]) -> float:
    base, meio, junta, ponta = (pontos[i] for i in cadeia)
    pulso = pontos[PULSO]
    osso = math.dist(base, meio) + math.dist(meio, junta) + math.dist(junta, ponta)
    if osso <= 1e-9:
        return 0.0
    reto = faixa(math.dist(base, ponta) / osso, 0.60, 0.93)
    alcance = (math.dist(ponta, pulso) - math.dist(meio, pulso)) / max(1e-9, math.dist(base, meio))
    return min(reto, faixa(alcance, 0.0, 0.70))


def _extensao_polegar(pontos: Sequence[Ponto3], tamanho: float) -> float:
    reto = faixa(thumb_extension(pontos), 0.75, 0.95)
    aberto = faixa(distancia(pontos[POLEGAR], pontos[5]) / tamanho, 0.30, 0.65)
    return min(reto, aberto)


def polegar_na_palma(pontos: Sequence[Ponto3]) -> float:
    lx, ly = pontos[17][0] - pontos[5][0], pontos[17][1] - pontos[5][1]
    cx, cy = pontos[9][0] - pontos[0][0], pontos[9][1] - pontos[0][1]
    altura = (pontos[4][0] - pontos[0][0]) * cx + (pontos[4][1] - pontos[0][1]) * cy
    if altura > 1.10 * (cx * cx + cy * cy):
        return -math.inf
    lado = (pontos[4][0] - pontos[5][0]) * lx + (pontos[4][1] - pontos[5][1]) * ly
    return lado / max(1e-9, lx * lx + ly * ly)


@dataclass(frozen=True)
class Leitura:
    mao: HandLandmarks
    pontos: tuple[Ponto3, ...]
    tamanho: float
    dedos: tuple[float, float, float, float, float]
    retidao: tuple[float, float, float, float]
    polegar_indicador: float
    polegar_medio: float

    @property
    def inteira(self) -> bool:
        return all(-0.01 <= c <= 1.01 for p in self.mao.landmarks for c in p[:2])

    @property
    def palma(self) -> tuple[float, float]:
        return self._media((0, 5, 9, 13, 17))

    @property
    def nos_dos_dedos(self) -> tuple[float, float]:
        return self._media((5, 9))

    @property
    def dois_dedos(self) -> tuple[float, float]:
        return self._media((5, 9, 8, 12))

    def _media(self, indices: Sequence[int]) -> tuple[float, float]:
        n = len(indices)
        return (
            sum(self.pontos[i][0] for i in indices) / n,
            sum(self.pontos[i][1] for i in indices) / n,
        )


def ler(mao: HandLandmarks, proporcao: float) -> Leitura:
    pontos = corrigir(mao.landmarks, proporcao)
    tamanho = tamanho_da_mao(pontos)
    longos = [_extensao_dedo(pontos, cadeia) for cadeia in DEDOS_LONGOS]
    return Leitura(
        mao=mao,
        pontos=pontos,
        tamanho=tamanho,
        dedos=(_extensao_polegar(pontos, tamanho), *longos),
        retidao=tuple(finger_extension(pontos, cadeia) for cadeia in DEDOS_LONGOS),
        polegar_indicador=distancia(pontos[POLEGAR], pontos[INDICADOR]) / tamanho,
        polegar_medio=distancia(pontos[POLEGAR], pontos[MEDIO]) / tamanho,
    )
