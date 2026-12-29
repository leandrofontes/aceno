from __future__ import annotations

import math
import time
from collections import deque
from functools import lru_cache
from operator import sub

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QTransform
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..contratos import Estado, MaoLida, Situacao
from . import demonstracao, ponte
from .pintura_mao import TOM_PAUSA, TOM_VIVO, pintar_mao, silhueta
from .posturas import CENTRO, EM_USO, ancora_para_desenho, para_desenho, postura
from .tema import APAGADO, CIANO, CIANO_ESCURO, CIANO_LINHA, COBRE, cor, fonte, misturar

_SETAS = {"deslizar_esquerda": ((-1, 0),), "deslizar_direita": ((1, 0),), "rolar": ((0, -1), (0, 1)),
          "zoom": ((-1, 0), (1, 0))}
_TRACOS = 120
_BRILHO_S = 0.9


def _some_no_pulso(tinta, escala: float) -> QBrush:
    g = QLinearGradient(0, 128 * escala, 0, 196 * escala)
    g.setColorAt(0, tinta)
    g.setColorAt(1, cor(tinta.name(), 0))
    return QBrush(g)


@lru_cache(maxsize=24)
def _claridade(raio: int, brilho: float, dpr: float) -> QPixmap:
    imagem = QPixmap(round(2 * raio * dpr), round(2 * raio * dpr))
    imagem.setDevicePixelRatio(dpr)
    imagem.fill(Qt.transparent)
    base = misturar(cor(CIANO, 0.17), cor(COBRE, 0.20), brilho)
    luz = QRadialGradient(QPointF(raio, raio), raio)
    luz.setColorAt(0, base)
    luz.setColorAt(0.5, cor(base.name(), base.alphaF() * 0.4))
    luz.setColorAt(1, cor(base.name(), 0))
    p = QPainter(imagem)
    p.fillRect(QRectF(0, 0, 2 * raio, 2 * raio), luz)
    p.end()
    return imagem


@lru_cache(maxsize=512)
def _tracos(r: float, rumo: int, peso: int) -> list[tuple[int, list[QLineF]]]:
    grupos: dict[int, list[QLineF]] = {}
    for i in range(_TRACOS):
        a = 2 * math.pi * i / _TRACOS
        perto = max(0.0, math.cos(a - rumo * math.pi / _TRACOS)) ** 5 * peso / 20
        c, s = math.cos(a), math.sin(a)
        fim = r * 0.955
        comeco = fim - r * (0.022 + 0.030 * perto)
        grupos.setdefault(round(perto * 6), []).append(QLineF(c * comeco, s * comeco, c * fim, s * fim))
    return list(grupos.items())


class _MaoNaTela:
    def __init__(self):
        self.pontos: list | None = None
        self.dedos = (1.0,) * 5
        self.pos = (0.0, 0.0)
        self.tamanho = 1.0
        self.ancora = (0.0, 0.0)
        self.trilha: deque = deque(maxlen=12)

    def seguir(self, pontos, dedos, pos, tamanho, ancora, k):
        if self.pontos is None:
            self.pontos, self.dedos, self.pos, self.tamanho, self.ancora = list(pontos), dedos, pos, tamanho, ancora
            return
        self.pontos = [(a + (c - a) * k, b + (d - b) * k) for (a, b), (c, d) in zip(self.pontos, pontos)]
        self.dedos = tuple(a + (b - a) * k for a, b in zip(self.dedos, dedos))
        self.pos = tuple(a + (b - a) * k for a, b in zip(self.pos, pos))
        self.ancora = tuple(a + (b - a) * k for a, b in zip(self.ancora, ancora))
        self.tamanho += (tamanho - self.tamanho) * k


class Palco(QWidget):
    def __init__(self, pai=None, gesto: str = "", relogio=time.perf_counter):
        super().__init__(pai)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(240, 200)
        self._relogio = relogio
        self._estado = Estado()
        self._gesto = gesto
        self._modelo: list | None = None
        self._desde = relogio()
        self._antes = relogio()
        self._maos: dict[str, _MaoNaTela] = {}
        self._presenca = 0.0
        self._progresso = 0.0
        self._brilho = 0.0
        self._visto = -1
        self._quadro = 0
        self._forma: tuple | None = None
        self._pintado: tuple = ((), None)
        self._alvos: list[tuple[float, float, bool]] = []
        self.legenda = ""
        self._numero = ""
        self._progresso_fixo: float | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self.avancar)

    def definir_gesto(self, gesto: str, modelo=None) -> None:
        self._gesto, self._modelo = gesto, modelo
        self._forma = None
        self._desde = self._relogio()
        for mao in self._maos.values():
            mao.trilha.clear()
        self.update()

    def definir_legenda(self, texto: str) -> None:
        if texto != self.legenda:
            self.legenda = texto
            self.update()

    def definir_estado(self, estado: Estado) -> None:
        self._estado = estado
        disparo = estado.ultimo_disparo
        numero = disparo.numero if disparo else 0
        if self._visto >= 0 and numero > self._visto:
            self._brilho = 1.0
        self._visto = numero

    def definir_sobreposicao(self, numero: str, progresso: float | None) -> None:
        self._numero, self._progresso_fixo = numero, progresso
        self.update()

    def piscar(self) -> None:
        self._brilho = 1.0

    @property
    def ao_vivo(self) -> bool:
        return self._estado.situacao is Situacao.ATIVO and bool(self._estado.maos)

    def showEvent(self, _evento):
        self._visto = -1
        self._antes = self._relogio()
        self._timer.start()

    def hideEvent(self, _evento):
        self._timer.stop()

    def avancar(self) -> None:
        if self.window().isMinimized():
            return
        agora = self._relogio()
        dt = min(0.2, max(0.0, agora - self._antes))
        self._antes = agora
        self._brilho = max(0.0, self._brilho - dt / _BRILHO_S)
        alvo = self._estado.progresso if self.ao_vivo else 0.0
        if self._progresso_fixo is not None:
            alvo = self._progresso_fixo
        self._progresso += (alvo - self._progresso) * min(1.0, dt * (22 if alvo > self._progresso else 9))
        if self.ao_vivo:
            maos = self._estado.maos
            proporcao = self._estado.proporcao
        elif self._gesto and not self._modelo:
            maos = demonstracao.exemplo(self._gesto, agora - self._desde)
            proporcao = demonstracao.PROPORCAO
        else:
            maos, proporcao = (), 1.0
        if maos:
            k = 1 - math.exp(-dt * 26)
            vistas = set()
            for mao in maos[:2]:
                pontos, palma, centro = para_desenho(mao, proporcao)
                vistas.add(mao.lado)
                self._maos.setdefault(mao.lado, _MaoNaTela()).seguir(
                    pontos, mao.dedos, centro, palma, ancora_para_desenho(mao, proporcao, palma, centro), k)
            for lado in set(self._maos) - vistas:
                del self._maos[lado]
        chegada = 1.0 if maos else 0.0
        self._presenca += (chegada - self._presenca) * min(1.0, dt * 8)
        if self._presenca < 0.02 and not maos:
            self._maos.clear()
        self._quadro += 1
        if self._mudou(bool(maos)):
            self.update()

    def _mudou(self, com_mao: bool) -> bool:
        retrato = (*(v for _, m in sorted(self._maos.items())
                     for v in (*(c for p in m.pontos for c in p), m.pos[0] * 400, m.pos[1] * 400, m.tamanho * 200)),
                   self._progresso * 200, self._presenca * 100)
        antes, situacao = self._pintado
        agora = (self._estado.situacao, self._estado.gesto, len(self._maos))
        em_curso = self._brilho or any(m.trilha and m.trilha[-1] for m in self._maos.values()) or \
            (com_mao and (self._gesto or self._estado.gesto) in _SETAS)
        if not (em_curso or agora != situacao or len(retrato) != len(antes) or
                max(map(abs, map(sub, retrato, antes)), default=0) > 0.35 or
                (not com_mao and self._quadro % 3 == 0)):
            return False
        self._pintado = retrato, agora
        return True

    def assentar(self, passos: int = 40) -> None:
        for _ in range(passos):
            self._antes = self._relogio() - 0.05
            self.avancar()

    def _gesto_atual(self) -> str:
        return self._estado.gesto if self.ao_vivo else self._gesto

    def _medidas(self):
        largura, altura = self.width(), self.height()
        rodape = 34 if self.legenda else 6
        raio = max(60.0, min(largura - 24, altura - rodape - 12) / 2)
        return largura / 2, (altura - rodape) / 2 + 3, raio

    def _lugar(self, mao: _MaoNaTela, raio: float, varias: bool):
        base = raio / 206
        x, y = mao.pos[0] - 0.5, mao.pos[1] - 0.5
        if varias:
            return x * raio * 2.5, y * raio * 0.9, base * 0.62
        if self._gesto:
            return x * raio * 1.15, y * raio * 1.0, base * 0.9
        escala = max(0.5, min(0.92, mao.tamanho / 0.314 * 0.76))
        folga = max(0.5, min(1.7, self.width() / 2 / raio - 0.35))
        return x * raio * 1.7 * folga, y * raio * 1.0, base * escala

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy, raio = self._medidas()
        p.translate(cx, cy)
        varias = len(self._maos) > 1
        lugares = [(m, *self._lugar(m, raio, varias)) for _, m in sorted(self._maos.items())]
        foco = (sum(l[1] for l in lugares) / len(lugares), sum(l[2] for l in lugares) / len(lugares)) if lugares else (0, 0)
        self._pintar_aneis(p, raio, foco)
        self._pintar_setas(p, raio)
        if self._gesto and (self.ao_vivo or self._modelo):
            self._pintar_ideal(p, raio)
        parado = self._estado.situacao is Situacao.PAUSADO or self._gesto_atual() == "pausa"
        self._pintar_rastro(p, lugares)
        for mao, x, y, escala in lugares:
            p.save()
            p.translate(x, y)
            pintar_mao(p, mao.pontos, mao.dedos, escala, TOM_PAUSA if parado else TOM_VIVO,
                       EM_USO.get(self._gesto_atual(), ()), self._brilho, opacidade=self._presenca)
            p.restore()
        if not lugares and not self._modelo:
            self._pintar_ausencia(p, raio)
        self._pintar_alvos(p, raio)
        if self._numero:
            p.setFont(fonte(round(raio * 0.62), 500, titulo=True))
            p.setPen(cor("#f2fbfe", 0.96))
            p.drawText(QRectF(-raio, -raio, 2 * raio, 2 * raio), Qt.AlignCenter, self._numero)
        p.resetTransform()
        if self.legenda:
            p.setPen(cor(APAGADO))
            p.setFont(fonte(14))
            p.drawText(QRectF(0, cy + raio + 6, self.width(), 26), Qt.AlignCenter, self.legenda)

    def _pintar_aneis(self, p: QPainter, r: float, foco) -> None:
        fx, fy = foco[0] / r, foco[1] / r
        brilho = _claridade(round(r * 0.95), round(self._brilho * 12) / 12, self.devicePixelRatioF())
        canto = p.deviceTransform().map(QPointF(fx * r * 0.6, fy * r * 0.6))
        p.save()
        p.resetTransform()
        d = self.devicePixelRatioF()
        lado = brilho.width() / d / 2
        origem = p.deviceTransform().map(QPointF(0, 0))
        p.drawPixmap(QPointF(round(canto.x() - origem.x()) / d - lado, round(canto.y() - origem.y()) / d - lado), brilho)
        p.restore()
        p.setBrush(Qt.NoBrush)
        for fator, alfa, desvio in ((0.80, 0.13, 0.05), (0.59, 0.10, 0.10), (0.37, 0.07, 0.16)):
            p.setPen(QPen(cor(CIANO_ESCURO, alfa), 1))
            p.drawEllipse(QPointF(fx * r * desvio, fy * r * desvio), r * fator, r * fator)
        p.setPen(QPen(cor(CIANO_ESCURO, 0.2), 1.2))
        p.drawEllipse(QPointF(0, 0), r - 2, r - 2)
        self._pintar_tracos(p, r, foco)
        trilho = QRectF(-r + 2, -r + 2, 2 * r - 4, 2 * r - 4)
        visivel = (1 - self._brilho) ** 3
        if self._progresso > 0.015 and visivel > 0.02:
            p.setPen(QPen(cor(CIANO_LINHA, 0.18 * visivel), 8, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(trilho, 90 * 16, -round(self._progresso * 360 * 16))
            p.setPen(QPen(cor(CIANO, 0.95 * visivel), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(trilho, 90 * 16, -round(self._progresso * 360 * 16))
        if self._brilho > 0:
            b = min(1.0, self._brilho * 1.5) ** 1.3
            p.setPen(QPen(cor(COBRE, 0.22 * b), 10))
            p.drawEllipse(trilho)
            p.setPen(QPen(cor(COBRE, b), 3))
            p.drawEllipse(trilho)
            avanco = 1 - self._brilho
            p.setPen(QPen(cor(COBRE, 0.35 * b), 1.4))
            onda = r * (0.8 + 0.19 * math.sqrt(avanco))
            p.drawEllipse(QPointF(0, 0), onda, onda)

    def _pintar_tracos(self, p: QPainter, r: float, foco) -> None:
        distancia = math.hypot(*foco)
        rumo = math.atan2(foco[1], foco[0])
        peso = min(1.0, distancia / (r * 0.22)) * self._presenca
        for nivel, linhas in _tracos(r, round(rumo * _TRACOS / math.pi), round(peso * 20)):
            f = nivel / 6
            tinta = misturar(cor(CIANO_ESCURO, 0.30), cor(CIANO, 0.95), f)
            if self._brilho > 0:
                tinta = misturar(tinta, cor(COBRE, 0.6 + 0.4 * f), self._brilho)
            p.setPen(QPen(tinta, 1.2 + 0.5 * f, Qt.SolidLine, Qt.RoundCap))
            p.drawLines(linhas)

    def _pintar_setas(self, p: QPainter, r: float) -> None:
        gesto = self._gesto or self._estado.gesto
        for dx, dy in _SETAS.get(gesto, ()):
            forca = 0.35
            tempo = (self._relogio() - self._desde) * 1.1
            for n in range(3):
                d = r * (0.70 + 0.055 * n)
                acesa = max(0.0, math.cos((tempo - n * 0.16) * 2 * math.pi)) ** 2
                p.setPen(QPen(misturar(cor(COBRE, forca + 0.4 * acesa), cor(COBRE, 1), self._brilho), 2.4,
                              Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                a, b = r * 0.026, r * 0.062
                x, y = dx * d, dy * d
                caminho = QPainterPath(QPointF(x - dx * a - dy * b, y - dy * a - dx * b))
                caminho.lineTo(x + dx * a, y + dy * a)
                caminho.lineTo(x - dx * a + dy * b, y - dy * a + dx * b)
                p.setBrush(Qt.NoBrush)
                p.drawPath(caminho)

    def _pintar_ideal(self, p: QPainter, r: float) -> None:
        varias = self._gesto == "zoom"
        escala = r / 206 * (0.62 if varias else 0.9)
        espelhar = bool(self._maos) and "direita" not in self._maos and not varias
        chave = (self._gesto, round(escala, 3), espelhar)
        if self._forma is None or self._forma[0] != chave:
            pontos = self._modelo or [(x - CENTRO[0], y - CENTRO[1]) for x, y in postura(self._gesto)]
            forma = silhueta(pontos, escala)
            if varias:
                d = r * 0.42
                forma = QTransform.fromTranslate(d, 0).map(forma) + \
                    QTransform().translate(-d, 0).scale(-1, 1).map(forma)
            elif espelhar:
                forma = QTransform.fromScale(-1, 1).map(forma)
            self._forma = (chave, forma)
        sozinho = not self._maos
        p.setBrush(_some_no_pulso(cor(CIANO, 0.10 if sozinho else 0.05), escala))
        p.setPen(QPen(_some_no_pulso(cor(CIANO, 0.7 if sozinho else 0.42), escala), 1.5,
                      Qt.SolidLine if sozinho else Qt.DashLine))
        p.drawPath(self._forma[1])

    def _pintar_rastro(self, p: QPainter, lugares) -> None:
        em_movimento = self._gesto_atual() in _SETAS
        for mao, x, y, escala in lugares:
            px, py = mao.pontos[12]
            mao.trilha.append((x + px * escala, y + py * escala) if em_movimento else None)
            pontos = [QPointF(*q) for q in mao.trilha if q]
            if len(pontos) < 3 or (pontos[0] - pontos[-1]).manhattanLength() < 14:
                continue
            g = QLinearGradient(pontos[0], pontos[-1])
            g.setColorAt(0, cor(COBRE, 0))
            g.setColorAt(1, cor(COBRE, 0.5 * self._presenca))
            caminho = QPainterPath(pontos[0])
            for q in pontos[1:]:
                caminho.lineTo(q)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QBrush(g), max(3.0, 9 * escala), Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
            p.drawPath(caminho)

    def _pintar_ausencia(self, p: QPainter, r: float) -> None:
        forma = getattr(self, "_vazio", None)
        if forma is None or forma[0] != round(r):
            pontos = [(x - CENTRO[0], y - CENTRO[1]) for x, y in postura("mover")]
            forma = self._vazio = (round(r), silhueta(pontos, r / 206 * 0.9))
        parado = self._estado.situacao in (Situacao.PARADO, Situacao.ERRO)
        pulso = 0.5 + 0.5 * math.sin((self._relogio() - self._desde) * 2)
        escala = r / 206 * 0.9
        p.setBrush(_some_no_pulso(cor(CIANO, 0.05), escala))
        p.setPen(QPen(_some_no_pulso(cor(CIANO, 0.22 if parado else 0.24 + 0.2 * pulso), escala), 1.5))
        p.drawPath(forma[1])

    def definir_alvos(self, alvos) -> None:
        self._alvos = list(alvos)
        self.update()

    def ponto_da_mao(self) -> tuple[float, float] | None:
        if not self.ao_vivo or not self._maos:
            return None
        _cx, _cy, raio = self._medidas()
        _, mao = sorted(self._maos.items())[0]
        x, y, escala = self._lugar(mao, raio, False)
        px, py = mao.ancora
        return (x + px * escala) / raio, (y + py * escala) / raio

    def _pintar_alvos(self, p: QPainter, r: float) -> None:
        ponto = self.ponto_da_mao() if self._alvos else None
        if ponto:
            q = QPointF(ponto[0] * r, ponto[1] * r)
            p.setPen(QPen(cor(COBRE, 0.95), 2.2))
            p.setBrush(cor("#0b1d26", 0.6))
            p.drawEllipse(q, 9, 9)
        for x, y, feito in self._alvos:
            centro = QPointF(x * r, y * r)
            anel = max(20.0, r * 0.085)
            tom = COBRE if feito else CIANO
            p.setPen(QPen(cor(tom, 0.95), 2))
            p.setBrush(cor(tom, 0.35 if feito else 0.12))
            p.drawEllipse(centro, anel, anel)
            p.setPen(Qt.NoPen)
            p.setBrush(cor(tom, 0.95))
            p.drawEllipse(centro, 4, 4)


def dica_de_correcao(mao: MaoLida, gesto: str) -> tuple[str, str] | None:
    from .posturas import extensao
    ideal = extensao(gesto)
    pinca = EM_USO[gesto] if gesto in ("clique", "direito") else ()
    if pinca:
        proporcao = 16 / 9
        a, b = mao.pontos[4], mao.pontos[4 * (pinca[1] + 1)]
        palma = math.hypot((mao.pontos[0][0] - mao.pontos[9][0]) * proporcao, mao.pontos[0][1] - mao.pontos[9][1])
        if math.hypot((a[0] - b[0]) * proporcao, a[1] - b[1]) > palma * 0.35:
            return "encostar", str(pinca[1])
        return None
    if gesto == "quatro_dedos" and not ponte.polegar_recolhido(mao):
        return "dobrar", "0"
    for dedo in range(5):
        if dedo == 0 and gesto != "joia":
            continue
        if ideal[dedo] > 0.8 and mao.dedos[dedo] < 0.55:
            return "esticar", str(dedo)
        if ideal[dedo] < 0.3 and mao.dedos[dedo] > 0.6:
            return "dobrar", str(dedo)
    return None


__all__ = ["Palco", "dica_de_correcao"]
