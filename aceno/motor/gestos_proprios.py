from __future__ import annotations

import math
from typing import Optional, Sequence

from core.hand_tracker import HandLandmarks

from ..contratos import Config, MaoLida
from .geometria import corrigir, ler, tamanho_da_mao
from .posturas import EXTRAS, Postura, classificar

PROPORCAO = 16 / 9
DIMENSOES = 40
AMOSTRAS_MINIMAS = 5
VETORES = 4
INSTAVEL = 0.12
PARECIDO_DEMAIS = 0.22

_EQUIVALE = {
    Postura.ABERTA: "mover",
    Postura.PINCA: "clique",
    Postura.DOIS: "rolar",
    Postura.PUNHO: "pausa",
    **{postura: gesto for gesto, postura in EXTRAS.items()},
}


def limiar(sensibilidade: int) -> float:
    return 0.085 + 0.0015 * sensibilidade


def vetor(pontos: Sequence[Sequence[float]], lado: str) -> list[float]:
    corrigidos = corrigir(pontos, PROPORCAO)
    tamanho = tamanho_da_mao(corrigidos)
    sinal = -1.0 if lado == "esquerda" else 1.0
    x0, y0, _ = corrigidos[0]
    saida: list[float] = []
    for x, y, _ in corrigidos[1:]:
        saida += [sinal * (x - x0) / tamanho, (y - y0) / tamanho]
    return saida


def distancia_vetores(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)) / (len(a) / 2))


def distancia_modelo(v: Sequence[float], modelo: Sequence[Sequence[float]]) -> float:
    return min((distancia_vetores(v, m) for m in modelo if len(m) == len(v)), default=math.inf)


def _media(vetores: Sequence[Sequence[float]]) -> list[float]:
    return [sum(coluna) / len(vetores) for coluna in zip(*vetores)]


def criar_modelo(amostras: Sequence[MaoLida]) -> list[list[float]]:
    vetores = [vetor(a.pontos, a.lado) for a in amostras if len(a.pontos) == 21]
    if len(vetores) < AMOSTRAS_MINIMAS or any(not math.isfinite(v) for vet in vetores for v in vet):
        raise ValueError("poucas_amostras")
    centro = _media(vetores)
    desvios = [distancia_vetores(v, centro) for v in vetores]
    if sum(desvios) / len(desvios) > INSTAVEL or max(desvios) > 3 * INSTAVEL:
        raise ValueError("instavel")
    n = min(VETORES, len(vetores) // 2)
    corte = [round(i * len(vetores) / n) for i in range(n + 1)]
    return [[round(x, 5) for x in _media(vetores[a:b])] for a, b in zip(corte, corte[1:])]


def _postura_do_modelo(v: Sequence[float]) -> Postura:
    escala = 0.2
    pontos = [(0.5, 0.8, 0.0)]
    pontos += [
        (0.5 + v[i] * escala / PROPORCAO, 0.8 + v[i + 1] * escala, 0.0)
        for i in range(0, len(v), 2)
    ]
    return classificar(ler(HandLandmarks(tuple(pontos), "Right", 1.0), PROPORCAO), extras=EXTRAS)


def _em_uso(config: Config, gesto: str) -> bool:
    if gesto not in EXTRAS:
        return True
    return any(p.gestos[gesto].ligado for p in config.perfis if gesto in p.gestos)


def conflito(modelo: Sequence[Sequence[float]], config: Config) -> Optional[str]:
    for v in modelo:
        if len(v) != DIMENSOES:
            continue
        gesto = _EQUIVALE.get(_postura_do_modelo(v))
        if gesto in ("joia", "quatro_dedos") or gesto is not None and _em_uso(config, gesto):
            return gesto
    for proprio in config.gestos_proprios:
        if any(distancia_modelo(v, proprio.modelo) < PARECIDO_DEMAIS for v in modelo):
            return proprio.id
    return None
