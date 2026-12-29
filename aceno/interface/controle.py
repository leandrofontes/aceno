from __future__ import annotations

import copy
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from ..contratos import Config, Estado, Modo, Situacao
from . import ponte
from .trabalho import Fila

RITMO_VISIVEL = 33
RITMO_INDICADOR = 80
RITMO_SEM_CAMERA = 100
RITMO_ESCONDIDO = 1000
_ESPERA_MS = 350
_NOVA_TENTATIVA_MS = 4000


class Controle(QObject):
    config_mudou = Signal()
    estado_mudou = Signal(object)
    disparou = Signal(object)
    falhou = Signal(object)
    simulacao_mudou = Signal(bool)
    falha_ao_salvar = Signal()

    def __init__(self, config: Config, motor, salvar: Callable[[Config], None] = ponte.salvar, pai=None):
        super().__init__(pai)
        self.config = config
        self.motor = motor
        self._salvar = salvar
        self._fila = Fila()
        self._visto: Optional[int] = None
        self._falha_vista: Optional[int] = None
        self._simulando: list[object] = []
        self._antes_de_simular: Optional[Situacao] = None
        self._ligado = False
        self._pausado = False
        self.estado = Estado()

        self._relogio = QTimer(self)
        self._relogio.timeout.connect(self.consultar)
        self._relogio.setInterval(RITMO_VISIVEL)
        self._espera = QTimer(self, singleShot=True)
        self._espera.timeout.connect(self.gravar_ja)
        self._sujo = False
        self._preso = False

    def alterar(self, mudanca: Callable[[Config], None], adiar: bool = False) -> None:
        mudanca(self.config)
        self._sujo = True
        if adiar:
            self._espera.start(_ESPERA_MS)
        else:
            self.gravar_ja()
        self.config_mudou.emit()

    def ajustar(self, adiar: bool = False, **campos) -> None:
        def mudar(config):
            for campo, valor in campos.items():
                setattr(config.ajustes, campo, valor)
        self.alterar(mudar, adiar)

    def gravar_ja(self) -> None:
        self._espera.stop()
        if not self._sujo:
            return
        self._sujo = False
        self.motor.aplicar(self.config)
        try:
            self._salvar(self.config)
        except OSError:
            self._sujo = True
            self._espera.start(_NOVA_TENTATIVA_MS)
            if not self._preso:
                self._preso = True
                self.falha_ao_salvar.emit()
        else:
            self._preso = False

    def copia(self) -> Config:
        return copy.deepcopy(self.config)

    @property
    def ligado(self) -> bool:
        return self._ligado

    @property
    def pausado(self) -> bool:
        return self._pausado

    def comecar(self) -> None:
        self._relogio.start()

    def definir_ritmo(self, ms: int) -> None:
        if self._relogio.interval() != ms:
            self._relogio.setInterval(ms)

    def ligar(self) -> None:
        self._ligado, self._pausado = True, False
        self._fila.pedir(self.motor.iniciar)
        self._fila.pedir(lambda: self.motor.pausar(False))

    def desligar(self) -> None:
        self._ligado, self._pausado = False, False
        self._fila.pedir(self.motor.parar)

    def pausar(self, sim: bool) -> None:
        self._pausado = sim
        self._fila.pedir(lambda: self.motor.pausar(sim))

    def alternar(self) -> None:
        if not self._ligado or self.estado.situacao is Situacao.ERRO:
            self.ligar()
        else:
            self.pausar(not self._pausado)

    @property
    def simulando(self) -> bool:
        return bool(self._simulando)

    def entrar_simulacao(self, dono: object, perfil: Optional[str] = None) -> None:
        if dono not in self._simulando:
            self._simulando.append(dono)
        if len(self._simulando) == 1 and self._antes_de_simular is None:
            self._antes_de_simular = (Situacao.PARADO if not self._ligado else
                                      Situacao.PAUSADO if self._pausado else Situacao.ATIVO)
            self._fila.pedir(lambda: self.motor.simular(True))
            if self._antes_de_simular is not Situacao.ATIVO:
                self.ligar()
            self.simulacao_mudou.emit(True)
        self.motor.fixar_perfil(perfil)

    def sair_simulacao(self, dono: object, ficar_ligado: bool = False) -> None:
        if dono not in self._simulando:
            return
        self._simulando.remove(dono)
        if self._simulando:
            return
        self.motor.fixar_perfil(None)
        antes, self._antes_de_simular = self._antes_de_simular, None
        if not ficar_ligado and antes is Situacao.PARADO:
            self.desligar()
        elif not ficar_ligado and antes is Situacao.PAUSADO:
            self.pausar(True)
        self._fila.pedir(lambda: self.motor.simular(False))
        self.simulacao_mudou.emit(False)

    def consultar(self) -> None:
        estado = self.motor.estado()
        self.estado = estado
        disparo = estado.ultimo_disparo
        numero = disparo.numero if disparo else 0
        if self._visto is not None and numero > self._visto and disparo:
            self.disparou.emit(disparo)
        self._visto = numero
        falha = estado.ultima_falha
        numero = falha.numero if falha else 0
        if self._falha_vista is not None and falha and numero != self._falha_vista:
            self.falhou.emit(falha)
        self._falha_vista = numero
        self.estado_mudou.emit(estado)

    def encerrar(self) -> None:
        self._relogio.stop()
        self.gravar_ja()
        self._espera.stop()
        self._fila.pedir(self.motor.parar)
        self._fila.encerrar()


__all__ = ["Controle", "Modo", "RITMO_VISIVEL", "RITMO_INDICADOR", "RITMO_SEM_CAMERA", "RITMO_ESCONDIDO"]
