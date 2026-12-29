from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .. import NOME
from ..contratos import Estado, Situacao
from ..textos import t
from . import icones, ponte


class Bandeja(QObject):
    abrir = Signal()
    sair = Signal()

    def __init__(self, controle, pai=None):
        super().__init__(pai)
        self.controle = controle
        self._ao_clicar_aviso = self.abrir.emit
        self.menu = QMenu()
        self.menu.addAction(t("bandeja.abrir"), self.abrir.emit)
        self.alternar = self.menu.addAction("", controle.alternar)
        self.menu.addSeparator()
        self.menu.addAction(t("bandeja.sair"), self.sair.emit)
        self.icone = QSystemTrayIcon(icones.do_programa(), self)
        self.icone.setContextMenu(self.menu)
        self.icone.activated.connect(self._ativado)
        self.icone.messageClicked.connect(lambda: self._ao_clicar_aviso())
        self._apagado = False
        controle.estado_mudou.connect(self.receber)
        self.receber(controle.estado)

    @staticmethod
    def disponivel() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def mostrar(self) -> None:
        self.icone.show()

    def esconder(self) -> None:
        self.icone.hide()

    def _ativado(self, motivo) -> None:
        if motivo in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.abrir.emit()

    def receber(self, estado: Estado) -> None:
        chave = "ligar" if not self.controle.ligado or estado.situacao is Situacao.ERRO else \
            "retomar" if self.controle.pausado else "pausar"
        if self.alternar.text() != t(f"menu.{chave}"):
            self.alternar.setText(t(f"menu.{chave}"))
        perfil = ponte.perfil_por_id(self.controle.config, estado.perfil).nome
        dica = f"{NOME}: {t(f'situacao.{estado.situacao.value}', perfil=perfil)}"
        if dica != self.icone.toolTip():
            self.icone.setToolTip(dica)
        apagado = estado.situacao not in (Situacao.ATIVO, Situacao.INICIANDO)
        if apagado != self._apagado:
            self._apagado = apagado
            self.icone.setIcon(icones.do_programa(apagado))

    def avisar_que_continua(self) -> None:
        if not self.controle.config.ajustes.aviso_bandeja_visto:
            self.controle.ajustar(aviso_bandeja_visto=True)
            self._ao_clicar_aviso = self.abrir.emit
            self.icone.showMessage(t("bandeja.aviso.titulo"), t("bandeja.aviso"), icones.do_programa(), 6000)

    def avisar_versao(self, versao, ao_clicar) -> None:
        self._ao_clicar_aviso = ao_clicar
        self.icone.showMessage(NOME, t("bandeja.nova_versao", versao=versao.numero), icones.do_programa(), 8000)
