from __future__ import annotations

import math
from typing import Sequence

LARGURA_MINIMA, ALTURA_MINIMA = 0.20, 0.15
SOBRA = 0.03


def _limites(valores: list[float], minimo: float) -> tuple[float, float]:
    valores.sort()
    corte = int(len(valores) * 0.03)
    inicio, fim = valores[corte], valores[-1 - corte]
    if fim - inicio < minimo:
        raise ValueError("movimento_pequeno")
    folga = (fim - inicio) * SOBRA
    return round(max(0.0, inicio + folga), 4), round(min(1.0, fim - folga), 4)


def calcular_area(pontos: Sequence[Sequence[float]]) -> tuple[float, float, float, float]:
    validos = [p for p in pontos if math.isfinite(p[0]) and math.isfinite(p[1])]
    if len(validos) < 2:
        raise ValueError("movimento_pequeno")
    esquerda, direita = _limites([min(1.0, max(0.0, p[0])) for p in validos], LARGURA_MINIMA)
    topo, base = _limites([min(1.0, max(0.0, p[1])) for p in validos], ALTURA_MINIMA)
    return esquerda, topo, direita, base
