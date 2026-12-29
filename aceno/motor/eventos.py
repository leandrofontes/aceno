from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Tipo(str, Enum):
    MOVER = "mover"
    CLIQUE = "clique"
    DIREITO = "direito"
    ARRASTO_INICIO = "arrasto_inicio"
    ARRASTO_FIM = "arrasto_fim"
    DISPARO = "disparo"
    CONTINUO_INICIO = "continuo_inicio"
    CONTINUO = "continuo"
    CONTINUO_FIM = "continuo_fim"


@dataclass(frozen=True)
class Evento:
    tipo: Tipo
    gesto: str = ""
    x: float = 0.0
    y: float = 0.0
    valor: float = 0.0
