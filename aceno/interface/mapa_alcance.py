from __future__ import annotations

import math
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .pintura_mao import pintar_mao
from .posturas import ancora, extensao, mao_lida, para_desenho, postura
from .tema import APAGADO, CIANO, COBRE, cor, fonte


class MapaDeAlcance(QWidget):
    def __init__(self, pai=None):
        super().__init__(pai)
        self.setMinimumSize(200, 130)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.area: tuple | None = None
        self.passeio: tuple | None = None
        self.lados = (False,) * 4
        self.legenda = ""
        self._rastro: deque = deque(maxlen=60)
        self._mao = None
        self._proporcao = 16 / 9
        self.progresso = 0.0

    def definir_mao(self, mao, proporcao: float) -> None:
        self._mao, self._proporcao = mao, proporcao
        if mao:
            self._rastro.append(ancora(mao))
        elif self._rastro:
            self._rastro.popleft()
        self.update()

    def mostrar_exemplo(self, tempo: float) -> None:
        e, c, d, b = self.area or (0.16, 0.14, 0.84, 0.82)
        margem_x, margem_y = (d - e) * 0.12, (b - c) * 0.2
        a = tempo * 0.9
        cx, sx = math.cos(a), math.sin(a)
        x = (e + d) / 2 + math.copysign(abs(cx) ** 0.6, cx) * ((d - e) / 2 - margem_x)
        y = (c + b) / 2 + math.copysign(abs(sx) ** 0.6, sx) * ((b - c) / 2 - margem_y)
        mao = mao_lida(postura("mover"), extensao("mover"), (x, y), 0.34, 16 / 9)
        self._proporcao = 16 / 9
        self._mao = mao
        self._rastro.append(ancora(mao))
        self.update()

    def recomecar(self) -> None:
        self._rastro.clear()
        self.passeio, self.lados, self.progresso = None, (False,) * 4, 0.0
        self.update()

    def _quadro(self) -> QRectF:
        base = 30 if self.legenda else 4
        largura = min(self.width() - 8, (self.height() - base - 4) * self._proporcao)
        altura = largura / self._proporcao
        return QRectF((self.width() - largura) / 2, (self.height() - base - altura) / 2, largura, altura)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        q = self._quadro()
        p.setPen(QPen(cor("#aad2e6", 0.2), 1.2))
        p.setBrush(cor("#a0c8dc", 0.045))
        p.drawRoundedRect(q, 14, 14)

        def ponto(x, y):
            return QPointF(q.left() + x * q.width(), q.top() + y * q.height())

        def ret(a):
            return QRectF(ponto(a[0], a[1]), ponto(a[2], a[3]))

        if self.area:
            p.setPen(QPen(cor(CIANO, 0.75), 1.6))
            p.setBrush(cor(CIANO, 0.09))
            p.drawRoundedRect(ret(self.area), 9, 9)
        if self.passeio:
            r = ret(self.passeio)
            p.setPen(Qt.NoPen)
            p.setBrush(cor(CIANO, 0.10))
            p.drawRoundedRect(r, 9, 9)
            cantos = ((r.topLeft(), r.bottomLeft()), (r.topLeft(), r.topRight()),
                      (r.topRight(), r.bottomRight()), (r.bottomLeft(), r.bottomRight()))
            for feito, (a, b) in zip(self.lados, cantos):
                p.setPen(QPen(cor(COBRE if feito else CIANO, 0.95 if feito else 0.4), 3 if feito else 1.6,
                              Qt.SolidLine, Qt.RoundCap))
                p.drawLine(a, b)
        if len(self._rastro) > 2:
            for i in range(1, len(self._rastro)):
                f = i / len(self._rastro)
                p.setPen(QPen(cor(COBRE, 0.4 * f), 1 + 3 * f, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(ponto(*self._rastro[i - 1]), ponto(*self._rastro[i]))
        if self._mao:
            recorte = QPainterPath()
            recorte.addRoundedRect(q, 14, 14)
            pontos, palma, centro = para_desenho(self._mao, self._proporcao)
            p.save()
            p.setClipPath(recorte)
            p.translate(ponto(*centro))
            pintar_mao(p, pontos, self._mao.dedos, palma * q.height() / 162, opacidade=0.95)
            p.restore()
        if self.progresso > 0:
            p.setPen(QPen(cor(CIANO, 0.95), 3, Qt.SolidLine, Qt.RoundCap))
            y = q.bottom() + 4
            p.drawLine(QPointF(q.left() + 12, y), QPointF(q.left() + 12 + (q.width() - 24) * self.progresso, y))
        if self.legenda:
            p.setPen(cor(APAGADO))
            p.setFont(fonte(14))
            p.drawText(QRectF(0, q.bottom() + 8, self.width(), 24), Qt.AlignCenter, self.legenda)
