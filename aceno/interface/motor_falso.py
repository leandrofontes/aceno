from __future__ import annotations

import copy
import time
from dataclasses import dataclass, replace
from typing import Callable, Optional

from ..contratos import Acao, Config, Disparo, Estado, Modo, Situacao
from . import ponte
from .demonstracao import PROPORCAO, maos as maos_do_gesto


@dataclass(frozen=True)
class Cena:
    gesto: str
    duracao: float
    modo: Modo = Modo.MOUSE
    disparos: tuple[float, ...] = ()
    situacao: Situacao = Situacao.ATIVO
    programa: str = "chrome.exe"


ROTEIRO = (
    Cena("mover", 3.4),
    Cena("clique", 2.4, disparos=(0.7, 1.6)),
    Cena("arrastar", 2.4, disparos=(0.6,)),
    Cena("direito", 1.8, disparos=(0.8,)),
    Cena("rolar", 3.2, Modo.TELA, (0.8,)),
    Cena("deslizar_direita", 2.0, Modo.TELA, (0.9,)),
    Cena("deslizar_esquerda", 2.0, Modo.TELA, (0.9,)),
    Cena("zoom", 3.2, Modo.TELA, (0.8,)),
    Cena("pausa", 2.2, Modo.PAUSA),
    Cena("joia", 2.0, Modo.MOUSE, (1.0,)),
    Cena("tres_dedos", 2.0, Modo.MOUSE, (1.0,)),
    Cena("quatro_dedos", 2.0, Modo.MOUSE, (1.0,)),
    Cena("rock", 2.0, Modo.MOUSE, (1.0,)),
    Cena("", 1.8, Modo.SEM_MAO),
    Cena("", 1.8, Modo.SEM_MAO, situacao=Situacao.SEM_CAMERA),
)


class MotorFalso:
    def __init__(self, config: Optional[Config] = None, relogio: Callable[[], float] = time.perf_counter,
                 roteiro: tuple[Cena, ...] = ROTEIRO, inicio_s: float = 0.8):
        self._config = copy.deepcopy(config) if config else ponte.config_padrao()
        self._relogio = relogio
        self._roteiro = roteiro
        self._inicio_s = inicio_s
        self._ligado_em: Optional[float] = None
        self._pausado = False
        self.simulando = False
        self.perfil_fixo: Optional[str] = None
        self._numero = 0
        self._ultimo: Optional[Disparo] = None
        self._feitos: set[tuple[int, int, float]] = set()

    def iniciar(self) -> None:
        if self._ligado_em is None:
            self._ligado_em = self._relogio()
        self._pausado = False

    def parar(self) -> None:
        self._ligado_em = None
        self._pausado = False

    def pausar(self, sim: bool) -> None:
        self._pausado = sim

    def simular(self, sim: bool) -> None:
        self.simulando = sim

    def fixar_perfil(self, perfil_id: Optional[str]) -> None:
        self.perfil_fixo = perfil_id

    def aplicar(self, config: Config) -> None:
        self._config = copy.deepcopy(config)

    def estado(self) -> Estado:
        if self._ligado_em is None:
            return Estado()
        t = self._relogio() - self._ligado_em
        if t < self._inicio_s:
            return Estado(Situacao.INICIANDO)
        if self._pausado:
            return Estado(Situacao.PAUSADO, ultimo_disparo=self._ultimo)
        volta, indice, t = self._cena_em(t - self._inicio_s)
        return self._retrato(volta, indice, t)

    def ir_para(self, gesto: str, instante: float) -> None:
        self._feitos.clear()
        antes = 0.0
        for cena in self._roteiro:
            if cena.gesto == gesto:
                self._ligado_em = self._relogio() - self._inicio_s - antes - instante
                return
            antes += cena.duracao
        raise ValueError(gesto)

    def _cena_em(self, t: float) -> tuple[int, int, float]:
        total = sum(c.duracao for c in self._roteiro)
        volta, t = divmod(t, total)
        for i, cena in enumerate(self._roteiro):
            if t < cena.duracao:
                return int(volta), i, t
            t -= cena.duracao
        return int(volta), 0, 0.0

    def _retrato(self, volta: int, indice: int, t: float) -> Estado:
        cena = self._roteiro[indice]
        perfil = self.perfil_fixo or ponte.perfil_do_programa(self._config, cena.programa)
        if cena.situacao is not Situacao.ATIVO:
            return Estado(cena.situacao, programa=cena.programa, perfil=perfil, ultimo_disparo=self._ultimo)
        gesto = "clique" if cena.gesto == "arrastar" else cena.gesto
        for marca in cena.disparos:
            chave = (volta, indice, marca)
            if t >= marca and chave not in self._feitos:
                self._feitos.add(chave)
                self._disparar(gesto, perfil)
        progresso = 0.0
        for marca in cena.disparos:
            if 0 <= marca - t < 0.5:
                progresso = 1 - (marca - t) / 0.5
            elif 0 <= t - marca < 0.25:
                progresso = 1.0
        maos = maos_do_gesto(cena.gesto, t, self._roteiro[indice - 1].gesto) if cena.gesto else ()
        if self._config.ajustes.mao_dominante == "esquerda":
            maos = tuple(self._trocar_lado(m) for m in maos)
        cursor = None
        if maos and cena.modo is Modo.MOUSE:
            maos = replace(maos[0], ancora=self._ancora(maos[0])), *maos[1:]
            x, y = maos[0].ancora
            cursor = round(x * 1920), round(y * 1080)
        return Estado(Situacao.ATIVO, "", cena.modo, perfil, cena.programa, maos, PROPORCAO, gesto,
                      progresso, cena.gesto == "arrastar" and t > 0.6, 30.0, ultimo_disparo=self._ultimo, cursor=cursor)

    @staticmethod
    def _ancora(mao) -> tuple[float, float]:
        palma = [mao.pontos[i] for i in (0, 5, 9, 13, 17)]
        return sum(p[0] for p in palma) / 5, sum(p[1] for p in palma) / 5

    @staticmethod
    def _trocar_lado(mao):
        pontos = tuple((1 - x, y, z) for x, y, z in mao.pontos)
        return type(mao)(pontos, "esquerda" if mao.lado == "direita" else "direita", mao.dedos, mao.dominante)

    def _disparar(self, gesto: str, perfil: str) -> None:
        acao = Acao()
        if gesto not in ponte.FIXOS:
            opcoes = ponte.resolver(self._config, perfil, gesto)
            if not opcoes.ligado:
                return
            acao = opcoes.acao
        self._numero += 1
        self._ultimo = Disparo(self._numero, gesto, acao, self._relogio(), self.simulando)
