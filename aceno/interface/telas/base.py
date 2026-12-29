from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QWidget

from ...contratos import Estado
from ..componentes import Rolagem, coluna, painel, rotulo
from ..controle import Controle


class Tela(QWidget):
    LARGURA_LATERAL = 300

    def __init__(self, controle: Controle, janela):
        super().__init__()
        self.controle = controle
        self.janela = janela
        self.tudo = QHBoxLayout(self)
        self.tudo.setContentsMargins(0, 0, 0, 0)
        self.tudo.setSpacing(20)
        self.centro = coluna(12, (0, 8, 0, 0))
        self.tudo.addLayout(self.centro, 1)

    def cabecalho(self, titulo: str, dica: str):
        self.titulo = rotulo(titulo, "titulo", quebra=True)
        self.dica = rotulo(dica, "apagado", quebra=True)
        c = coluna(3)
        c.addWidget(self.titulo)
        c.addWidget(self.dica)
        return c

    def lateral(self, conteudo: QWidget, rodape=None) -> QWidget:
        moldura = painel()
        moldura.setFixedWidth(self.LARGURA_LATERAL)
        c = coluna(14, (20, 18, 10, 18))
        moldura.setLayout(c)
        conteudo.layout().setContentsMargins(0, 0, 10, 0)
        c.addWidget(Rolagem(conteudo), 1)
        if rodape is not None:
            rodape.setContentsMargins(0, 0, 10, 0)
            c.addLayout(rodape)
        self.tudo.addWidget(moldura)
        return moldura

    def entrar(self) -> None:
        self.atualizar()

    def sair(self) -> None:
        pass

    def atualizar(self) -> None:
        pass

    def receber(self, estado: Estado) -> None:
        pass
