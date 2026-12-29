from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .caminhos import recurso
from .tema import CIANO, TEXTO

ICONE_DO_PROGRAMA = "aceno.svg"


def _render(caminho, cor: str) -> QSvgRenderer:
    return QSvgRenderer(QByteArray(caminho.read_text(encoding="utf-8").replace("currentColor", cor).encode()))


@lru_cache(maxsize=256)
def simbolo(nome: str, cor: str = TEXTO, tamanho: int = 20, folga: int = 0) -> QIcon:
    desenho = _render(recurso("simbolos", f"{nome}.svg"), cor)
    icone = QIcon()
    for escala in (1, 1.25, 1.5, 2):
        lado = round(tamanho * escala)
        imagem = QPixmap(round((tamanho + folga) * escala), lado)
        imagem.fill(Qt.transparent)
        p = QPainter(imagem)
        desenho.render(p, QRectF(0, 0, lado, lado))
        p.end()
        imagem.setDevicePixelRatio(escala)
        icone.addPixmap(imagem)
    return icone


def pintar(p: QPainter, nome: str, area: QRectF, cor: str = CIANO) -> None:
    _desenho(nome, cor).render(p, area)


@lru_cache(maxsize=64)
def _desenho(nome: str, cor: str) -> QSvgRenderer:
    return _render(recurso("simbolos", f"{nome}.svg"), cor)


@lru_cache(maxsize=4)
def do_programa(apagado: bool = False) -> QIcon:
    desenho = QSvgRenderer(str(recurso("icones", ICONE_DO_PROGRAMA)))
    icone = QIcon()
    for lado in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        imagem = QPixmap(QSize(lado, lado))
        imagem.fill(Qt.transparent)
        p = QPainter(imagem)
        if apagado:
            p.setOpacity(0.45)
        desenho.render(p, QRectF(0, 0, lado, lado))
        p.end()
        icone.addPixmap(imagem)
    return icone
