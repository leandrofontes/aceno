from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from typing import Callable, Optional, Sequence

from aceno.contratos import Ajustes, ConfigGesto, GestoProprio, Modo
from aceno.motor.armazenamento import config_padrao
from aceno.motor.eventos import Evento, Tipo
from aceno.motor.perfis import resolver_todos
from aceno.motor.reconhecedor import Quadro, Reconhecedor
from tests.synthetic_hand import HAND_SIZE, esqueleto, min_jerk, posar

FPS = (15, 20, 30, 60)


class Ator:
    def __init__(
        self, postura: Optional[str] = "aberta", x: float = 0.5, y: float = 0.5, *,
        tamanho: float = HAND_SIZE, lado: str = "direita", giro: float = 0.0,
        atrasos: Sequence[float] = (0.0,) * 5,
    ) -> None:
        self.atrasos = atrasos
        self.tamanho, self.lado, self.giro = tamanho, lado, giro
        self.duracao = 0.0
        self._estado = (postura, x, y)
        self._cenas: list[tuple[float, float, tuple, tuple]] = []

    def ate(self, segundos: float, postura: Optional[str] = "=", x: Optional[float] = None,
            y: Optional[float] = None, dx: float = 0.0, dy: float = 0.0) -> "Ator":
        p0, x0, y0 = self._estado
        fim = (
            p0 if postura == "=" else postura,
            (x0 if x is None else x) + dx * self.tamanho * 9 / 16,
            (y0 if y is None else y) + dy * self.tamanho,
        )
        self._cenas.append((self.duracao, self.duracao + segundos, self._estado, fim))
        self.duracao += segundos
        self._estado = fim
        return self

    espera = ate

    def sumir(self, segundos: float) -> "Ator":
        estado = self._estado
        self._cenas.append((self.duracao, self.duracao + segundos, (None, 0, 0), (None, 0, 0)))
        self.duracao += segundos
        self._estado = estado
        return self

    def em(self, t: float, rng: Optional[random.Random], ruido: float = 1.0):
        for inicio, fim, de, para in self._cenas:
            if t < fim:
                if de[0] is None or para[0] is None:
                    return None
                k = min_jerk((t - inicio) / (fim - inicio))
                pontos = esqueleto(de[0], para[0], k, self.atrasos)
                return posar(
                    pontos, de[1] + (para[1] - de[1]) * k, de[2] + (para[2] - de[2]) * k,
                    tamanho=self.tamanho, lado=self.lado, giro=self.giro, rng=rng, ruido=ruido)
        return None


@dataclass
class Fita:
    eventos: list[tuple[float, Evento]] = field(default_factory=list)
    quadros: list[tuple[float, Quadro]] = field(default_factory=list)

    def tipos(self, *tipos: Tipo) -> list[Evento]:
        return [e for _, e in self.eventos if e.tipo in tipos]

    @property
    def acoes(self) -> list[str]:
        nomes = {Tipo.CLIQUE: "clique", Tipo.DIREITO: "direito", Tipo.ARRASTO_INICIO: "arrastar"}
        return [
            nomes.get(e.tipo, e.gesto) for _, e in self.eventos
            if e.tipo in (Tipo.CLIQUE, Tipo.DIREITO, Tipo.ARRASTO_INICIO, Tipo.DISPARO,
                          Tipo.CONTINUO_INICIO)
        ]

    def soma(self, gesto: str) -> float:
        return sum(e.valor for _, e in self.eventos if e.tipo is Tipo.CONTINUO and e.gesto == gesto)

    @property
    def modos(self) -> list[Modo]:
        saida: list[Modo] = []
        for _, q in self.quadros:
            if not saida or saida[-1] is not q.modo:
                saida.append(q.modo)
        return saida

    def modo_em(self, t: float) -> Modo:
        return [q.modo for quando, q in self.quadros if quando <= t][-1]


def gestos(perfil: str = "geral", **mudancas: ConfigGesto) -> dict[str, ConfigGesto]:
    base = resolver_todos(config_padrao(), perfil)
    for nome, cfg in mudancas.items():
        valores = {c: v for c, v in vars(cfg).items() if v is not None}
        base[nome] = replace(base.get(nome, base["joia"]), **valores)
    return base


def novo(ajustes: Optional[Ajustes] = None, proprios: Sequence[GestoProprio] = (),
         **mudancas: ConfigGesto) -> Reconhecedor:
    return Reconhecedor(ajustes or Ajustes(), gestos(**mudancas), proprios)


def rodar(*atores: Ator, fps: int = 20, semente: Optional[int] = 1, ruido: float = 1.0,
          rec: Optional[Reconhecedor] = None, falha: Callable[[float], bool] = lambda t: False,
          inicio: float = 100.0, atraso: float = 0.0) -> Fita:
    rng = random.Random(semente) if semente is not None else None
    rec = rec or novo()
    fita = Fita()
    n, fim = 0, max(a.duracao for a in atores)
    while True:
        t = atraso + n / fps + (rng.uniform(-0.15, 0.15) / fps if rng else 0.0)
        n += 1
        if t >= fim:
            return fita
        maos = [] if falha(t) else [m for a in atores if (m := a.em(max(0.0, t), rng, ruido))]
        eventos, quadro = rec.processar(maos, inicio + t)
        fita.eventos += [(t, e) for e in eventos]
        fita.quadros.append((t, quadro))
