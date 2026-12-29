from __future__ import annotations

import math
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QWidget

from ..contratos import Estado, Modo, Situacao
from ..textos import t
from . import icones
from .componentes import botao, coluna, linha, painel, rotulo
from .palco import Palco
from .telas.calibracao import ContadorDePincas
from .tema import CIANO, COBRE, cor, fonte

ALVOS = ((-0.42, -0.26), (0.44, -0.20), (0.02, 0.36))
RAIO_DO_ALVO = 0.17
CLIQUES = 2
ROLAGEM = 0.9
PASSOS = 5


class _Pagina(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumWidth(170)
        self.setMaximumWidth(260)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.posicao = 0.0

    def rolar(self, delta: float) -> None:
        self.posicao = max(0.0, min(1.0, self.posicao + delta))
        self.update()

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(cor("#aad2e6", 0.2), 1.2))
        p.setBrush(cor("#a0c8dc", 0.05))
        p.drawRoundedRect(area, 14, 14)
        dentro = area.adjusted(18, 14, -26, -14)
        p.setClipRect(dentro)
        p.setPen(Qt.NoPen)
        y = dentro.top() - self.posicao * dentro.height() * 1.6
        larguras = (0.55, 0.96, 0.9, 0.72, 0.0, 1.0, 0.0, 0.94, 0.98, 0.6)
        for i in range(60):
            f = larguras[i % len(larguras)]
            if i % 10 == 0:
                p.setBrush(cor(CIANO, 0.55))
                p.drawRoundedRect(QRectF(dentro.left(), y, dentro.width() * f, 11), 5, 5)
                y += 26
            elif i % 10 == 5:
                p.setBrush(cor(CIANO, 0.12))
                p.drawRoundedRect(QRectF(dentro.left(), y, dentro.width(), 74), 8, 8)
                y += 74
            else:
                if f:
                    p.setBrush(cor("#dcebf1", 0.22))
                    p.drawRoundedRect(QRectF(dentro.left(), y, dentro.width() * f, 6), 3, 3)
                y += 17
        p.setClipping(False)
        trilho = QRectF(area.right() - 14, area.top() + 14, 5, area.height() - 28)
        p.setBrush(cor("#aad2e6", 0.12))
        p.drawRoundedRect(trilho, 2.5, 2.5)
        altura = trilho.height() * 0.3
        p.setBrush(cor(COBRE, 0.95))
        p.drawRoundedRect(QRectF(trilho.left(), trilho.top() + (trilho.height() - altura) * self.posicao, 5, altura),
                          2.5, 2.5)


class _Pontos(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(PASSOS * 22, 12)
        self.passo = 0

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        x = 0.0
        for i in range(PASSOS):
            largura = 24 if i == self.passo else 8
            p.setBrush(cor(CIANO, 1.0 if i == self.passo else 0.55 if i < self.passo else 0.2))
            p.drawRoundedRect(QRectF(x, 2, largura, 8), 4, 4)
            x += largura + 8


class Tutorial(QWidget):
    terminou = Signal()

    def __init__(self, controle, relogio=time.perf_counter):
        super().__init__()
        self.controle = controle
        self.passo = 0
        self._feitos: set[int] = set()
        self._contador = ContadorDePincas()
        self._mao_y: float | None = None
        self._rolado = 0.0
        self._completo = False
        self._seguir = QTimer(self, singleShot=True, interval=1300)
        self._seguir.timeout.connect(self.proximo)

        fora = coluna(0, (28, 20, 28, 24))
        self.setLayout(fora)
        logo = QLabel()
        logo.setPixmap(icones.do_programa().pixmap(QSize(34, 34)))
        self.contagem = rotulo("", "pequeno")
        self.pular = botao(t("tutorial.pular"), self.sair, "leve")
        fora.addLayout(linha(logo, self.contagem, None, self.pular, espaco=14))
        meio = QHBoxLayout()
        meio.setSpacing(28)
        fora.addLayout(meio, 1)
        visual = QHBoxLayout()
        visual.setSpacing(24)
        self.palco = Palco(relogio=relogio)
        self.palco.setMinimumWidth(380)
        self.pagina = _Pagina()
        visual.addWidget(self.palco, 1)
        visual.addWidget(self.pagina)
        meio.addLayout(visual, 3)

        lado = coluna(16)
        lado.addStretch(1)
        self.titulo = rotulo("", "titulo", quebra=True)
        self.texto = rotulo("", "", quebra=True)
        self.texto.setFont(fonte(16))
        self.texto.setStyleSheet("font-size: 16px; color: #c4d3db;")
        lado.addWidget(self.titulo)
        lado.addWidget(self.texto)
        self.privacidade = painel("cartao")
        p = QHBoxLayout(self.privacidade)
        p.setContentsMargins(16, 14, 16, 14)
        p.setSpacing(14)
        escudo = QLabel()
        escudo.setPixmap(icones.simbolo("privacidade", CIANO, 28).pixmap(28, 28))
        p.addWidget(escudo, 0, Qt.AlignTop)
        p.addWidget(rotulo(t("tutorial.0.privacidade"), "", quebra=True), 1)
        lado.addWidget(self.privacidade)
        self.recado = rotulo("", "cobre", quebra=True)
        self.recado.setMinimumHeight(22)
        lado.addWidget(self.recado)
        self.principal = botao("", self.proximo, "principal")
        self.principal.setMinimumWidth(170)
        lado.addLayout(linha(self.principal, None))
        lado.addSpacing(8)
        self.pontos = _Pontos()
        lado.addWidget(self.pontos)
        lado.addStretch(1)
        meio.addLayout(lado, 2)

    def comecar(self) -> None:
        self.ir(0)
        self.principal.setFocus()

    def ir(self, passo: int) -> None:
        self._seguir.stop()
        self.passo = passo
        self._completo = False
        self._feitos.clear()
        self._contador = ContadorDePincas()
        self._mao_y, self._rolado = None, 0.0
        self.pagina.posicao = 0.4
        self.titulo.setText(t(f"tutorial.{passo}.titulo"))
        invertida = passo == 3 and self.controle.config.ajustes.inverter_rolagem
        self.texto.setText(t("tutorial.3.invertida" if invertida else f"tutorial.{passo}.texto"))
        self.contagem.setText(t("tutorial.passo", n=passo, total=PASSOS - 2) if 0 < passo < PASSOS - 1 else "")
        self.pular.setVisible(passo < PASSOS - 1)
        self.privacidade.setVisible(passo == 0)
        self.pagina.setVisible(passo == 3)
        self.recado.setText("" if passo in (0, PASSOS - 1) else t("tutorial.treino"))
        chave = {0: "tutorial.0.botao", PASSOS - 1: "tutorial.4.botao"}.get(passo, "tutorial.pular_passo")
        self.principal.setText(t(chave))
        self.principal.setProperty("tipo", "principal" if passo in (0, PASSOS - 1) else "")
        self.principal.style().polish(self.principal)
        self.palco.definir_gesto({0: "mover", 2: "clique", 3: "rolar", 4: "pausa"}.get(passo, ""))
        self.palco.definir_alvos([(x, y, False) for x, y in ALVOS] if passo == 1 else [])
        self.palco.definir_legenda("")
        self.pontos.passo = passo
        self.pontos.update()

    def proximo(self) -> None:
        if self.passo == 0:
            self.controle.entrar_simulacao(self)
        if self.passo >= PASSOS - 1:
            self._terminar(ligar=True)
        else:
            self.ir(self.passo + 1)

    def sair(self) -> None:
        self._terminar(ligar=False)

    def _terminar(self, ligar: bool) -> None:
        self._seguir.stop()
        self.controle.sair_simulacao(self, ficar_ligado=ligar)
        if ligar and not self.controle.ligado:
            self.controle.ligar()
        if not self.controle.config.ajustes.tutorial_visto:
            self.controle.ajustar(tutorial_visto=True)
        self.terminou.emit()

    def _passou(self) -> None:
        self._completo = True
        self.palco.piscar()
        self.recado.setText(t("tutorial.muito_bem"))
        self.principal.setText(t("tutorial.proximo"))
        self._seguir.start()

    def receber(self, estado: Estado) -> None:
        self.palco.definir_estado(estado if 0 < self.passo < PASSOS - 1 else Estado(ultimo_disparo=estado.ultimo_disparo))
        if not 0 < self.passo < PASSOS - 1 or self._completo:
            return
        viva = estado.situacao is Situacao.ATIVO and estado.maos
        if not viva:
            self._mao_y = None
            chave = "tutorial.procurando" if estado.situacao is Situacao.ATIVO else f"situacao.{estado.situacao.value}"
            self.palco.definir_legenda(t(chave))
            if self.passo == 2:
                self._contador.receber(estado)
            return
        getattr(self, f"_praticar_{self.passo}")(estado)

    def _praticar_1(self, _estado: Estado) -> None:
        ponto = self.palco.ponto_da_mao()
        if ponto:
            for i, (x, y) in enumerate(ALVOS):
                if math.dist(ponto, (x, y)) < RAIO_DO_ALVO:
                    self._feitos.add(i)
        self.palco.definir_alvos([(x, y, i in self._feitos) for i, (x, y) in enumerate(ALVOS)])
        self.palco.definir_legenda(t("tutorial.contagem", n=len(self._feitos), total=len(ALVOS)))
        if len(self._feitos) == len(ALVOS):
            self._passou()

    def _praticar_2(self, estado: Estado) -> None:
        if self._contador.receber(estado):
            self.palco.piscar()
        n = min(CLIQUES, self._contador.total)
        self.palco.definir_legenda(t("tutorial.contagem", n=n, total=CLIQUES))
        if n >= CLIQUES:
            self._passou()

    def _praticar_3(self, estado: Estado) -> None:
        if estado.modo is not Modo.TELA:
            self._mao_y = None
            self.palco.definir_legenda(t("gesto.rolar.dica"))
            return
        y = next((m for m in estado.maos if m.dominante), estado.maos[0]).pontos[9][1]
        if self._mao_y is not None:
            delta = (y - self._mao_y) * 2.2
            self._rolado += abs(delta)
            self.pagina.rolar(-delta if self.controle.config.ajustes.inverter_rolagem else delta)
        self._mao_y = y
        self.palco.definir_legenda("")
        if self._rolado >= ROLAGEM:
            self._passou()
