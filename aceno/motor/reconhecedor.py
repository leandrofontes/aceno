from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

import config as base
from core.hand_gate import HandGate
from core.hand_tracker import HandLandmarks

from ..contratos import Ajustes, ConfigGesto, GestoProprio, MaoLida, Modo
from . import gestos_proprios
from .eventos import Evento, Tipo
from .geometria import Leitura, ler
from .maos import SeletorMaos
from .mouse import ModoMouse
from .posturas import EXTRAS, Postura, classificar
from .tela import ModoTela, ModoZoom
from .trilha import TrilhaMao

ENTRAR_MOUSE = 0.12
ENTRAR_PAUSA = 0.06
ENTRAR_TELA = 0.06
INDEFINIDA = 0.30
SOLTAR_ARRASTO = 0.15
REFAZER = 0.10
SUMIU = 0.25
EXTRA_PARADO = 1.5
FALHA_EXTRA = 0.08
LEMBRAR_ZOOM = 1.0
MOSTRAR_GESTO = 0.5


@dataclass(frozen=True)
class Quadro:
    modo: Modo = Modo.SEM_MAO
    maos: tuple[MaoLida, ...] = ()
    gesto: str = ""
    progresso: float = 0.0
    arrastando: bool = False


class _Parado:
    def __init__(self) -> None:
        self.gesto = ""
        self.progresso = 0.0
        self._desde = 0.0
        self._visto = 0.0
        self._feito = False
        self._trilha = TrilhaMao(0.4)
        self._ultimos: dict[str, float] = {}

    def limpar(self) -> None:
        self.gesto = ""
        self.progresso = 0.0
        self._feito = False
        self._trilha.limpar()

    def atualizar(
        self, gesto: str, cfg: Optional[ConfigGesto], leitura: Leitura, agora: float,
    ) -> list[Evento]:
        if gesto != self.gesto:
            if not gesto and agora - self._visto <= FALHA_EXTRA:
                return []
            self.limpar()
            self.gesto = gesto
            self._desde = agora
        if not gesto or cfg is None:
            return []
        self._visto = agora
        self._trilha.seguir(agora, leitura.palma, leitura.tamanho)
        if self._feito:
            return []
        if self._trilha.velocidade() > EXTRA_PARADO:
            self._desde = agora
        prazo = max(0.09, (cfg.confirmacao_ms or 0) / 1000.0)
        self.progresso = min(1.0, (agora - self._desde) / prazo)
        if self.progresso < 1.0 - 1e-6:
            return []
        if agora - self._ultimos.get(gesto, float("-inf")) < (cfg.intervalo_ms or 0) / 1000.0:
            return []
        self._feito = True
        self._ultimos[gesto] = agora
        return [Evento(Tipo.DISPARO, gesto)]


class Reconhecedor:
    def __init__(
        self,
        ajustes: Ajustes,
        gestos: Mapping[str, ConfigGesto],
        proprios: Sequence[GestoProprio] = (),
        proporcao: float = 16 / 9,
        espera_arrasto: float = 0.65,
    ) -> None:
        self.proporcao = proporcao
        self._filtro = HandGate(
            confirm_seconds=base.HAND_CONFIRM_SECONDS, memory_seconds=base.HAND_MEMORY_SECONDS)
        self._seletor = SeletorMaos(ajustes.mao_dominante)
        self._mouse = ModoMouse(ajustes, proporcao, espera_arrasto)
        self._tela = ModoTela(dict(gestos))
        self._zoom = ModoZoom(gestos["zoom"])
        self._parado = _Parado()
        self._posturas: dict[str, Postura] = {}
        self._modo = Modo.SEM_MAO
        self._candidato: Optional[Modo] = None
        self._candidato_desde = 0.0
        self._principal: Optional[str] = None
        self._visto = float("-inf")
        self._zoom_travou_tela = False
        self._sem_dois_desde: Optional[float] = None
        self._gesto_mostrado = ("", float("-inf"))
        self.ajustar(gestos, proprios)

    def ajustar(self, gestos: Mapping[str, ConfigGesto], proprios: Sequence[GestoProprio] = ()) -> None:
        self._gestos = dict(gestos)
        self._proprios = [p for p in proprios if self._ligado(p.id)]
        self._extras = frozenset(g for g in EXTRAS if self._ligado(g))
        self._tela.gestos = self._gestos
        self._zoom.cfg = self._gestos["zoom"]

    def _ligado(self, gesto: str) -> bool:
        cfg = self._gestos.get(gesto)
        return cfg is not None and bool(cfg.ligado)

    @property
    def modo(self) -> Modo:
        return self._modo

    def processar(self, maos: Sequence[HandLandmarks], agora: float) -> tuple[list[Evento], Quadro]:
        canais = self._seletor.associar(self._filtro.filter(maos, agora), agora)
        leituras = {nome: ler(mao, self.proporcao) for nome, mao in canais.items()}
        self._posturas = {
            nome: classificar(l, self._posturas.get(nome, Postura.OUTRA), self._extras)
            for nome, l in leituras.items()
        }
        eventos = self._comandar(leituras, agora)
        for ev in eventos:
            if ev.tipo in (Tipo.DISPARO, Tipo.CLIQUE, Tipo.DIREITO):
                self._gesto_mostrado = (ev.gesto, agora)
        return eventos, self._retrato(leituras, agora)

    def soltar(self) -> list[Evento]:
        fim = self._encerrar_modos()
        self._seletor.reiniciar()
        self._filtro.reset()
        self._posturas = {}
        self._principal = None
        self._modo = Modo.SEM_MAO
        self._candidato = None
        self._zoom_travou_tela = False
        self._gesto_mostrado = ("", float("-inf"))
        return fim

    def _encerrar_modos(self) -> list[Evento]:
        self._parado.limpar()
        return self._mouse.encerrar() + self._tela.encerrar() + self._zoom.encerrar()

    def _comandar(self, leituras: dict[str, Leitura], agora: float) -> list[Evento]:
        prontas = {n: p in (Postura.ABERTA, Postura.DOIS) for n, p in self._posturas.items()}
        presa = self._mouse.ocupado or self._tela.em_andamento or self._zoom.ocupado
        principal = self._seletor.escolher(prontas, presa, agora)
        saida: list[Evento] = []
        if principal != self._principal:
            saida += self._encerrar_modos()
            self._principal = principal
            self._candidato = None
            if principal is not None:
                self._modo = Modo.SEM_MAO
        leitura = leituras.get(principal) if principal is not None else None
        if leitura is None:
            return saida + self._sem_mao(agora)
        self._visto = agora
        postura = self._posturas[principal]
        chegando = self._modo is Modo.SEM_MAO
        self._decidir_modo(postura, agora, saida)
        saida += self._em_tela(leituras, postura, leitura, agora, chegando)

        if self._modo is Modo.MOUSE:
            saida += self._mouse.processar(leitura, postura, agora)
        gesto = self._gesto_parado(postura, leitura)
        saida += self._parado.atualizar(gesto, self._gestos.get(gesto), leitura, agora)
        return saida

    def _sem_mao(self, agora: float) -> list[Evento]:
        saida: list[Evento] = []
        if self._modo is Modo.MOUSE:
            saida += self._mouse.sem_mao(agora)
        saida += self._tela.ausente(agora) + self._zoom.ausente(agora)
        if agora - self._visto > SUMIU and not self._mouse.ocupado:
            saida += self._encerrar_modos()
            self._modo = Modo.SEM_MAO
            self._candidato = None
        if agora - self._visto > LEMBRAR_ZOOM:
            self._zoom_travou_tela = False
        return saida

    def _decidir_modo(self, postura: Postura, agora: float, saida: list[Evento]) -> None:
        alvo = {
            Postura.ABERTA: Modo.MOUSE,
            Postura.DOIS: Modo.TELA,
            Postura.PUNHO: Modo.PAUSA,
        }.get(postura)
        if alvo is None and self._modo is Modo.SEM_MAO:
            alvo = Modo.MOUSE
        if alvo is None or alvo is self._modo:
            self._candidato = None
            return
        if alvo is not self._candidato:
            self._candidato = alvo
            self._candidato_desde = agora
        prazo = {Modo.MOUSE: ENTRAR_MOUSE, Modo.TELA: ENTRAR_TELA, Modo.PAUSA: ENTRAR_PAUSA}[alvo]
        if self._modo is Modo.MOUSE and self._mouse.ocupado:
            prazo = SOLTAR_ARRASTO
        elif alvo is Modo.MOUSE and postura is not Postura.ABERTA:
            prazo = INDEFINIDA
        if agora - self._candidato_desde < prazo - 1e-6:
            return
        if self._modo is Modo.MOUSE:
            saida += self._mouse.encerrar()
        self._modo = alvo
        self._candidato = None

    def _em_tela(
        self, leituras: dict[str, Leitura], postura: Postura, leitura: Leitura, agora: float,
        chegando: bool,
    ) -> list[Evento]:
        saida: list[Evento] = []
        duas = len(leituras) == 2 and all(p is Postura.DOIS for p in self._posturas.values())
        if duas and self._ligado("zoom") and not self._mouse.ocupado:
            saida += self._tela.encerrar()
            saida += self._zoom.processar(*leituras.values(), agora)
            self._zoom_travou_tela = True
            self._sem_dois_desde = None
            return saida
        saida += self._zoom.ausente(agora)
        if self._zoom_travou_tela:
            if postura is Postura.DOIS:
                self._sem_dois_desde = None
            elif self._sem_dois_desde is None:
                self._sem_dois_desde = agora
            elif agora - self._sem_dois_desde >= REFAZER - 1e-6:
                self._zoom_travou_tela = False
        if postura is Postura.PUNHO:
            return saida + self._tela.encerrar()
        if postura is Postura.DOIS and not self._mouse.ocupado and not self._zoom_travou_tela:
            return saida + self._tela.processar(leitura, agora, chegando)
        return saida + self._tela.ausente(agora)

    def _gesto_parado(self, postura: Postura, leitura: Leitura) -> str:
        if self._mouse.arrastando:
            return ""
        for gesto in self._extras:
            if EXTRAS[gesto] is postura:
                return gesto
        if self._mouse.ocupado or postura is not Postura.OUTRA or not self._proprios:
            return ""
        lado = self._seletor.lado(self._principal)
        v = gestos_proprios.vetor(leitura.mao.landmarks, lado)
        distancia, gesto = min(
            (gestos_proprios.distancia_modelo(v, p.modelo), p.id) for p in self._proprios)
        limite = gestos_proprios.limiar(self._gestos[gesto].sensibilidade or 50)
        return gesto if distancia <= limite else ""

    def _retrato(self, leituras: dict[str, Leitura], agora: float) -> Quadro:
        maos = tuple(
            MaoLida(
                pontos=l.mao.landmarks,
                lado=self._seletor.lado(nome),
                dedos=l.dedos,
                dominante=nome == self._principal,
                ancora=self._ancora() if nome == self._principal else None,
            )
            for nome, l in sorted(leituras.items(), key=lambda par: par[0] != self._principal)
        )
        gesto, progresso = self._gesto_atual(agora)
        return Quadro(
            modo=self._modo, maos=maos, gesto=gesto, progresso=progresso,
            arrastando=self._mouse.arrastando,
        )

    def _ancora(self) -> Optional[tuple[float, float]]:
        return self._mouse.ancora if self._modo is Modo.MOUSE else None

    def _gesto_atual(self, agora: float) -> tuple[str, float]:
        if self._modo is Modo.SEM_MAO and not self._parado.gesto:
            return "", 0.0
        if self._zoom.ativo:
            return "zoom", 1.0
        if self._parado.gesto:
            return self._parado.gesto, self._parado.progresso
        if self._mouse.pinca and self._modo is Modo.MOUSE:
            return self._mouse.pinca, self._mouse.progresso(agora)
        if self._tela.gesto:
            return self._tela.gesto, 1.0
        ultimo, quando = self._gesto_mostrado
        if agora - quando <= MOSTRAR_GESTO:
            return ultimo, 1.0
        return {Modo.MOUSE: "mover", Modo.PAUSA: "pausa"}.get(self._modo, ""), 0.0
