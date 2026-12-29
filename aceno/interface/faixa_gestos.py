from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QEasingCurve, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QFrame, QGridLayout, QScrollArea, QWidget

from ..textos import nome_gesto, t
from .componentes import botao_icone, limpar
from .pintura_mao import TOM_APAGADO, TOM_ESCOLHIDO, pintar_mao
from .posturas import CENTRO, do_modelo, extensao, postura
from .tema import APAGADO, CIANO_LINHA, INATIVO, TEXTO, cor, fonte

ALTURA = 100
LARGURA_MINIMA = 108
_ESPACO = 8


class CartaoDeGesto(QAbstractButton):
    def __init__(self, gesto: str, nome: str, modelo=None):
        super().__init__()
        self.gesto, self.nome, self._modelo = gesto, nome, modelo
        self.ligado = True
        self.setCheckable(True)
        self.setAccessibleName(nome)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(LARGURA_MINIMA)
        self.setFixedHeight(ALTURA)
        self._figuras: dict = {}

    def definir_ligado(self, ligado: bool) -> None:
        self.ligado = ligado
        self.setAccessibleDescription("" if ligado else t("gestos.desligado"))
        self.update()

    def _figura(self, escolhido: bool) -> QPixmap:
        dpr = self.devicePixelRatioF()
        chave = escolhido, dpr
        if chave not in self._figuras:
            imagem = QPixmap(round(96 * dpr), round(64 * dpr))
            imagem.setDevicePixelRatio(dpr)
            imagem.fill(Qt.transparent)
            p = QPainter(imagem)
            tom = TOM_ESCOLHIDO if escolhido else TOM_APAGADO
            if self._modelo:
                pontos, dedos = do_modelo(self._modelo)
            else:
                pontos, dedos = [(x - CENTRO[0], y - CENTRO[1]) for x, y in postura(self.gesto)], extensao(self.gesto)
            if self.gesto == "zoom":
                for lado in (-1, 1):
                    p.save()
                    p.translate(48 + lado * 19, 34)
                    p.scale(lado, 1)
                    pintar_mao(p, pontos, dedos, 0.155, tom, esqueleto=0)
                    p.restore()
            else:
                p.translate(48, 32)
                pintar_mao(p, pontos, dedos, 0.182, tom, esqueleto=0)
            p.end()
            self._figuras[chave] = imagem
        return self._figuras[chave]

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        escolhido, sobre = self.isChecked(), self.underMouse()
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(cor(CIANO_LINHA, 0.95) if escolhido else cor("#aad2e6", 0.24 if sobre else 0.13), 1.2))
        p.setBrush(cor(CIANO_LINHA, 0.14) if escolhido else cor("#a0c8dc", 0.09 if sobre else 0.05))
        p.drawRoundedRect(area, 12, 12)
        if self.property("foco"):
            p.setPen(QPen(cor("#ffffff", 0.9), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(area.adjusted(2, 2, -2, -2), 10, 10)
        p.setOpacity(1.0 if self.ligado or escolhido else 0.45)
        p.drawPixmap(round((self.width() - 96) / 2), 5, self._figura(escolhido))
        p.setOpacity(1.0)
        f = fonte(12, 500 if escolhido else 400)
        p.setFont(f)
        p.setPen(cor("#ffffff" if escolhido else TEXTO if self.ligado else INATIVO))
        linha_de_texto = QRectF(4, ALTURA - 32, self.width() - 8, 28)
        p.drawText(linha_de_texto, Qt.AlignCenter | Qt.TextWordWrap, self.nome)
        if not self.ligado:
            p.setPen(QPen(cor(APAGADO, 0.8), 1.4, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            x = self.width() - 16
            p.drawEllipse(QRectF(x - 5, 9, 10, 10))
            p.drawLine(round(x - 3), 17, round(x + 3), 11)

    def enterEvent(self, _evento):
        self.update()

    def leaveEvent(self, _evento):
        self.update()


class _Trilho(QScrollArea):
    def wheelEvent(self, evento):
        barra = self.horizontalScrollBar()
        if barra.maximum() == 0:
            evento.ignore()
            return
        delta = evento.angleDelta().y() or evento.angleDelta().x()
        barra.setValue(barra.value() - delta)


class _Sombra(QWidget):
    def __init__(self, pai, esquerda: bool):
        super().__init__(pai)
        self.esquerda = esquerda
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _evento):
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0 if self.esquerda else 1, cor("#0b151c", 0.96))
        g.setColorAt(0.5, cor("#0b151c", 0.8))
        g.setColorAt(1 if self.esquerda else 0, cor("#0b151c", 0))
        QPainter(self).fillRect(self.rect(), g)


class FaixaDeGestos(QWidget):
    escolhido = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAccessibleName(t("gestos.lista"))
        self._cartoes: dict[str, CartaoDeGesto] = {}
        self._assinatura = None
        self._fileiras = 0
        self._visivel = ""
        self._trilho = _Trilho(self)
        self._trilho.setFrameShape(QFrame.NoFrame)
        self._trilho.setWidgetResizable(True)
        self._trilho.setFocusPolicy(Qt.NoFocus)
        self._trilho.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._trilho.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._dentro = QWidget()
        self._grade = QGridLayout(self._dentro)
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(_ESPACO)
        self._trilho.setWidget(self._dentro)
        self._grupo = QButtonGroup(self)
        self._sombras = _Sombra(self, True), _Sombra(self, False)
        self._setas = (botao_icone("seta_esquerda", t("gestos.anteriores"), lambda: self._andar(-1), TEXTO),
                       botao_icone("seta_direita", t("gestos.proximos"), lambda: self._andar(1), TEXTO))
        for s in self._setas:
            s.setParent(self)
        self._anima = QPropertyAnimation(self._trilho.horizontalScrollBar(), b"value", self, duration=220,
                                         easingCurve=QEasingCurve.OutCubic)
        self._trilho.horizontalScrollBar().valueChanged.connect(lambda _: self._mostrar_setas())
        self._trilho.horizontalScrollBar().rangeChanged.connect(lambda *_: self._mudou_espaco())
        self.definir_fileiras(1)

    def definir_fileiras(self, n: int) -> None:
        if n != self._fileiras:
            self._fileiras = n
            self.setFixedHeight(n * ALTURA + (n - 1) * _ESPACO)
            self._distribuir()

    def preencher(self, ids: list[str], proprios) -> None:
        assinatura = [(i, nome_gesto(i, proprios)) for i in ids]
        if assinatura == self._assinatura:
            return
        self._assinatura = assinatura
        for cartao in self._cartoes.values():
            self._grupo.removeButton(cartao)
        limpar(self._grade)
        self._cartoes = {}
        modelos = {g.id: g.modelo for g in proprios}
        for gesto, nome in assinatura:
            cartao = CartaoDeGesto(gesto, nome, modelos.get(gesto))
            cartao.clicked.connect(lambda _=False, g=gesto: self.escolhido.emit(g))
            cartao.installEventFilter(self)
            self._grupo.addButton(cartao)
            self._cartoes[gesto] = cartao
        self._distribuir()

    def _distribuir(self) -> None:
        cartoes = list(self._cartoes.values())
        for c in cartoes:
            self._grade.removeWidget(c)
        for i in range(self._grade.columnCount()):
            self._grade.setColumnStretch(i, 0)
        colunas = max(1, math.ceil(len(cartoes) / max(1, self._fileiras)))
        for i, c in enumerate(cartoes):
            self._grade.addWidget(c, i // colunas, i % colunas)
            self._grade.setColumnStretch(i % colunas, 1)

    def marcar(self, gesto: str, ligados: dict[str, bool]) -> None:
        for g, cartao in self._cartoes.items():
            cartao.definir_ligado(ligados.get(g, True))
            if g == gesto and not cartao.isChecked():
                cartao.setChecked(True)

    def _mudou_espaco(self) -> None:
        self.mostrar(self._visivel)
        self._mostrar_setas()

    def mostrar(self, gesto: str) -> None:
        self._visivel = gesto
        cartao = self._cartoes.get(gesto)
        if cartao:
            self._trilho.ensureWidgetVisible(cartao, 60, 0)

    def eventFilter(self, alvo, evento):
        if evento.type() == QEvent.FocusIn and evento.reason() != Qt.MouseFocusReason:
            self._trilho.ensureWidgetVisible(alvo, 60, 0)
        return super().eventFilter(alvo, evento)

    def cartao(self, gesto: str) -> CartaoDeGesto | None:
        return self._cartoes.get(gesto)

    def _andar(self, sentido: int) -> None:
        barra = self._trilho.horizontalScrollBar()
        self._anima.stop()
        self._anima.setStartValue(barra.value())
        self._anima.setEndValue(max(0, min(barra.maximum(), barra.value() + sentido * round(self.width() * 0.7))))
        self._anima.start()

    def _mostrar_setas(self) -> None:
        barra = self._trilho.horizontalScrollBar()
        for i, visivel in enumerate((barra.value() > 0, barra.value() < barra.maximum())):
            self._setas[i].setVisible(visivel)
            self._sombras[i].setVisible(visivel)
            if visivel:
                self._sombras[i].raise_()
                self._setas[i].raise_()

    def resizeEvent(self, _evento):
        self._trilho.setGeometry(self.rect())
        meio = (self.height() - 44) // 2
        self._setas[0].move(-6, meio)
        self._setas[1].move(self.width() - 38, meio)
        self._sombras[0].setGeometry(0, 0, 64, self.height())
        self._sombras[1].setGeometry(self.width() - 64, 0, 64, self.height())
        self._mostrar_setas()
