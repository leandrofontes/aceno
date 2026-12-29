from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Optional

import config as base
from core.gesture_detector import Gesture, GestureDetector, HandShape

from ..contratos import Ajustes
from .eventos import Evento, Tipo
from .geometria import Leitura, distancia
from .posturas import Postura
from .trilha import TrilhaMao

ABERTA_PARA_CLICAR = 0.08
SEM_ABRIR_MAXIMO = 0.30
VELOCIDADE_MAXIMA = 4.0
QUEDA_SUSPEITA = 0.06
QUEDA_ENTRE_QUADROS = 0.04
CONFIRMAR_DIREITO = 0.045
DESISTIR_SUSPEITA = 0.15
MINIMO_ABERTO = 0.85
ANELAR_ABERTO = 0.62
ANELAR_ACIMA_DO_MEDIO = 0.25
INDICADOR_RETO = 0.93
CONFIRMAR_INDICADOR_RETO = 0.06
MEDIO_JUNTO = 0.40
MOVER_PARA_ARRASTAR = 0.10
_DIREITO = Tipo.DIREITO
_CLIQUE = Tipo.CLIQUE


def limiar_pinca(sensibilidade: int) -> float:
    s = sensibilidade / 100.0
    if s <= 0.5:
        return 0.050 + (base.PINCH_DISTANCE_THRESHOLD - 0.050) * s / 0.5
    return base.PINCH_DISTANCE_THRESHOLD + (0.110 - base.PINCH_DISTANCE_THRESHOLD) * (s - 0.5) / 0.5


def criar_detector(ajustes: Ajustes, proporcao: float, espera_arrasto: float) -> GestureDetector:
    return GestureDetector(
        anchor_landmark=base.CURSOR_ANCHOR_LANDMARK,
        pinch_threshold=limiar_pinca(ajustes.sensibilidade_pinca),
        pinch_threshold_floor=base.PINCH_THRESHOLD_FLOOR,
        pinch_middle_threshold=limiar_pinca(ajustes.sensibilidade_pinca),
        pinch_middle_index_guard=base.PINCH_MIDDLE_INDEX_GUARD,
        pinch_adaptive=True,
        dpi_adaptive_enabled=False,
        dpi_fixed=1.0,
        hand_size_reference=base.HAND_SIZE_REFERENCE,
        drag_hold_seconds=espera_arrasto,
        click_cooldown=base.CLICK_COOLDOWN_SECONDS,
        aim_assist_enabled=base.AIM_ASSIST_ENABLED,
        aim_assist_slowdown_factor=0.55,
        aim_assist_trigger_shapes=("pinch",),
        aim_assist_pre_pinch_threshold=base.AIM_ASSIST_PRE_PINCH_THRESHOLD,
        aim_assist_holdover_seconds=base.AIM_ASSIST_HOLDOVER_SECONDS,
        sticky_targeting_enabled=base.STICKY_TARGETING_ENABLED,
        sticky_deceleration_threshold=base.STICKY_DECELERATION_THRESHOLD,
        sticky_friction_factor=base.STICKY_FRICTION_FACTOR,
        sticky_min_velocity=base.STICKY_MIN_VELOCITY,
        velocity_tremor_threshold=base.VELOCITY_TREMOR_THRESHOLD,
        velocity_precision_zone=base.VELOCITY_PRECISION_ZONE,
        velocity_fast_threshold=base.VELOCITY_FAST_THRESHOLD,
        velocity_slow_factor=base.VELOCITY_SLOW_FACTOR,
        velocity_fast_factor=base.VELOCITY_FAST_FACTOR,
        pinch_middle_index_extension_min=base.PINCH_MIDDLE_INDEX_EXTENSION_MIN,
        pinch_middle_middle_extension_max=base.PINCH_MIDDLE_MIDDLE_EXTENSION_MAX,
        pinch_release_ratio=base.PINCH_RELEASE_RATIO,
        pinch_open_fingers_min=base.PINCH_OPEN_FINGERS_MIN,
        pinch_middle_open_fingers_min=base.PINCH_MIDDLE_OPEN_FINGERS_MIN,
        pinch_rearm_seconds=base.PINCH_REARM_SECONDS,
        followthrough_damping=base.CURSOR_FOLLOWTHROUGH_DAMPING,
        aspect=proporcao,
        debounce_seconds=base.GESTURE_DEBOUNCE_SECONDS,
        exit_seconds=base.GESTURE_EXIT_SECONDS,
        position_hold_seconds=base.POSITION_HOLD_SECONDS,
        followthrough_seconds=base.CURSOR_FOLLOWTHROUGH_SECONDS,
    )


@dataclass
class _Pendente:
    tipo: Tipo
    desde: float
    outros: float


class ModoMouse:
    def __init__(self, ajustes: Ajustes, proporcao: float, espera_arrasto: float) -> None:
        self._detector = criar_detector(ajustes, proporcao, espera_arrasto)
        self._trilha = TrilhaMao(0.4)
        self._outros: deque[tuple[float, float]] = deque()
        self._botao = False
        self._limpar()

    def _limpar(self) -> None:
        self._trilha.limpar()
        self._outros.clear()
        self._aberta_desde: Optional[float] = None
        self._decidida_em: Optional[float] = None
        self._permitidos: frozenset[Tipo] = frozenset()
        self._pendente: Optional[_Pendente] = None
        self._ignorar_pinca = False
        self._ponto_arrasto: Optional[tuple[float, float]] = None

    @property
    def arrastando(self) -> bool:
        return self._botao or (self._detector.is_dragging and not self._ignorar_pinca)

    @property
    def ocupado(self) -> bool:
        return self._detector.is_gesture_held()

    @property
    def ancora(self) -> Optional[tuple[float, float]]:
        return self._detector.anchor

    @property
    def pinca(self) -> str:
        if self._ignorar_pinca or self._pendente is not None:
            return ""
        return {HandShape.PINCH: "clique", HandShape.PINCH_MIDDLE: "direito"}.get(
            self._detector.raw_shape, "")

    def progresso(self, agora: float) -> float:
        return self._detector.drag_progress_at(agora) if self.pinca == "clique" else 0.0

    def encerrar(self) -> list[Evento]:
        self._detector.reset()
        soltar = self._soltar()
        self._limpar()
        return soltar

    def _soltar(self) -> list[Evento]:
        self._ponto_arrasto = None
        if not self._botao:
            return []
        self._botao = False
        return [Evento(Tipo.ARRASTO_FIM, "clique")]

    def sem_mao(self, agora: float) -> list[Evento]:
        saida: list[Evento] = []
        seguir = self._aberta_desde is not None or self._botao
        self._pendente = None
        for ev in self._detector.update(None, now=agora):
            if ev.gesture == Gesture.MOVE and seguir:
                saida.append(Evento(Tipo.MOVER, "mover", *ev.position))
            elif ev.gesture == Gesture.DRAG_END:
                saida += self._soltar()
        return saida

    def processar(self, leitura: Leitura, postura: Postura, agora: float) -> list[Evento]:
        estranha = postura in (
            Postura.DOIS, Postura.PUNHO, Postura.JOIA, Postura.TRES, Postura.QUATRO, Postura.ROCK)
        self._trilha.seguir(agora, leitura.palma, leitura.tamanho)
        self._acompanhar_abertura(postura, estranha, agora)
        self._outros.append((agora, sum(leitura.retidao[1:]) / 3))
        while agora - self._outros[0][0] > 0.15 + 1e-6:
            self._outros.popleft()

        eventos = self._detector.update(leitura.mao, now=agora)
        forma = self._detector.raw_shape
        if forma not in (HandShape.PINCH, HandShape.PINCH_MIDDLE):
            self._ignorar_pinca = False

        saida: list[Evento] = []
        saida += self._resolver_pendente(leitura, forma, estranha, agora)
        for ev in eventos:
            if ev.gesture == Gesture.CLICK:
                saida += self._pedir(Tipo.CLIQUE, leitura, estranha, agora)
            elif ev.gesture == Gesture.RIGHT_CLICK:
                saida += self._pedir(Tipo.DIREITO, leitura, estranha, agora)
            elif ev.gesture == Gesture.DRAG_START and not self._ignorar_pinca:
                self._ponto_arrasto = leitura.palma
            elif ev.gesture == Gesture.DRAG_END:
                saida += self._soltar()
            elif ev.gesture == Gesture.MOVE and (not estranha or self._botao):
                saida += self._mover(ev.position, leitura)
        return saida

    def _mover(self, posicao: tuple[float, float], leitura: Leitura) -> list[Evento]:
        if not self._detector.is_dragging:
            return [Evento(Tipo.MOVER, "mover", *posicao)]
        if self._botao:
            return [Evento(Tipo.MOVER, "clique", *posicao)]
        if self._ponto_arrasto is None:
            return []
        if distancia(leitura.palma, self._ponto_arrasto) < MOVER_PARA_ARRASTAR * leitura.tamanho:
            return []
        self._botao = True
        return [Evento(Tipo.ARRASTO_INICIO, "clique"), Evento(Tipo.MOVER, "clique", *posicao)]

    def _acompanhar_abertura(self, postura: Postura, estranha: bool, agora: float) -> None:
        if postura is Postura.ABERTA:
            if self._aberta_desde is None:
                self._aberta_desde = agora
            if agora - self._aberta_desde >= ABERTA_PARA_CLICAR - 1e-6:
                self._permitidos = frozenset((_CLIQUE, _DIREITO))
            self._decidida_em = agora
            return
        self._aberta_desde = None
        if postura is Postura.PINCA:
            self._decidida_em = agora
        elif estranha or (
            self._decidida_em is not None and agora - self._decidida_em > SEM_ABRIR_MAXIMO
        ):
            self._permitidos = frozenset()

    def _outros_dedos(self, tipo: Tipo, leitura: Leitura) -> float:
        if tipo is _CLIQUE:
            return sum(leitura.retidao[1:]) / 3
        return leitura.retidao[3]

    @staticmethod
    def _dedos_do_direito(leitura: Leitura) -> bool:
        _, medio, anelar, minimo = leitura.retidao
        return (minimo >= MINIMO_ABERTO and anelar >= ANELAR_ABERTO
                and anelar - medio >= ANELAR_ACIMA_DO_MEDIO)

    @staticmethod
    def _espera_minima(tipo: Tipo, leitura: Leitura) -> float:
        if tipo is not _CLIQUE:
            return CONFIRMAR_DIREITO
        if distancia(leitura.pontos[4], leitura.pontos[12]) < MEDIO_JUNTO * leitura.tamanho:
            return float("inf")
        return CONFIRMAR_INDICADOR_RETO if leitura.retidao[0] > INDICADOR_RETO else 0.0

    def _pedir(self, tipo: Tipo, leitura: Leitura, estranha: bool, agora: float) -> list[Evento]:
        if (
            estranha
            or tipo not in self._permitidos
            or self._trilha.velocidade() > VELOCIDADE_MAXIMA
        ):
            self._ignorar_pinca = True
            return []
        outros = self._outros_dedos(tipo, leitura)
        caindo = max(v for _, v in self._outros) - self._outros[-1][1] > QUEDA_SUSPEITA
        if tipo is _CLIQUE and not caindo and self._espera_minima(tipo, leitura) == 0.0:
            return self._clicar(tipo)
        self._pendente = _Pendente(tipo, agora, outros)
        return []

    def _resolver_pendente(
        self, leitura: Leitura, forma: HandShape, estranha: bool, agora: float,
    ) -> list[Evento]:
        p = self._pendente
        if p is None:
            return []
        esperada = HandShape.PINCH if p.tipo is _CLIQUE else HandShape.PINCH_MIDDLE
        outros = self._outros_dedos(p.tipo, leitura)
        abertos = (outros >= base.PINCH_OPEN_FINGERS_MIN if p.tipo is _CLIQUE
                   else self._dedos_do_direito(leitura))
        espera = agora - p.desde
        if forma is not esperada or estranha or not abertos or espera > DESISTIR_SUSPEITA \
                or self._espera_minima(p.tipo, leitura) == float("inf"):
            self._pendente = None
            self._ignorar_pinca = forma in (HandShape.PINCH, HandShape.PINCH_MIDDLE)
            return []
        firme = p.outros - outros <= QUEDA_ENTRE_QUADROS
        p.outros = outros
        if firme and espera >= self._espera_minima(p.tipo, leitura) - 1e-6:
            self._pendente = None
            return self._clicar(p.tipo)
        return []

    def _clicar(self, tipo: Tipo) -> list[Evento]:
        self._permitidos = frozenset((_CLIQUE,)) if tipo is _CLIQUE else frozenset()
        return [Evento(tipo, tipo.value)]
