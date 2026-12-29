from __future__ import annotations

import ctypes
import webbrowser

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QStackedLayout, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import APOIO, NOME
from ..contratos import Estado, Situacao
from ..textos import explicar_falha, t, titulo_da_janela
from . import icones, ponte, tema
from .componentes import Aviso, botao, coluna, painel, rotulo, trocar_icone
from .telas.ajustes import Ajustes
from .telas.calibracao import Calibracao
from .telas.gestos import Gestos
from .telas.inicio import Inicio
from .telas.perfis import Perfis
from .tutorial import Tutorial

MENU = (("inicio", "inicio"), ("gestos", "mao"), ("perfis", "perfis"), ("calibracao", "calibracao"),
        ("ajustes", "ajustes"))


PREFERIDO = QSize(1360, 860)
MINIMO = QSize(900, 500)
_MOLDURA = QSize(16, 40)


def tamanho_inicial(livre: QSize) -> tuple[QSize, bool]:
    cabe = livre - _MOLDURA
    if PREFERIDO.width() <= cabe.width() and PREFERIDO.height() <= cabe.height():
        return PREFERIDO, False
    return PREFERIDO.boundedTo(cabe).expandedTo(MINIMO.boundedTo(cabe)), True


class _Fundo(QWidget):
    def __init__(self):
        super().__init__()
        self._imagem: QPixmap | None = None

    def paintEvent(self, evento):
        dpr = self.devicePixelRatioF()
        tamanho = self.size() * dpr
        if self._imagem is None or self._imagem.size() != tamanho:
            self._imagem = QPixmap(tamanho)
            self._imagem.setDevicePixelRatio(dpr)
            p = QPainter(self._imagem)
            tema.pintar_fundo(p, self.width(), self.height())
            p.end()
        p = QPainter(self)
        p.setClipRegion(evento.region())
        p.drawPixmap(0, 0, self._imagem)


class Janela(QMainWindow):
    visibilidade_mudou = Signal()
    escondida = Signal()

    def __init__(self, controle, pode_esconder=lambda: True, abrir_pagina=webbrowser.open, **para_ajustes):
        super().__init__()
        self.controle = controle
        self._pode_esconder = pode_esconder
        self.setWindowTitle(titulo_da_janela())
        self.setWindowIcon(icones.do_programa())
        self.setMinimumSize(MINIMO)
        tamanho, self._maximizar = tamanho_inicial(self.screen().availableGeometry().size())
        self.resize(tamanho)

        fundo = _Fundo()
        self.setCentralWidget(fundo)
        self._camadas = QStackedLayout(fundo)
        principal = QWidget()
        self._camadas.addWidget(principal)
        h = QHBoxLayout(principal)
        h.setContentsMargins(16, 16, 18, 18)
        h.setSpacing(20)
        self.menu = self._montar_menu(abrir_pagina)
        h.addWidget(self.menu)
        self.pilha = QStackedWidget()
        h.addWidget(self.pilha, 1)
        self.inicio = Inicio(controle, self)
        self.gestos = Gestos(controle, self)
        self.perfis = Perfis(controle, self)
        self.calibracao = Calibracao(controle, self)
        self.ajustes = Ajustes(controle, self, abrir_pagina=abrir_pagina, **para_ajustes)
        for nome, _ in MENU:
            self.pilha.addWidget(getattr(self, nome))
        self.tutorial = Tutorial(controle)
        self.tutorial.terminou.connect(self._fechar_tutorial)
        self._camadas.addWidget(self.tutorial)
        self.aviso = Aviso(fundo)

        controle.estado_mudou.connect(self._receber)
        controle.config_mudou.connect(self._config_mudou)
        controle.falha_ao_salvar.connect(lambda: self.avisar(t("geral.falha_ao_salvar"), erro=True))
        controle.falhou.connect(lambda d: self.avisar(". ".join(explicar_falha(d.acao)) + ".", erro=True))
        self.ir_para("inicio")
        self._receber(controle.estado)

    def _montar_menu(self, abrir_pagina) -> QWidget:
        menu = QWidget()
        menu.setAccessibleName(t("menu.nome"))
        menu.setFixedWidth(200)
        c = coluna(6, (0, 10, 0, 0))
        menu.setLayout(c)
        topo = QHBoxLayout()
        topo.setContentsMargins(10, 0, 0, 20)
        topo.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icones.do_programa().pixmap(QSize(36, 36)))
        nome = rotulo(NOME)
        nome.setFont(tema.fonte(22, 500, titulo=True))
        nome.setStyleSheet(f'font-family: "{tema.TITULO_FONTE}"; font-size: 22px; font-weight: 500;')
        topo.addWidget(logo)
        topo.addWidget(nome, 1)
        c.addLayout(topo)
        self._grupo = QButtonGroup(self)
        self._botoes = {}
        for i, (chave, icone) in enumerate(MENU, 1):
            b = botao(t(f"menu.{chave}"), lambda n=chave: self.ir_para(n), "menu", icone, tema.APAGADO)
            b.setCheckable(True)
            self._grupo.addButton(b)
            self._botoes[chave] = (b, icone)
            c.addWidget(b)
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, lambda n=chave: self.no_tutorial or self.ir_para(n))
        c.addStretch(1)
        cartao = painel("cartao")
        d = QVBoxLayout(cartao)
        d.setContentsMargins(12, 12, 12, 12)
        d.setSpacing(10)
        self.situacao = rotulo("", "pequeno", quebra=True)
        self.alternar = botao("", self.controle.alternar)
        d.addWidget(self.situacao)
        d.addWidget(self.alternar)
        c.addWidget(cartao)
        c.addWidget(botao(t("menu.apoiar"), lambda: abrir_pagina(APOIO), "apoio", "apoio", tema.COBRE))
        return menu

    def ir_para(self, nome: str) -> None:
        tela = getattr(self, nome)
        atual = self.pilha.currentWidget()
        if atual is not tela and hasattr(atual, "sair"):
            atual.sair()
        self.pilha.setCurrentWidget(tela)
        for chave, (b, icone) in self._botoes.items():
            b.setChecked(chave == nome)
            trocar_icone(b, icone, tema.CIANO if chave == nome else tema.APAGADO)
        tela.entrar()
        tela.receber(self.controle.estado)

    def abrir_gestos(self, perfil: str) -> None:
        self.ir_para("gestos")
        self.gestos.escolher_perfil(perfil)

    def _receber(self, estado: Estado) -> None:
        if self.controle.simulando:
            texto = t("situacao.simulando")
        else:
            perfil = ponte.perfil_por_id(self.controle.config, estado.perfil).nome
            texto = t(f"situacao.{estado.situacao.value}", perfil=perfil)
        if texto != self.situacao.text():
            self.situacao.setText(texto)
        chave = "ligar" if not self.controle.ligado or estado.situacao is Situacao.ERRO else \
            "retomar" if self.controle.pausado else "pausar"
        if self.alternar.text() != t(f"menu.{chave}"):
            self.alternar.setText(t(f"menu.{chave}"))
            trocar_icone(self.alternar, "pausar" if chave == "pausar" else "ligar", tema.CIANO)
        if not self.isVisible() or self.isMinimized():
            return
        if self.no_tutorial:
            self.tutorial.receber(estado)
        else:
            self.pilha.currentWidget().receber(estado)

    def _config_mudou(self) -> None:
        self.pilha.currentWidget().atualizar()

    def avisar(self, texto: str, erro: bool = False, acao: str = "", fazer=None) -> None:
        self.aviso.mostrar(texto, erro, acao, fazer)

    @property
    def no_tutorial(self) -> bool:
        return self._camadas.currentWidget() is self.tutorial

    def abrir_tutorial(self) -> None:
        self.pilha.currentWidget().sair()
        self._camadas.setCurrentWidget(self.tutorial)
        self.tutorial.comecar()

    def _fechar_tutorial(self) -> None:
        self._camadas.setCurrentIndex(0)
        self.ir_para("inicio")

    def mostrar(self) -> None:
        if self._maximizar:
            self._maximizar = False
            self.setWindowState(self.windowState() | Qt.WindowMaximized)
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def showEvent(self, evento):
        super().showEvent(evento)
        self._escurecer_moldura()
        self.visibilidade_mudou.emit()

    def hideEvent(self, evento):
        super().hideEvent(evento)
        self.visibilidade_mudou.emit()

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if evento.type() == QEvent.WindowStateChange:
            self.visibilidade_mudou.emit()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if self.aviso.isVisible():
            self.aviso.posicionar()

    def closeEvent(self, evento):
        if not self._pode_esconder():
            evento.accept()
            return
        evento.ignore()
        if self.no_tutorial:
            self.tutorial.sair()
        else:
            self.pilha.currentWidget().sair()
        self.hide()
        self.escondida.emit()

    def keyPressEvent(self, evento):
        if evento.key() == Qt.Key_Escape and self.no_tutorial:
            self.tutorial.sair()
        super().keyPressEvent(evento)

    def _escurecer_moldura(self) -> None:
        try:
            alca = int(self.winId())
            definir = ctypes.windll.dwmapi.DwmSetWindowAttribute
            for atributo, valor in ((20, 1), (35, 0x001B140C)):
                definir(ctypes.c_void_p(alca), atributo, ctypes.byref(ctypes.c_int(valor)), 4)
        except (AttributeError, OSError):
            pass
