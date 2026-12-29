from __future__ import annotations

from typing import Callable, Iterable, Optional

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRectF, QSize, Qt, Property, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from . import icones
from .tema import APAGADO, CIANO, CIANO_LINHA, COBRE, INATIVO, TEXTO, cor, fonte, misturar


def rotulo(texto: str = "", papel: str = "", quebra: bool = False) -> QLabel:
    r = QLabel(texto)
    if papel:
        r.setProperty("papel", papel)
    if quebra:
        r.setWordWrap(True)
        r.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    r.setTextFormat(Qt.PlainText)
    return r


def botao(texto: str, acao: Optional[Callable] = None, tipo: str = "", icone: str = "", tinta: str = "") -> QPushButton:
    b = QPushButton(texto)
    b.setAutoDefault(False)
    b.setCursor(Qt.PointingHandCursor)
    if tipo:
        b.setProperty("tipo", tipo)
    if icone:
        trocar_icone(b, icone, tinta or ("#07141b" if tipo == "principal" else CIANO if tipo != "leve" else APAGADO))
    if acao:
        b.clicked.connect(lambda _=False: acao())
    return b


def trocar_icone(b: QPushButton, icone: str, tinta: str, tamanho: int = 20) -> None:
    b.setIcon(icones.simbolo(icone, tinta, tamanho, folga=6))
    b.setIconSize(QSize(tamanho + 6, tamanho))


def botao_icone(icone: str, nome: str, acao: Optional[Callable] = None, tinta: str = APAGADO) -> QPushButton:
    b = botao("", acao, "leve")
    b.setIcon(icones.simbolo(icone, tinta))
    b.setIconSize(QSize(20, 20))
    b.setFixedSize(44, 44)
    b.setStyleSheet("padding: 0;")
    b.setAccessibleName(nome)
    b.setToolTip(nome)
    return b


def coluna(espaco: int = 12, margens: tuple = (0, 0, 0, 0)) -> QVBoxLayout:
    c = QVBoxLayout()
    c.setSpacing(espaco)
    c.setContentsMargins(*margens)
    return c


def linha(*itens, espaco: int = 10) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(espaco)
    h.setContentsMargins(0, 0, 0, 0)
    for item in itens:
        if item is None:
            h.addStretch(1)
        elif isinstance(item, QWidget):
            h.addWidget(item)
        else:
            h.addLayout(item)
    return h


def divisoria() -> QFrame:
    d = QFrame()
    d.setProperty("linha", "true")
    d.setFixedHeight(1)
    return d


def painel(tipo: str = "painel") -> QFrame:
    f = QFrame()
    f.setProperty("vidro", tipo)
    return f


def limpar(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            limpar(item.layout())
            item.layout().deleteLater()


class Rolagem(QScrollArea):
    def __init__(self, conteudo: QWidget):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWidget(conteudo)
        self.viewport().setAutoFillBackground(False)
        conteudo.setAutoFillBackground(False)
        self.verticalScrollBar().rangeChanged.connect(
            lambda _de, ate: self.setFocusPolicy(Qt.TabFocus if ate else Qt.NoFocus))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._dar_altura()

    def eventFilter(self, alvo, evento):
        if alvo is self.widget() and evento.type() == QEvent.LayoutRequest:
            self._dar_altura()
        return super().eventFilter(alvo, evento)

    def _dar_altura(self) -> None:
        arranjo = self.widget().layout() if self.widget() else None
        if arranjo is not None and arranjo.hasHeightForWidth():
            altura = arranjo.totalMinimumHeightForWidth(self.viewport().width())
            if altura != self.widget().minimumHeight():
                self.widget().setMinimumHeight(altura)

    def focusInEvent(self, evento):
        super().focusInEvent(evento)
        self._realcar(True)

    def focusOutEvent(self, evento):
        super().focusOutEvent(evento)
        self._realcar(False)

    def _realcar(self, sim: bool) -> None:
        barra = self.verticalScrollBar()
        barra.setProperty("foco", sim)
        barra.style().unpolish(barra)
        barra.style().polish(barra)


class Interruptor(QAbstractButton):
    def __init__(self, nome: str = "", ligado: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(ligado)
        self.setAccessibleName(nome)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(52, 44)
        self._pos = float(ligado)
        self._anima = QPropertyAnimation(self, b"posicao", self, duration=140, easingCurve=QEasingCurve.OutCubic)
        self.toggled.connect(self._deslizar)

    def _deslizar(self, ligado: bool) -> None:
        self._anima.stop()
        if not self.isVisible():
            self.posicao = float(ligado)
            return
        self._anima.setStartValue(self._pos)
        self._anima.setEndValue(float(ligado))
        self._anima.start()

    def _ler(self) -> float:
        return self._pos

    def _definir(self, valor: float) -> None:
        self._pos = valor
        self.update()

    posicao = Property(float, _ler, _definir)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.45)
        trilho = QRectF(3, 9, 46, 26)
        p.setPen(QPen(misturar(cor("#aad2e6", 0.32), cor(CIANO, 0.9), self._pos), 1.2))
        p.setBrush(misturar(cor("#a0c8dc", 0.07), cor("#2f7389", 0.95), self._pos))
        p.drawRoundedRect(trilho, 13, 13)
        p.setPen(Qt.NoPen)
        p.setBrush(misturar(cor(APAGADO), cor("#eefbff"), self._pos))
        p.drawEllipse(QRectF(trilho.left() + 4 + 20 * self._pos, trilho.top() + 4, 18, 18))
        if self.property("foco"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(cor(CIANO_LINHA), 2))
            p.drawRoundedRect(trilho.adjusted(-2, -3, 2, 3), 16, 16)


class LinhaInterruptor(QWidget):
    mudou = Signal(bool)

    def __init__(self, titulo: str, explicacao: str = "", ligado: bool = False):
        super().__init__()
        self.chave = Interruptor(titulo, ligado)
        self.chave.setAccessibleDescription(explicacao)
        self.chave.clicked.connect(self.mudou)
        textos = coluna(2)
        self.titulo = rotulo(titulo, "rotulo", quebra=True)
        textos.addStretch(1)
        textos.addWidget(self.titulo)
        self.explicacao = rotulo(explicacao, "pequeno", quebra=True)
        self.explicacao.setVisible(bool(explicacao))
        textos.addWidget(self.explicacao)
        textos.addStretch(1)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        h.addLayout(textos, 1)
        h.addWidget(self.chave, 0, Qt.AlignVCenter)

    def definir(self, ligado: bool) -> None:
        self.chave.setChecked(ligado)

    def mouseReleaseEvent(self, evento):
        if evento.button() == Qt.LeftButton and self.rect().contains(evento.position().toPoint()):
            self.chave.click()


class Deslizante(QSlider):
    def __init__(self, minimo: int, maximo: int, passo: int = 1, nome: str = ""):
        super().__init__(Qt.Horizontal)
        self.setRange(minimo, maximo)
        self.setSingleStep(passo)
        self.setPageStep(passo * 4)
        self._passo = passo
        self.setAccessibleName(nome)
        self.setFixedHeight(40)
        self.setMinimumWidth(90)
        self.setCursor(Qt.PointingHandCursor)

    def wheelEvent(self, evento):
        evento.ignore()

    def _de_x(self, x: float) -> int:
        f = max(0.0, min(1.0, (x - 11) / max(1, self.width() - 22)))
        bruto = self.minimum() + f * (self.maximum() - self.minimum())
        return min(self.maximum(), self.minimum() + round((bruto - self.minimum()) / self._passo) * self._passo)

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton:
            self.setSliderDown(True)
            self.setValue(self._de_x(evento.position().x()))

    def mouseMoveEvent(self, evento):
        if self.isSliderDown():
            self.setValue(self._de_x(evento.position().x()))

    def mouseReleaseEvent(self, evento):
        self.setSliderDown(False)
        self.update()

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        meio = self.height() / 2
        f = (self.value() - self.minimum()) / max(1, self.maximum() - self.minimum())
        x = 11 + f * (self.width() - 22)
        p.setPen(Qt.NoPen)
        p.setBrush(cor("#aad2e6", 0.16))
        p.drawRoundedRect(QRectF(4, meio - 2, self.width() - 8, 4), 2, 2)
        p.setBrush(cor("#5fb4cd"))
        p.drawRoundedRect(QRectF(4, meio - 2, max(0.0, x - 4), 4), 2, 2)
        raio = 10 if self.isSliderDown() else 9
        p.setBrush(cor(CIANO))
        p.drawEllipse(QRectF(x - raio, meio - raio, 2 * raio, 2 * raio))
        p.setBrush(cor("#123642"))
        p.drawEllipse(QRectF(x - 3, meio - 3, 6, 6))
        if self.property("foco"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(cor("#ffffff"), 2))
            p.drawEllipse(QRectF(x - raio - 2, meio - raio - 2, 2 * raio + 4, 2 * raio + 4))


class LinhaDeslizante(QWidget):
    mudou = Signal(int)

    def __init__(self, titulo: str, minimo: int, maximo: int, passo: int, valor: int,
                 formato: Callable[[int], str], pontas: tuple[str, str] | None = None):
        super().__init__()
        self._formato = formato
        self.controle = Deslizante(minimo, maximo, passo, titulo)
        self.controle.setValue(valor)
        self.valor = rotulo(formato(valor), "valor")
        c = QVBoxLayout(self)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(0)
        c.addLayout(linha(rotulo(titulo, "rotulo"), None, self.valor))
        c.addWidget(self.controle)
        if pontas:
            c.addLayout(linha(rotulo(pontas[0], "pequeno"), None, rotulo(pontas[1], "pequeno")))
        self.controle.valueChanged.connect(self._ao_mudar)

    def _ao_mudar(self, valor: int) -> None:
        self.valor.setText(self._formato(valor))
        self.controle.setAccessibleDescription(self._formato(valor))
        self.mudou.emit(valor)

    def definir(self, valor: int) -> None:
        self.controle.blockSignals(True)
        self.controle.setValue(valor)
        self.controle.blockSignals(False)
        self.valor.setText(self._formato(valor))
        self.controle.update()


class Escolha(QComboBox):
    def __init__(self, opcoes: Iterable[tuple[object, str]] = (), atual: object = None, nome: str = ""):
        super().__init__()
        self.setAccessibleName(nome)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)
        self.view().setTextElideMode(Qt.ElideRight)
        self.preencher(opcoes, atual)

    def preencher(self, opcoes, atual) -> None:
        self.blockSignals(True)
        self.clear()
        for valor, texto in opcoes:
            self.addItem(texto, valor)
        self.definir(atual)
        self.blockSignals(False)

    def definir(self, valor) -> None:
        for i in range(self.count()):
            if self.itemData(i) == valor:
                self.setCurrentIndex(i)
                return

    def wheelEvent(self, evento):
        evento.ignore()


class LeituraDosDedos(QWidget):
    def __init__(self, nomes: list[str], estados: tuple[str, str, str, str]):
        super().__init__()
        self._nomes, self._estados = nomes, estados
        self._atual: tuple[float, ...] | None = None
        self._mostrado = [0.0] * 5
        self._ideal: tuple[float, ...] | None = None
        self._pinca: tuple[int, ...] = ()
        self.setMinimumHeight(5 * 28)
        self.setMaximumHeight(5 * 28)
        self.setMinimumWidth(180)

    def definir(self, dedos, ideal=None, pinca=()) -> None:
        self._atual, self._ideal, self._pinca = dedos, ideal, tuple(pinca)
        alvo = dedos or (0.0,) * 5
        self._mostrado = [a + (b - a) * 0.4 for a, b in zip(self._mostrado, alvo)]
        self.setAccessibleName(", ".join(f"{n}: {self._nome_do_estado(i)}" for i, n in enumerate(self._nomes)))
        self.update()

    def _nome_do_estado(self, dedo: int) -> str:
        esticado, dobrado, pinca, sem = self._estados
        if not self._atual:
            return sem
        if dedo in self._pinca:
            return pinca
        return esticado if self._atual[dedo] > 0.55 else dobrado

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(fonte(13))
        inicio, fim = 74, self.width() - 66
        for i, nome in enumerate(self._nomes):
            y = i * 28 + 14
            p.setPen(cor(APAGADO))
            p.drawText(QRectF(0, y - 12, inicio, 24), Qt.AlignVCenter | Qt.AlignLeft, nome)
            p.setPen(Qt.NoPen)
            p.setBrush(cor("#aad2e6", 0.14))
            p.drawRoundedRect(QRectF(inicio, y - 2, fim - inicio, 4), 2, 2)
            valor = max(0.0, min(1.0, self._mostrado[i]))
            tom = COBRE if i in self._pinca else CIANO if valor > 0.55 else INATIVO
            if valor > 0.02:
                p.setBrush(QColor(tom))
                p.drawRoundedRect(QRectF(inicio, y - 2, max(4.0, (fim - inicio) * valor), 4), 2, 2)
            if self._ideal:
                x = inicio + (fim - inicio) * self._ideal[i]
                p.setPen(QPen(cor(TEXTO, 0.65), 1.6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(round(x), y - 6, round(x), y + 6)
            p.setPen(cor(TEXTO if self._atual else INATIVO))
            p.drawText(QRectF(fim, y - 12, self.width() - fim, 24), Qt.AlignVCenter | Qt.AlignRight, self._nome_do_estado(i))


class Aviso(QFrame):
    def __init__(self, pai: QWidget):
        super().__init__(pai)
        self.setProperty("vidro", "folha")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 10, 10, 10)
        self.icone = QLabel()
        self.texto = rotulo("", quebra=False)
        self.acao = botao("", self._agir, "ligacao")
        h.addWidget(self.icone)
        h.addWidget(self.texto)
        h.addWidget(self.acao)
        self._fazer: Optional[Callable] = None
        self._some = QTimer(self, singleShot=True)
        self._some.timeout.connect(self.hide)
        self._efeito = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._efeito)
        self._anima = QPropertyAnimation(self._efeito, b"opacity", self, duration=160)
        self.hide()

    def mostrar(self, texto: str, erro: bool = False, acao: str = "", fazer: Optional[Callable] = None) -> None:
        self.texto.setText(texto)
        self.icone.setPixmap(icones.simbolo("alerta" if erro else "confere", COBRE if erro else CIANO).pixmap(20, 20))
        self.acao.setText(acao)
        self.acao.setVisible(bool(acao))
        self._fazer = fazer
        self.posicionar()
        self.show()
        self.raise_()
        self._anima.stop()
        self._anima.setStartValue(0.0)
        self._anima.setEndValue(1.0)
        self._anima.start()
        self._some.start(8000 if acao or erro else 3500)

    def _agir(self) -> None:
        self.hide()
        if self._fazer:
            self._fazer()

    def posicionar(self) -> None:
        self.adjustSize()
        pai = self.parentWidget()
        largura = min(self.sizeHint().width(), pai.width() - 40)
        self.resize(largura, self.sizeHint().height())
        self.move((pai.width() - largura) // 2, pai.height() - self.height() - 92)
