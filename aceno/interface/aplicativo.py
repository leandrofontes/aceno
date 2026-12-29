from __future__ import annotations

import logging

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ..contratos import Situacao
from ..textos import t
from . import atualizador, controle as c, ponte
from .bandeja import Bandeja
from .caminhos import CONGELADO
from .componentes import botao, rotulo
from .folha import Folha
from .indicador import Indicador
from .janela import Janela
from .mao_3d import Mao3D

ESPERA_ATUALIZACAO_MS = 6000


class Aplicativo:
    def __init__(self, app: QApplication, *, demo: bool = False, na_bandeja: bool = False, config=None, motor=None,
                 salvar=ponte.salvar, liberar_instancia=lambda: None, **para_janela):
        self.app = app
        self._liberar_instancia = liberar_instancia
        self._saindo = False
        if demo:
            from .motor_falso import MotorFalso
            config = config or ponte.config_padrao()
            config.ajustes.tutorial_visto = True
            motor = motor or MotorFalso(config)
            salvar = _nao_salvar
        config = config or ponte.carregar()
        self.controle = c.Controle(config, motor or ponte.criar_motor(config), salvar)
        self.tem_bandeja = Bandeja.disponivel()
        self.janela = Janela(self.controle, lambda: self.tem_bandeja and not self._saindo, **para_janela)
        self.indicador = Indicador(self.controle)
        self.bandeja = Bandeja(self.controle)
        self.mao_3d = Mao3D()

        app.setQuitOnLastWindowClosed(not self.tem_bandeja)
        app.aboutToQuit.connect(self.encerrar)
        self.bandeja.abrir.connect(self.abrir)
        self.bandeja.sair.connect(self.sair)
        self.janela.visibilidade_mudou.connect(self.ajustar_ritmo)
        self.janela.escondida.connect(self.bandeja.avisar_que_continua)
        self.janela.ajustes.nova_versao.connect(self._avisar_versao)
        self.janela.ajustes.reabrir.connect(self.reabrir)
        self.controle.config_mudou.connect(self._config_mudou)
        self.controle.estado_mudou.connect(self._estado_mudou)

        if self.tem_bandeja:
            self.bandeja.mostrar()
        ajustes = config.ajustes
        if not ajustes.tutorial_visto:
            self.janela.abrir_tutorial()
        elif ajustes.iniciar_ligado:
            self.controle.ligar()
        if not (na_bandeja and self.tem_bandeja and ajustes.tutorial_visto):
            self.janela.mostrar()
        self.controle.comecar()
        self._config_mudou()
        self._espera = QTimer(singleShot=True, interval=ESPERA_ATUALIZACAO_MS)
        self._espera.timeout.connect(lambda: self.janela.ajustes.procurar_versao(silencioso=True))
        if ajustes.procurar_atualizacao and not demo:
            self._espera.start()
        if CONGELADO:
            atualizador.limpar_sobras()

    def ajustar_ritmo(self) -> None:
        ajustes = self.controle.config.ajustes
        com_camera = self.controle.ligado and self.controle.estado.situacao not in (Situacao.SEM_CAMERA, Situacao.ERRO)
        if self.janela.isVisible() and not self.janela.isMinimized():
            self.controle.definir_ritmo(c.RITMO_VISIVEL if com_camera else c.RITMO_SEM_CAMERA)
        elif ajustes.mao_3d and com_camera and not self.controle.pausado:
            self.controle.definir_ritmo(c.RITMO_VISIVEL)
        elif ajustes.mostrar_indicador and self.controle.ligado:
            self.controle.definir_ritmo(c.RITMO_INDICADOR)
        else:
            self.controle.definir_ritmo(c.RITMO_ESCONDIDO)

    def _config_mudou(self) -> None:
        ajustes = self.controle.config.ajustes
        self.mao_3d.definir_ligada(ajustes.mao_3d)
        if self.indicador.isVisible():
            self.indicador.posicionar()
        self.ajustar_ritmo()

    def _estado_mudou(self, estado) -> None:
        if self.controle.config.ajustes.mao_3d:
            self.mao_3d.atualizar(estado)
        self.ajustar_ritmo()

    def abrir(self) -> None:
        self.janela.mostrar()

    def _avisar_versao(self, versao) -> None:
        def ver():
            self.janela.mostrar()
            self.janela.ir_para("ajustes")
        if self.janela.isVisible():
            if self.janela.pilha.currentWidget() is not self.janela.ajustes:
                self.janela.avisar(t("atualizar.nova", versao=versao.numero), acao=t("menu.ajustes"), fazer=ver)
        else:
            self.bandeja.avisar_versao(versao, ver)

    def reabrir(self, programa) -> None:
        self.controle.gravar_ja()
        self._liberar_instancia()
        try:
            atualizador.abrir_programa(programa)
        except OSError:
            logging.getLogger(__name__).exception("a versão nova não abriu")
            self._avisar_que_nao_abriu()
        else:
            self.sair()

    def _avisar_que_nao_abriu(self) -> None:
        self.janela.mostrar()
        folha = Folha(self.janela, t("atualizar.nao_abriu.titulo"), 460)
        folha.conteudo.addWidget(rotulo(t("atualizar.nao_abriu"), "apagado", quebra=True))
        folha.rodape(botao(t("atualizar.fechar"), folha.accept, "principal"))
        folha.finished.connect(self.sair)
        folha.abrir()

    def sair(self) -> None:
        self._saindo = True
        self._fechar_tudo()

    def _fechar_tudo(self) -> None:
        try:
            self.encerrar()
        finally:
            self.app.quit()

    def encerrar(self) -> None:
        if getattr(self, "_encerrado", False):
            return
        self._encerrado = True
        self._espera.stop()
        self.janela.hide()
        self.indicador.hide()
        self.bandeja.esconder()
        self.mao_3d.fechar()
        self.controle.encerrar()


def _nao_salvar(_config) -> None:
    pass
