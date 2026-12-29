from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from typing import Any, Callable, Optional

from ..contratos import Acao, TipoAcao
from .entrada import CTRL, Saida
from .teclas import ler_atalho, ler_par, ler_sequencia

logger = logging.getLogger(__name__)

RODA = 120
SUAVIZAR = 0.05
PASSO = 0.008
MENOR_ENVIO = 6
SEGURAR_CTRL = 0.25
SEGURAR_TECLA = 0.02
ENTRE_PASSOS = 0.06
FILA_MAXIMA = 8
CANCELADO = 1223


def unidades_por_mao(tipo: TipoAcao, sensibilidade: int) -> float:
    base, ganho = {
        TipoAcao.ROLAGEM: (0.5, 0.08),
        TipoAcao.ZOOM: (0.5, 0.03),
        TipoAcao.VOLUME: (1.0, 0.08),
        TipoAcao.RODA: (0.5, 0.05),
        TipoAcao.TECLAS: (0.5, 0.05),
    }[tipo]
    return RODA * (base + ganho * sensibilidade)


class Executor:
    def __init__(self, saida: Saida, ao_falhar: Callable[[Any], None] = lambda pedido: None) -> None:
        self._saida = saida
        self._ao_falhar = ao_falhar
        self._cond = threading.Condition()
        self._trava = threading.Lock()
        self._geracao = 0
        self._pressionadas: list[int] = []
        self._fila: deque[tuple[int, Acao, Any]] = deque()
        self._pendente: dict[TipoAcao, float] = {}
        self._teclas = ""
        self._ctrl_ate = 0.0
        self._ctrl_do_zoom = False
        self._abrindo = threading.Lock()
        self._fechar: Optional[threading.Event] = None

    def iniciar(self) -> None:
        with self._cond:
            if self._fechar is not None:
                return
            self._fechar = threading.Event()
            threading.Thread(
                target=self._rodar, args=(self._fechar,), name="AcenoAcoes", daemon=True).start()

    def executar(self, acao: Acao, pedido: Any = None) -> None:
        if acao.tipo not in (TipoAcao.ATALHO, TipoAcao.SEQUENCIA, TipoAcao.ABRIR):
            return
        with self._cond:
            if len(self._fila) >= FILA_MAXIMA:
                logger.warning("Ações demais na fila; uma foi descartada")
                return
            self._fila.append((self._geracao, acao, pedido))
            self._cond.notify()

    def continuar(self, tipo: TipoAcao, unidades: float, valor: str = "") -> None:
        with self._cond:
            if tipo is TipoAcao.TECLAS and valor != self._teclas:
                self._teclas = valor
                self._pendente.pop(tipo, None)
            self._pendente[tipo] = self._pendente.get(tipo, 0.0) + unidades
            self._cond.notify()

    def fim_continuo(self) -> None:
        with self._cond:
            self._pendente.clear()
        with self._trava:
            self._soltar_ctrl()

    def soltar(self) -> None:
        with self._cond:
            self._fila.clear()
            self._pendente.clear()
        with self._trava:
            self._geracao += 1
            self._ctrl_do_zoom = False
            while self._pressionadas:
                self._subir(self._pressionadas[-1])

    def fechar(self) -> None:
        self.soltar()
        with self._cond:
            if self._fechar is not None:
                self._fechar.set()
                self._fechar = None
            self._cond.notify_all()

    def _rodar(self, fechar: threading.Event) -> None:
        ultimo = time.perf_counter()
        while True:
            with self._cond:
                if not (self._fila or self._pendente or self._ctrl_do_zoom or fechar.is_set()):
                    self._cond.wait()
                    ultimo = time.perf_counter()
                if fechar.is_set():
                    return
                tarefa = self._fila.popleft() if self._fila else None
            try:
                if tarefa is not None:
                    self._fazer(*tarefa)
                else:
                    agora = time.perf_counter()
                    self.passo(min(0.05, agora - ultimo), agora)
                    ultimo = agora
                    time.sleep(PASSO)
            except Exception as erro:
                logger.warning("Ação falhou: %s", type(erro).__name__)
                self.soltar()
                if tarefa is not None:
                    self._ao_falhar(tarefa[2])

    def passo(self, dt: float, agora: float) -> None:
        with self._cond:
            partes = []
            teclas = self._teclas
            for tipo, falta in list(self._pendente.items()):
                if tipo is TipoAcao.VOLUME:
                    parte = math.trunc(falta / RODA) * RODA
                    if parte == 0:
                        continue
                elif tipo in (TipoAcao.RODA, TipoAcao.TECLAS):
                    if abs(falta) < RODA:
                        continue
                    parte = math.copysign(RODA, falta)
                else:
                    parte = falta * (1.0 - math.exp(-dt / SUAVIZAR))
                    if abs(parte) < MENOR_ENVIO:
                        parte = math.copysign(min(MENOR_ENVIO, abs(falta)), falta)
                    parte = math.trunc(parte)
                resto = falta - parte
                if abs(resto) < 1.0:
                    del self._pendente[tipo]
                else:
                    self._pendente[tipo] = resto
                if parte:
                    partes.append((tipo, int(parte)))
            geracao = self._geracao
        with self._trava:
            if geracao != self._geracao:
                return
            for tipo, parte in partes:
                if tipo is TipoAcao.TECLAS:
                    continue
                if tipo is TipoAcao.VOLUME:
                    codigo = self._saida.codigos(["volumeup" if parte > 0 else "volumedown"])[0]
                    for _ in range(abs(parte) // RODA):
                        self._descer(codigo)
                        self._subir(codigo)
                    continue
                if tipo is TipoAcao.ZOOM:
                    if not self._ctrl_do_zoom:
                        self._descer(CTRL)
                        self._ctrl_do_zoom = True
                    self._ctrl_ate = agora + SEGURAR_CTRL
                elif tipo is TipoAcao.RODA:
                    self._soltar_ctrl()
                self._saida.roda(parte)
            if self._ctrl_do_zoom and agora > self._ctrl_ate:
                self._soltar_ctrl()
        for tipo, parte in partes:
            if tipo is TipoAcao.TECLAS:
                with self._trava:
                    self._soltar_ctrl()
                self._apertar(self._saida.codigos(ler_par(teclas)[0 if parte > 0 else 1]), geracao)

    def _fazer(self, geracao: int, acao: Acao, pedido: Any) -> None:
        with self._trava:
            self._soltar_ctrl()
        if acao.tipo is TipoAcao.ABRIR:
            self._abrir(acao.valor, pedido)
            return
        passos = (
            (ler_atalho(acao.valor),) if acao.tipo is TipoAcao.ATALHO else ler_sequencia(acao.valor))
        for i, passo in enumerate(passos):
            if i:
                time.sleep(ENTRE_PASSOS)
            if not self._apertar(self._saida.codigos(passo), geracao):
                return

    def _apertar(self, codigos: list[int], geracao: int) -> bool:
        try:
            for codigo in codigos:
                with self._trava:
                    if geracao != self._geracao:
                        return False
                    self._descer(codigo)
            time.sleep(SEGURAR_TECLA)
        finally:
            with self._trava:
                for codigo in reversed(codigos):
                    if codigo in self._pressionadas and geracao == self._geracao:
                        self._subir(codigo)
        return True

    def _descer(self, codigo: int) -> None:
        self._pressionadas.append(codigo)
        self._saida.tecla(codigo, True)

    def _subir(self, codigo: int) -> None:
        self._pressionadas.remove(codigo)
        self._saida.tecla(codigo, False)

    def _soltar_ctrl(self) -> None:
        if self._ctrl_do_zoom:
            self._ctrl_do_zoom = False
            if CTRL in self._pressionadas:
                self._subir(CTRL)

    def _abrir(self, destino: str, pedido: Any) -> None:
        from .armazenamento import validar_destino

        destino = validar_destino(destino)
        if not self._abrindo.acquire(blocking=False):
            return

        def abrir() -> None:
            try:
                self._saida.abrir(destino)
            except Exception as erro:
                logger.warning("Não foi possível abrir: %s", type(erro).__name__)
                if getattr(erro, "winerror", None) != CANCELADO:
                    self._ao_falhar(pedido)
            finally:
                self._abrindo.release()

        threading.Thread(target=abrir, name="AcenoAbrir", daemon=True).start()
