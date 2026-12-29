from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Sequence, Tuple

from core.hand_tracker import HandLandmarks

HAND_SIZE = 0.22

NOISE_POINT = 0.0015
NOISE_COMMON = 0.0008

OPEN_HAND: Tuple[Tuple[float, float], ...] = (
    (0.00, 0.00),
    (-0.25, -0.15), (-0.45, -0.30), (-0.60, -0.45), (-0.72, -0.58),
    (-0.22, -0.95), (-0.25, -1.35), (-0.27, -1.60), (-0.28, -1.82),
    (0.00, -1.00), (0.00, -1.45), (0.00, -1.72), (0.00, -1.95),
    (0.20, -0.95), (0.23, -1.35), (0.25, -1.60), (0.27, -1.80),
    (0.38, -0.85), (0.45, -1.15), (0.50, -1.35), (0.53, -1.52),
)
PINCH_TARGET: Dict[int, Tuple[float, float]] = {
    3: (-0.52, -1.10),
    4: (-0.40, -1.42),
    7: (-0.36, -1.52),
    8: (-0.40, -1.47),
}
ANCHOR_OFFSET = (-0.02, -1.05)


def make_hand(
    cx: float,
    cy: float,
    pinch: float = 0.0,
    rng: Optional[random.Random] = None,
    *,
    noise: bool = True,
    size: Optional[float] = None,
) -> HandLandmarks:
    hs = HAND_SIZE if size is None else size
    wx = cx - ANCHOR_OFFSET[0] * hs
    wy = cy - ANCHOR_OFFSET[1] * hs
    use_noise = noise and rng is not None
    cmx = rng.gauss(0.0, NOISE_COMMON) if use_noise else 0.0
    cmy = rng.gauss(0.0, NOISE_COMMON) if use_noise else 0.0
    pts = []
    for i, (ox, oy) in enumerate(OPEN_HAND):
        if i in PINCH_TARGET and pinch > 0.0:
            tx, ty = PINCH_TARGET[i]
            ox = ox + (tx - ox) * pinch
            oy = oy + (ty - oy) * pinch
        x = wx + ox * hs + cmx
        y = wy + oy * hs + cmy
        if use_noise:
            x += rng.gauss(0.0, NOISE_POINT)
            y += rng.gauss(0.0, NOISE_POINT)
        pts.append((x, y, 0.0))
    return HandLandmarks(landmarks=tuple(pts), handedness="Right", score=0.95)


def min_jerk(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 10 * t**3 - 15 * t**4 + 6 * t**5


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.t = start

    def perf_counter(self) -> float:
        return self.t

    def monotonic(self) -> float:
        return self.t

    def time(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += max(0.0, s)

    def advance(self, s: float) -> None:
        self.t += s


PROPORCAO = 16 / 9
_COMPRIMENTOS = (0.40, 0.26, 0.21)
_ESCALA_DEDO = (0.98, 1.08, 0.98, 0.78)
_BASES = ((-0.22, -0.95), (0.00, -1.00), (0.20, -0.95), (0.38, -0.85))
_DIRECOES = ((-0.10, -1.0), (0.0, -1.0), (0.08, -1.0), (0.22, -1.0))
_DOBRAS = (math.radians(75), math.radians(100), math.radians(60))
_Z_MEDIAPIPE = 0.6

POSTURAS: Dict[str, Tuple[Tuple[float, float, float, float], str]] = {
    "aberta": ((0.0, 0.0, 0.0, 0.0), "aberto"),
    "relaxada": ((0.14, 0.12, 0.12, 0.14), "aberto"),
    "meio_fechada": ((0.45, 0.45, 0.50, 0.50), "aberto"),
    "pinca": ((0.45, 0.14, 0.08, 0.05), "no_indicador"),
    "pinca_medio": ((0.04, 0.48, 0.12, 0.05), "no_medio"),
    "dois": ((0.0, 0.0, 1.0, 1.0), "no_anelar"),
    "dois_frouxo": ((0.08, 0.08, 0.72, 0.72), "no_anelar"),
    "punho": ((1.0, 1.0, 1.0, 1.0), "cruzado"),
    "joia": ((1.0, 1.0, 1.0, 1.0), "para_cima"),
    "tres_dedos": ((0.0, 0.0, 0.0, 1.0), "no_minimo"),
    "rock": ((0.0, 1.0, 1.0, 0.0), "no_medio"),
    "quatro_dedos": ((0.0, 0.0, 0.0, 0.0), "na_palma"),
    "apontar": ((0.0, 1.0, 1.0, 1.0), "cruzado"),
    "ele": ((0.0, 1.0, 1.0, 1.0), "aberto"),
}
_POLEGAR_BASE = (-0.25, -0.15, 0.0)
_POLEGARES_FIXOS = {
    "aberto": ((-0.45, -0.30, 0.0), (-0.60, -0.45, 0.0), (-0.72, -0.58, 0.0)),
    "cruzado": ((-0.40, -0.42, -0.10), (-0.32, -0.68, -0.25), (-0.08, -0.78, -0.30)),
    "na_palma": ((-0.38, -0.40, -0.08), (-0.22, -0.62, -0.18), (0.02, -0.74, -0.22)),
    "para_cima": ((-0.42, -0.42, 0.0), (-0.45, -0.85, 0.0), (-0.46, -1.45, 0.0)),
}
_POLEGARES_NO_DEDO = {"no_indicador": 0, "no_medio": 1, "no_anelar": 2, "no_minimo": 3}
FOLGA_PINCA = 0.12

Ponto = Tuple[float, float, float]


def _dedo(indice: int, dobra: float) -> List[Ponto]:
    bx, by = _BASES[indice]
    dx, dy = _DIRECOES[indice]
    norma = math.hypot(dx, dy)
    ao_longo = fundo = angulo = 0.0
    pontos = [(bx, by, 0.0)]
    for comprimento, maximo in zip(_COMPRIMENTOS, _DOBRAS):
        angulo += maximo * dobra
        ao_longo += comprimento * _ESCALA_DEDO[indice] * math.cos(angulo)
        fundo -= comprimento * _ESCALA_DEDO[indice] * math.sin(angulo)
        pontos.append((bx + dx / norma * ao_longo, by + dy / norma * ao_longo, fundo))
    return pontos


def _polegar(pose: str, dedos: List[List[Ponto]]) -> List[Ponto]:
    if pose in _POLEGARES_FIXOS:
        return [_POLEGAR_BASE, *_POLEGARES_FIXOS[pose]]
    x, y, z = dedos[_POLEGARES_NO_DEDO[pose]][3]
    ponta = (x - FOLGA_PINCA * 0.7, y + FOLGA_PINCA * 0.7, z)
    bx, by, bz = _POLEGAR_BASE
    meio = [
        (bx + (ponta[0] - bx) * k - 0.10 * math.sin(math.pi * k),
         by + (ponta[1] - by) * k, bz + (ponta[2] - bz) * k)
        for k in (0.35, 0.70)
    ]
    return [_POLEGAR_BASE, *meio, ponta]


def _defasar(k: float, atraso: float) -> float:
    return max(0.0, min(1.0, (k - atraso) / (1.0 - abs(atraso)) if atraso >= 0 else k / (1.0 + atraso)))


def esqueleto(
    de: str,
    para: Optional[str] = None,
    k: float = 0.0,
    atrasos: Sequence[float] = (0.0, 0.0, 0.0, 0.0, 0.0),
) -> List[Ponto]:
    para = para or de
    dobras_a, polegar_a = POSTURAS[de]
    dobras_b, polegar_b = POSTURAS[para]
    dedos_a = [_dedo(i, d) for i, d in enumerate(dobras_a)]
    dedos_b = [_dedo(i, d) for i, d in enumerate(dobras_b)]
    dedos = [
        _dedo(i, a + (b - a) * _defasar(k, atrasos[i]))
        for i, (a, b) in enumerate(zip(dobras_a, dobras_b))
    ]
    kp = _defasar(k, atrasos[4])
    polegar = [
        tuple(p + (q - p) * kp for p, q in zip(a, b))
        for a, b in zip(_polegar(polegar_a, dedos_a), _polegar(polegar_b, dedos_b))
    ]
    return [(0.0, 0.0, 0.0), *polegar, *(p for dedo in dedos for p in dedo)]


def posar(
    pontos: Sequence[Ponto],
    x: float,
    y: float,
    *,
    tamanho: float = HAND_SIZE,
    lado: str = "direita",
    giro: float = 0.0,
    proporcao: float = PROPORCAO,
    rng: Optional[random.Random] = None,
    ruido: float = 1.0,
) -> HandLandmarks:
    sinal = -1.0 if lado == "esquerda" else 1.0
    c, s = math.cos(math.radians(giro)), math.sin(math.radians(giro))
    mx = rng.gauss(0.0, NOISE_COMMON) * ruido if rng else 0.0
    my = rng.gauss(0.0, NOISE_COMMON) * ruido if rng else 0.0
    saida = []
    for px, py, pz in pontos:
        px, py = sinal * px, py + 0.75
        qx, qy = px * c - py * s, px * s + py * c
        nx = x + qx * tamanho / proporcao + mx
        ny = y + qy * tamanho + my
        nz = pz * _Z_MEDIAPIPE * tamanho / proporcao
        if rng:
            nx += rng.gauss(0.0, NOISE_POINT) * ruido
            ny += rng.gauss(0.0, NOISE_POINT) * ruido
            nz += rng.gauss(0.0, 2 * NOISE_POINT) * ruido
        saida.append((nx, ny, nz))
    return HandLandmarks(tuple(saida), "Left" if lado == "esquerda" else "Right", 0.95)


def mao(postura: str, x: float = 0.5, y: float = 0.5, **opcoes) -> HandLandmarks:
    return posar(esqueleto(postura), x, y, **opcoes)


def inclinar(pontos: Sequence[Ponto], frente: float = 0.0, lado: float = 0.0) -> List[Ponto]:
    cf, sf = math.cos(math.radians(frente)), math.sin(math.radians(frente))
    cl, sl = math.cos(math.radians(lado)), math.sin(math.radians(lado))
    saida = []
    for x, y, z in pontos:
        y, z = y * cf - z * sf, y * sf + z * cf
        saida.append((x * cl + z * sl, y, -x * sl + z * cl))
    return saida
