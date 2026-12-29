from __future__ import annotations

import math

from ..contratos import MaoLida
from .posturas import entre, extensao, girar, mao_lida, postura

PROPORCAO = 16 / 9
TROCA = 0.35
MARCAS = {"clique": (0.7, 1.6), "arrastar": (0.6,), "direito": (0.8,)}
CICLO = {"mover": 3.4, "clique": 2.4, "direito": 1.9, "rolar": 3.2, "deslizar_direita": 2.4,
         "deslizar_esquerda": 2.4, "zoom": 3.2, "pausa": 3.0}


def suave(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def trajeto(gesto: str, t: float) -> tuple[float, float]:
    if gesto in ("mover", "arrastar"):
        return 0.5 + 0.17 * math.sin(t * 1.85), 0.5 + 0.10 * math.sin(t * 3.7)
    if gesto == "rolar":
        return 0.5, 0.5 + 0.15 * math.sin(t * 1.96)
    if gesto.startswith("deslizar"):
        lado = 1 if gesto == "deslizar_direita" else -1
        ida = suave((t - 0.5) / 0.6) - suave((t - 1.35) / 0.5)
        return 0.5 + lado * 0.2 * ida, 0.5
    return 0.5 + 0.012 * math.sin(t * 2), 0.5 + 0.01 * math.cos(t * 1.7)


def maos(gesto: str, t: float, anterior: str = "") -> tuple[MaoLida, ...]:
    nome = "clique" if gesto == "arrastar" else gesto
    alvo, dedos = postura(nome), extensao(nome)
    if nome in ("clique", "direito"):
        marcas = MARCAS[gesto]
        fecho = max(suave(1 - abs(t - m) / 0.4) for m in marcas)
        if gesto == "arrastar" and t > marcas[0]:
            fecho = 1.0
        alvo = entre(postura("mover"), alvo, fecho)
        dedos = _misturar(extensao("mover"), dedos, fecho)
    if anterior:
        antes = "clique" if anterior == "arrastar" else anterior
        k = suave(t / TROCA)
        alvo, dedos = entre(postura(antes), alvo, k), _misturar(extensao(antes), dedos, k)
    pontos = girar(alvo, 4 * math.sin(t * 1.3))
    if gesto == "zoom":
        afastar = 0.16 + 0.09 * math.sin((t - 0.8) * 1.96)
        return (mao_lida(pontos, dedos, (0.5 + afastar, 0.5), 0.5, PROPORCAO),
                mao_lida(pontos, dedos, (0.5 - afastar, 0.5), 0.5, PROPORCAO, "esquerda", False))
    return (mao_lida(pontos, dedos, trajeto(gesto, t), 0.62, PROPORCAO),)


def exemplo(gesto: str, tempo: float) -> tuple[MaoLida, ...]:
    ciclo = CICLO.get(gesto, 2 * math.pi / 1.3)
    t = tempo % ciclo
    if gesto == "pausa":
        fecho = suave((t - 0.5) / 0.4) - suave((t - 2.4) / 0.4)
        pontos = girar(entre(postura("mover"), postura("pausa"), fecho), 3 * math.sin(tempo * 1.3))
        return (mao_lida(pontos, _misturar(extensao("mover"), extensao("pausa"), fecho), (0.5, 0.5), 0.62, PROPORCAO),)
    if gesto in ("rolar", "zoom", "mover"):
        t = tempo
    return maos(gesto, t)


def _misturar(a, b, t: float) -> tuple[float, ...]:
    return tuple(x + (y - x) * t for x, y in zip(a, b))
