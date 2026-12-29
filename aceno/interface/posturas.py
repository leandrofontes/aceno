from __future__ import annotations

import math
from typing import Iterable

from ..contratos import GESTOS, MaoLida

XY = tuple[float, float]

CENTRO = (185.0, 240.0)
PULSO = (200.0, 400.0)
PALMA = 162.0

_ESTICADO = {
    0: ((155, 370), (122, 325), (98, 285), (78, 250)),
    1: ((150, 250), (140, 190), (134, 150), (130, 115)),
    2: ((188, 238), (186, 170), (185, 125), (184, 85)),
    3: ((225, 245), (230, 182), (234, 142), (237, 108)),
    4: ((258, 268), (272, 222), (281, 192), (288, 164)),
}
_DOBRADO = {
    0: ((155, 370), (138, 328), (160, 298), (192, 290)),
    1: ((150, 250), (146, 212), (158, 228), (160, 262)),
    2: ((188, 238), (187, 200), (194, 220), (194, 256)),
    3: ((225, 245), (228, 208), (228, 228), (224, 260)),
    4: ((258, 268), (264, 236), (258, 252), (250, 276)),
}
_ESPECIAIS = {
    "clique": {0: ((155, 370), (122, 325), (104, 280), (110, 236)),
               1: ((150, 250), (130, 192), (106, 194), (108, 228))},
    "direito": {0: ((155, 370), (128, 322), (126, 275), (146, 232)),
                2: ((188, 238), (174, 176), (150, 184), (148, 224))},
    "joia": {0: ((155, 370), (124, 305), (110, 232), (104, 158))},
}
_ESTENDIDOS = {g.id: g.dedos for g in GESTOS}
EM_USO = {"clique": (0, 1), "direito": (0, 2), "deslizar_esquerda": (1, 2), "deslizar_direita": (1, 2),
          "rolar": (1, 2), "zoom": (1, 2), "joia": (0,), "tres_dedos": (1, 2, 3),
          "quatro_dedos": (1, 2, 3, 4), "rock": (1, 4)}
_LETRA = {"p": 0, "i": 1, "m": 2, "a": 3, "n": 4}


def postura(gesto: str) -> list[XY]:
    abertos = {_LETRA[letra] for letra in _ESTENDIDOS.get(gesto, "piman")}
    especial = _ESPECIAIS.get(gesto, {})
    pontos: list[XY] = [PULSO]
    for dedo in range(5):
        pontos += especial.get(dedo) or (_ESTICADO if dedo in abertos else _DOBRADO)[dedo]
    return pontos


def extensao(gesto: str) -> tuple[float, ...]:
    abertos = {_LETRA[letra] for letra in _ESTENDIDOS.get(gesto, "piman")}
    em_pinca = set(EM_USO[gesto]) if gesto in ("clique", "direito") else set()
    return tuple(0.6 if d in em_pinca else 1.0 if d in abertos else 0.12 for d in range(5))


def entre(a: Iterable, b: Iterable, t: float) -> list:
    return [tuple(x + (y - x) * t for x, y in zip(p, q)) for p, q in zip(a, b)]


def girar(pontos: Iterable[XY], graus: float) -> list[XY]:
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    px, py = PULSO
    return [(px + (x - px) * c - (y - py) * s, py + (x - px) * s + (y - py) * c) for x, y in pontos]


def mao_lida(pontos: Iterable[XY], dedos: tuple[float, ...], centro: XY, tamanho: float,
             proporcao: float, lado: str = "direita", dominante: bool = True) -> MaoLida:
    escala = tamanho / 320
    sinal = 1 if lado == "direita" else -1
    postos = tuple(
        (centro[0] + sinal * (x - CENTRO[0]) * escala / proporcao, centro[1] + (y - CENTRO[1]) * escala, 0.0)
        for x, y in pontos)
    return MaoLida(postos, lado, tuple(dedos), dominante)


def para_desenho(mao: MaoLida, proporcao: float) -> tuple[list[XY], float, XY]:
    p = [(x * proporcao, y) for x, y, _z in mao.pontos]
    palma = max(math.dist(p[0], p[9]), math.dist(p[5], p[17]) * 1.35, 1e-4)
    cx = (p[0][0] + p[5][0] + p[17][0]) / 3
    cy = (p[0][1] + p[5][1] + p[17][1]) / 3
    ux, uy = (p[9][0] - p[0][0]) / palma, (p[9][1] - p[0][1]) / palma
    cx, cy = cx + ux * palma * 0.4, cy + uy * palma * 0.4
    k = PALMA / palma
    return [((x - cx) * k, (y - cy) * k) for x, y in p], palma, (cx / proporcao, cy)


def ancora(mao: MaoLida) -> XY:
    return tuple(mao.ancora or mao.pontos[9][:2])


def ancora_para_desenho(mao: MaoLida, proporcao: float, palma: float, centro: XY) -> XY:
    (x, y), k = ancora(mao), PALMA / palma
    return (x - centro[0]) * proporcao * k, (y - centro[1]) * k


def do_modelo(modelo: list[list[float]]) -> tuple[list[XY], tuple[float, ...]]:
    v = modelo[0]
    pontos = [(0.0, 0.0)] + [(v[i] * PALMA, v[i + 1] * PALMA) for i in range(0, 40, 2)]
    xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    pontos = [(x - cx, y - cy) for x, y in pontos]
    return pontos, extensao_medida(pontos)


def extensao_medida(pontos: list[XY]) -> tuple[float, ...]:
    saida = []
    for d in range(5):
        dedo = pontos[1 + d * 4:5 + d * 4]
        comprimento = sum(math.dist(a, b) for a, b in zip(dedo, dedo[1:])) or 1.0
        reto = math.dist(dedo[0], dedo[3]) / comprimento
        saida.append(max(0.0, min(1.0, (reto - 0.55) / 0.4)))
    return tuple(saida)
