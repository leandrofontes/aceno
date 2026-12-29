from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout, QWidget

from ..textos import t
from .componentes import botao, botao_icone, coluna, painel, rotulo


class _Veu(QWidget):
    def __init__(self, pai):
        super().__init__(pai)
        self.setGeometry(pai.rect())
        pai.installEventFilter(self)
        self.show()
        self.raise_()

    def eventFilter(self, alvo, evento):
        if evento.type() == QEvent.Resize:
            self.setGeometry(alvo.rect())
        return False

    def paintEvent(self, _evento):
        QPainter(self).fillRect(self.rect(), QColor(4, 9, 13, 165))


class Folha(QDialog):
    def __init__(self, pai: QWidget, titulo: str, largura: int = 480):
        janela = pai.window()
        super().__init__(janela, Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setModal(True)
        self.setWindowTitle(titulo)
        self._veu: Optional[_Veu] = None
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        self.corpo = painel("folha")
        fora.addWidget(self.corpo)
        dentro = QVBoxLayout(self.corpo)
        dentro.setContentsMargins(24, 14, 14, 22)
        dentro.setSpacing(8)
        topo = QHBoxLayout()
        self.titulo = rotulo(titulo, "subtitulo")
        topo.addWidget(self.titulo, 1)
        self.botao_fechar = botao_icone("fechar", t("geral.fechar"), self.reject)
        topo.addWidget(self.botao_fechar)
        dentro.addLayout(topo)
        self.conteudo = coluna(14, (0, 0, 10, 0))
        dentro.addLayout(self.conteudo, 1)
        self.setFixedWidth(min(largura, janela.width() - 40) if janela.width() > 400 else largura)

    def rodape(self, *botoes) -> QHBoxLayout:
        h = QHBoxLayout()
        h.setSpacing(10)
        h.addStretch(1)
        for b in botoes:
            h.addWidget(b)
        self.conteudo.addSpacing(4)
        self.conteudo.addLayout(h)
        return h

    def abrir(self) -> "Folha":
        self._veu = _Veu(self.parentWidget())
        limite = self.parentWidget().height() - 30
        self.setMinimumHeight(min(self.minimumHeight(), limite))
        self.setMaximumHeight(max(360, limite))
        self.adjustSize()
        self._centralizar()
        self.open()
        return self

    def _centralizar(self) -> None:
        pai = self.parentWidget()
        centro = pai.mapToGlobal(pai.rect().center())
        self.move(centro.x() - self.width() // 2, centro.y() - self.height() // 2)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if self._veu:
            self._centralizar()

    def mousePressEvent(self, evento):
        if evento.button() == Qt.LeftButton and evento.position().y() < 56:
            self.windowHandle().startSystemMove()

    def done(self, resultado: int) -> None:
        if self._veu:
            self._veu.hide()
            self._veu.deleteLater()
            self._veu = None
        super().done(resultado)


def confirmar(pai: QWidget, titulo: str, texto: str, sim: str, ao_confirmar: Callable,
              perigo: bool = False, extra: Optional[QWidget] = None) -> Folha:
    f = Folha(pai, titulo, 460)
    f.conteudo.addWidget(rotulo(texto, "apagado", quebra=True))
    if extra:
        f.conteudo.addWidget(extra)

    def aceitar():
        f.accept()
        ao_confirmar()

    f.botao_sim = botao(sim, aceitar, "perigo" if perigo else "principal")
    nao = botao(t("geral.cancelar"), f.reject)
    f.rodape(nao, f.botao_sim)
    f.abrir()
    (nao if perigo else f.botao_sim).setFocus()
    return f
