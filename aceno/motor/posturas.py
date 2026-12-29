from __future__ import annotations

import math
from enum import Enum
from typing import Collection, Mapping

from .geometria import Leitura, polegar_na_palma


class Postura(str, Enum):
    ABERTA = "aberta"
    PINCA = "pinca"
    DOIS = "dois"
    PUNHO = "punho"
    JOIA = "joia"
    TRES = "tres_dedos"
    QUATRO = "quatro_dedos"
    ROCK = "rock"
    OUTRA = "outra"


EXTRAS: Mapping[str, Postura] = {
    "joia": Postura.JOIA,
    "tres_dedos": Postura.TRES,
    "quatro_dedos": Postura.QUATRO,
    "rock": Postura.ROCK,
}

ESTICADO, DOBRADO = 0.65, 0.35
FOLGA_ESTICADO, FOLGA_DOBRADO = 0.50, 0.50
DIFERENCA_MINIMA = 0.25
POLEGAR_RECOLHIDO, FOLGA_RECOLHIDO = 0.05, -0.15
POLEGAR_PERTO = 0.50


def _padrao(leitura: Leitura, esticados: str, folga: bool) -> bool:
    sobe = FOLGA_ESTICADO if folga else ESTICADO
    desce = FOLGA_DOBRADO if folga else DOBRADO
    valores = dict(zip("iman", leitura.dedos[1:]))
    cima = [v for letra, v in valores.items() if letra in esticados]
    baixo = [v for letra, v in valores.items() if letra not in esticados]
    if any(v < sobe for v in cima) or any(v > desce for v in baixo):
        return False
    return not cima or not baixo or min(cima) - max(baixo) >= DIFERENCA_MINIMA


def polegar_para_cima(leitura: Leitura) -> bool:
    if leitura.dedos[0] < FOLGA_ESTICADO:
        return False
    base, ponta = leitura.pontos[2], leitura.pontos[4]
    angulo = math.degrees(math.atan2(abs(ponta[0] - base[0]), base[1] - ponta[1]))
    return angulo <= 40.0 and ponta[1] < min(leitura.pontos[i][1] for i in (6, 10))


def classificar(
    leitura: Leitura,
    anterior: Postura = Postura.OUTRA,
    extras: Collection[str] = (),
) -> Postura:
    if _padrao(leitura, "", anterior in (Postura.PUNHO, Postura.JOIA)):
        if "joia" in extras and polegar_para_cima(leitura):
            return Postura.JOIA
        return Postura.PUNHO
    if _padrao(leitura, "in", anterior is Postura.ROCK):
        return Postura.ROCK if "rock" in extras else Postura.OUTRA
    pinca = min(leitura.polegar_indicador, leitura.polegar_medio) < POLEGAR_PERTO
    if not pinca:
        if _padrao(leitura, "im", anterior is Postura.DOIS):
            return Postura.DOIS
        if _padrao(leitura, "ima", anterior is Postura.TRES):
            return Postura.TRES if "tres_dedos" in extras else Postura.OUTRA
    longos = leitura.dedos[1:]
    if pinca:
        return Postura.PINCA if sum(v >= FOLGA_ESTICADO for v in longos) >= 2 else Postura.OUTRA
    if min(longos) >= FOLGA_ESTICADO and sum(longos) / 4 >= ESTICADO:
        limite = FOLGA_RECOLHIDO if anterior is Postura.QUATRO else POLEGAR_RECOLHIDO
        if "quatro_dedos" in extras and polegar_na_palma(leitura.pontos) >= limite:
            return Postura.QUATRO
        return Postura.ABERTA
    return Postura.OUTRA
