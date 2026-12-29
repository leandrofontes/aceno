from __future__ import annotations

import time

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..contratos import Acao, Disparo, Estado, Modo, Situacao
from ..textos import explicar_falha, icone_acao, nome_acao, nome_gesto, t
from . import icones, ponte
from .tema import APAGADO, CIANO, COBRE, TEXTO, cor, fonte, misturar

ALTURA = 64
MARGEM = 18
DISPARO_S = 1.1
FALHA_S = 4.0
SEM_MAO_S = 1.6
_CINZA = "#93a5af"
_MODOS = {Modo.MOUSE: ("mouse", CIANO), Modo.TELA: ("tela", CIANO), Modo.PAUSA: ("pausar", _CINZA)}


class Indicador(QWidget):
    def __init__(self, controle, relogio=time.perf_counter):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.NoFocus)
        self.controle = controle
        self._relogio = relogio
        self._disparo: tuple[Disparo, float] | None = None
        self._falha: tuple[Disparo, float] | None = None
        self._visto_em = float("-inf")
        self._cara: tuple | None = None
        self._progresso = 0.0
        self._situacao: tuple[Situacao, float] = (Situacao.PARADO, 0.0)
        self.aparecendo = False
        self._anima = QPropertyAnimation(self, b"windowOpacity", self, duration=180, easingCurve=QEasingCurve.OutCubic)
        self._anima.finished.connect(lambda: None if self.aparecendo else self.hide())
        self.setWindowOpacity(0.0)
        self.resize(220, ALTURA)
        controle.estado_mudou.connect(self.receber)
        controle.disparou.connect(self.registrar)
        controle.falhou.connect(self.registrar_falha)

    def registrar(self, disparo: Disparo) -> None:
        if disparo.gesto not in ("clique", "direito", "mover"):
            self._disparo = disparo, self._relogio()

    def registrar_falha(self, disparo: Disparo) -> None:
        self._falha = disparo, self._relogio()

    def receber(self, estado: Estado) -> None:
        agora = self._relogio()
        if estado.situacao is not self._situacao[0]:
            self._situacao = estado.situacao, agora
        if not self.controle.config.ajustes.mostrar_indicador:
            self._aparecer(False)
            return
        cara, visivel = self._decidir(estado, agora)
        progresso = estado.progresso if 0.02 < estado.progresso < 0.99 else 0.0
        if visivel and (cara != self._cara or abs(progresso - self._progresso) > 0.02):
            mudou = self._cara is None or cara[2:] != self._cara[2:]
            self._cara, self._progresso = cara, progresso
            if mudou:
                self._ajustar_tamanho()
            self.update()
        self._aparecer(visivel)

    def _decidir(self, estado: Estado, agora: float):
        config = self.controle.config
        perfil = ponte.perfil_por_id(config, estado.perfil).nome
        if self._falha and agora - self._falha[1] < FALHA_S:
            return ("alerta", COBRE, *explicar_falha(self._falha[0].acao)), True
        if estado.situacao is Situacao.ATIVO:
            if self._disparo and agora - self._disparo[1] < DISPARO_S:
                disparo = self._disparo[0]
                gesto = nome_gesto(disparo.gesto, config.gestos_proprios)
                if disparo.simulado:
                    gesto = t("indicador.teste", gesto=gesto)
                if disparo.acao == Acao():
                    return ("mao", COBRE, gesto, perfil), True
                return (icone_acao(disparo.acao), COBRE, nome_acao(disparo.acao), gesto), True
            if estado.modo in _MODOS:
                self._visto_em = agora
                icone, tom = _MODOS[estado.modo]
                titulo = t("inicio.titulo.arrastando") if estado.arrastando else t(f"modo.{estado.modo.value}")
                detalhe = t("gesto.pausa.dica") if estado.modo is Modo.PAUSA else perfil
                return (icone, tom, titulo, detalhe), True
            return self._cara, bool(self._cara) and agora - self._visto_em < SEM_MAO_S
        recente = agora - self._situacao[1]
        if estado.situacao is Situacao.PAUSADO:
            return ("pausar", _CINZA, t("modo.pausa"), t("situacao.pausado")), recente < 2.0
        if estado.situacao is Situacao.ERRO:
            return ("alerta", COBRE, t("situacao.erro"), t("indicador.erro")), recente < 5.0
        if estado.situacao is Situacao.SEM_CAMERA:
            return ("camera", COBRE, t("inicio.camera"), t(f"camera.{estado.situacao.value}")), recente < 5.0
        return self._cara, False

    def _ajustar_tamanho(self) -> None:
        _i, _c, titulo, detalhe = self._cara
        largura = max(QFontMetrics(fonte(17, 500, titulo=True)).horizontalAdvance(titulo),
                      QFontMetrics(fonte(12)).horizontalAdvance(detalhe))
        self.resize(min(320, max(172, largura + 84)), ALTURA)
        self.posicionar()

    def posicionar(self) -> None:
        tela = QGuiApplication.primaryScreen()
        if tela is None:
            return
        area = tela.availableGeometry()
        vertical, horizontal = self.controle.config.ajustes.posicao_indicador.split("_")
        x = area.left() + MARGEM if horizontal == "esquerdo" else area.right() - MARGEM - self.width()
        y = area.top() + MARGEM if vertical == "superior" else area.bottom() - MARGEM - self.height()
        self.move(x, y)

    def _aparecer(self, sim: bool) -> None:
        if sim == self.aparecendo:
            return
        self.aparecendo = sim
        self._anima.stop()
        if sim:
            self.posicionar()
            self.show()
        self._anima.setStartValue(self.windowOpacity())
        self._anima.setEndValue(1.0 if sim else 0.0)
        self._anima.start()

    def paintEvent(self, _evento):
        if not self._cara:
            return
        icone, tom, titulo, detalhe = self._cara
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(cor(tom, 0.6 if tom == COBRE else 0.35), 1.2))
        p.setBrush(cor("#0c161e", 0.9))
        p.drawRoundedRect(area, 16, 16)
        roda = QRectF(13, ALTURA / 2 - 19, 38, 38)
        p.setPen(QPen(cor(tom, 0.18), 1.6))
        p.setBrush(misturar(cor("#0c161e", 0.0), cor(tom, 0.10), 1.0))
        p.drawEllipse(roda)
        if self._progresso:
            p.setPen(QPen(cor(tom), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawArc(roda, 90 * 16, -round(self._progresso * 360 * 16))
        icones.pintar(p, icone, roda.adjusted(8, 8, -8, -8), tom)
        largura = self.width() - 64 - 14
        p.setFont(fonte(17, 500, titulo=True))
        p.setPen(cor(TEXTO))
        p.drawText(QRectF(64, 11, largura, 23), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(titulo, Qt.ElideRight, round(largura)))
        p.setFont(fonte(12))
        p.setPen(cor(APAGADO))
        p.drawText(QRectF(64, 33, largura, 18), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(detalhe, Qt.ElideRight, round(largura)))
