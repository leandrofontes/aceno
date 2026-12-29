from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from functools import lru_cache
from typing import Sequence

import numpy as np
from PySide6.QtCore import QByteArray, QDataStream, QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)

from .posturas import CENTRO, XY, do_modelo, extensao, postura
from .tema import COBRE, cor, misturar

RAIOS = ((25, 21.5, 18, 14.5), (20.5, 17.5, 15.8, 13), (21, 18, 16.2, 13.5), (20, 17.2, 15.4, 12.8), (18, 15, 13.4, 11))
_LUZ = (-0.52, -0.6)
_CAPA = [(math.cos(a), math.sin(a)) for a in (math.pi * i / 6 for i in range(1, 6))]
_OSSOS = [(0 if j == 1 else d * 4 + j - 1, d * 4 + j) for d in range(5) for j in range(1, 5)] + [(5, 9), (9, 13), (13, 17)]
_COSSENO, _SENO = np.array(_CAPA).T
_DEFINICAO = 1.25
_MARGEM = 34


@dataclass(frozen=True)
class Tom:
    contorno: str = "#9fd3e3"
    borda: str = "#0a1c25"
    meio: str = "#2a5b6d"
    luz: str = "#a4d9e8"


TOM_VIVO = Tom()
TOM_APAGADO = Tom("#4d6a77", "#0f1f28", "#27424e", "#5f8294")
TOM_CLARO = Tom("#7fb3c4", "#0f242e", "#2f5c6d", "#86b9ca")
TOM_ESCOLHIDO = Tom("#a5dbea", "#0f2a35", "#37748a", "#a5dbea")
TOM_PAUSA = Tom("#7b8f99", "#0f181d", "#34454e", "#93a5af")


@lru_cache(maxsize=64)
def _cores(tom: Tom, camadas: int) -> tuple[QColor, ...]:
    borda, meio, luz = cor(tom.borda), cor(tom.meio), cor(tom.luz)
    saida = []
    for i in range(camadas):
        t = i / (camadas - 1)
        saida.append(misturar(borda, meio, t / 0.6) if t < 0.6 else misturar(meio, luz, (t - 0.6) / 0.4 * 0.62))
    return tuple(saida)


def _catmull(a: float, b: float, c: float, d: float, t: float) -> float:
    return b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))


_VERTICE = np.dtype([("tipo", ">i4"), ("x", ">f8"), ("y", ">f8")])


def _caminhos(contornos: Sequence[np.ndarray]) -> list[QPainterPath]:
    pontos = np.concatenate(contornos, 1)
    vertices = np.empty(pontos.shape[1], _VERTICE)
    vertices["tipo"] = 1
    vertices["tipo"][np.cumsum([0] + [c.shape[1] for c in contornos[:-1]])] = 0
    saida = []
    for camada in pontos:
        vertices["x"], vertices["y"] = camada[:, 0], camada[:, 1]
        dados = struct.pack(">i", len(vertices)) + vertices.tobytes() + struct.pack(">ii", 0, Qt.WindingFill.value)
        caminho = QPainterPath()
        QDataStream(QByteArray(dados)) >> caminho
        saida.append(caminho)
    return saida


class _Tubo:
    def __init__(self, pontos: Sequence[XY], raios: Sequence[float], passos: int = 4, afina: int = 0):
        n = len(pontos)
        antes = (2 * pontos[0][0] - pontos[1][0], 2 * pontos[0][1] - pontos[1][1])
        depois = (2 * pontos[-1][0] - pontos[-2][0], 2 * pontos[-1][1] - pontos[-2][1])
        ext = [antes, *pontos, depois]
        centro = []
        for s in range(n - 1):
            a, b, c, d = ext[s:s + 4]
            for j in range(passos + (s == n - 2)):
                t = j / passos
                centro.append((_catmull(a[0], b[0], c[0], d[0], t), _catmull(a[1], b[1], c[1], d[1], t),
                               raios[s] + (raios[s + 1] - raios[s]) * t))
        self.afina = afina
        self.amostras = []
        self.dobras = []
        for i, (x, y, r) in enumerate(centro):
            ax, ay, _ = centro[max(0, i - 1)]
            bx, by, _ = centro[min(len(centro) - 1, i + 1)]
            m = math.hypot(bx - ax, by - ay) or 1.0
            tx, ty = (bx - ax) / m, (by - ay) / m
            if self.amostras:
                _x, _y, ux, uy, _r = self.amostras[-1]
                if ux * tx + uy * ty < 0.8:
                    self.dobras.append((x, y, r))
            self.amostras.append((x, y, tx, ty, r))
        self._colunas = np.array(self.amostras).T

    def contornos(self, avancos, larguras, escala: float, encolher=0.0) -> np.ndarray:
        x, y, tx, ty, r = self._colunas
        avanco, k = np.asarray(avancos)[:, None], np.asarray(larguras)[:, None]
        rk = np.maximum(0.3, r * k - np.reshape(encolher, (-1, 1))) * escala
        afinando = bool(self.afina and avanco[0, 0])
        if afinando:
            inicio = np.rint(self.afina * avanco).astype(int)
            n = np.arange(len(x)) - inicio
            rampa = np.sin((np.clip(n, 0, 7) + 0.2) / 7.2 * math.pi / 2) ** np.minimum(1.25, 2 * avanco)
            rk = np.where(n < 7, rk * rampa, rk)
        d = r * (1 - k) * 0.55
        px, py = (x + _LUZ[0] * d) * escala, (y + _LUZ[1] * d) * escala
        if afinando:
            quais = np.maximum(np.arange(len(x)), inicio)
            linhas = np.arange(len(k))[:, None]
            px, py, rk, tx, ty = px[linhas, quais], py[linhas, quais], rk[linhas, quais], tx[quais], ty[quais]
        else:
            tx, ty = np.broadcast_to(tx, px.shape), np.broadcast_to(ty, px.shape)

        def capa(i, sentido):
            cx, cy = tx[:, i:i + 1 or None], ty[:, i:i + 1 or None]
            raio = sentido * rk[:, i:i + 1 or None]
            return (px[:, i:i + 1 or None] + (cx * _SENO - cy * _COSSENO) * raio,
                    py[:, i:i + 1 or None] + (cx * _COSSENO + cy * _SENO) * raio)

        partes = [(px - ty * rk, py + tx * rk), capa(-1, 1), ((px + ty * rk)[:, ::-1], (py - tx * rk)[:, ::-1])]
        if not afinando:
            partes.append(capa(0, -1))
        return np.stack([np.concatenate([parte[eixo] for parte in partes], 1) for eixo in (0, 1)], 2)

    def juntas(self, k: float, escala: float, encolher: float):
        for x, y, r in self.dobras:
            rk, d = max(0.3, r * k - encolher) * escala, r * (1 - k) * 0.55
            yield QPointF((x + _LUZ[0] * d) * escala, (y + _LUZ[1] * d) * escala), rk

    @staticmethod
    def _capa(amostra, k, escala, encolher, sentido) -> list[QPointF]:
        x, y, tx, ty, r = amostra
        rk, d = max(0.3, r * k - encolher) * escala, r * (1 - k) * 0.55
        px, py = (x + _LUZ[0] * d) * escala, (y + _LUZ[1] * d) * escala
        return [QPointF(px + sentido * (-ty * c + tx * s) * rk, py + sentido * (tx * c + ty * s) * rk) for c, s in _CAPA]


class _Palma:
    PROFUNDIDADE = 27.0

    def __init__(self, p: Sequence[XY]):
        pulso, i, m, a, n = p[0], p[5], p[9], p[13], p[17]
        vx, vy = n[0] - i[0], n[1] - i[1]
        ux, uy = m[0] - pulso[0], m[1] - pulso[1]
        self.u, self.v = (ux, uy), (vx, vy)

        def q(base, fv=0.0, fu=0.0):
            return base[0] + vx * fv + ux * fu, base[1] + vy * fv + uy * fu

        def meio(b, t):
            return pulso[0] + (b[0] - pulso[0]) * t, pulso[1] + (b[1] - pulso[1]) * t

        pontos = [q(i, -0.17, 0.0), q(i, 0.03, 0.10), q(m, 0.0, 0.12), q(a, 0.0, 0.11), q(n, 0.02, 0.09),
                  q(n, 0.15, -0.02), q(meio(n, 0.55), 0.27), q(pulso, 0.42, 0.06), q(pulso, 0.33, -0.2),
                  q(pulso, 0.33, -0.5), q(pulso, -0.33, -0.5), q(pulso, -0.31, -0.2), q(pulso, -0.36, 0.08),
                  q(meio(i, 0.35), -0.24), q(meio(i, 0.7), -0.18)]
        contorno, total = [], len(pontos)
        for s in range(total):
            b0, b1, b2, b3 = (pontos[(s + j - 1) % total] for j in range(4))
            for j in range(4):
                t = j / 4
                contorno.append((_catmull(b0[0], b1[0], b2[0], b3[0], t), _catmull(b0[1], b1[1], b2[1], b3[1], t)))
        self.amostras = []
        giro = 1 if vx * uy - vy * ux < 0 else -1
        for j, (x, y) in enumerate(contorno):
            ax, ay = contorno[j - 1]
            bx, by = contorno[(j + 1) % len(contorno)]
            c = math.hypot(bx - ax, by - ay) or 1.0
            self.amostras.append((x, y, -(by - ay) / c * giro, (bx - ax) / c * giro))
        self._colunas = np.array(self.amostras).T
        self.tenar = q(meio(i, 0.42), 0.12)
        self.hipotenar = q(meio(n, 0.42), 0.04)
        self.centro = q(meio(m, 0.62), 0.05)

    def contornos(self, larguras, escala: float, encolher=0.0) -> np.ndarray:
        x, y, nx, ny = self._colunas
        fundo = self.PROFUNDIDADE * (1 - np.asarray(larguras)[:, None])
        encolher = np.reshape(encolher, (-1, 1))
        return np.stack(((x + nx * (fundo + encolher) + _LUZ[0] * 0.4 * fundo) * escala,
                         (y + ny * (fundo + encolher) + _LUZ[1] * 0.4 * fundo) * escala), 2)

    def forma(self, k: float, escala: float, encolher: float) -> QPainterPath:
        return _caminhos([self.contornos((k,), escala, encolher)])[0]

    def modelar(self, pintor: QPainter, escala: float, tom: Tom) -> None:
        forma = self.forma(0.5, escala, 0)
        for (x, y), raio, tinta in ((self.centro, 62, cor(tom.borda, 0.42)), (self.tenar, 58, cor(tom.luz, 0.30)),
                                    (self.hipotenar, 46, cor(tom.luz, 0.17))):
            g = QRadialGradient(QPointF(x * escala, y * escala), raio * escala)
            g.setColorAt(0, tinta)
            meia = QColor(tinta)
            meia.setAlphaF(tinta.alphaF() * 0.45)
            g.setColorAt(0.5, meia)
            tinta = QColor(tinta)
            tinta.setAlphaF(0)
            g.setColorAt(1, tinta)
            pintor.setBrush(g)
            pintor.drawPath(forma)


_FATIAS = ((1.36, 0.08), (1.22, 0.13), (1.08, 0.22))


def _sombra(pintor, tubo, formas, escala) -> None:
    pintor.translate(3 * escala, 4 * escala)
    for (k, alfa), forma in zip(_FATIAS, formas):
        pintor.setBrush(QColor(2, 9, 13, round(255 * alfa)))
        pintor.drawPath(forma)
        _arredondar(pintor, [tubo], k, escala, 0)


def _arredondar(pintor, tubos, k, escala, encolher) -> None:
    for tubo in tubos:
        for centro, raio in tubo.juntas(k, escala, encolher):
            pintor.drawEllipse(centro, raio, raio)


def _tela_vazia(area: QRectF, resolucao: float) -> tuple[QImage, QPainter]:
    imagem = QImage(math.ceil(area.width() * resolucao), math.ceil(area.height() * resolucao),
                    QImage.Format_ARGB32_Premultiplied)
    imagem.fill(0)
    p = QPainter(imagem)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.scale(resolucao, resolucao)
    p.translate(-area.topLeft())
    return imagem, p


def _colar(pintor, area: QRectF, imagem: QImage, resolucao: float) -> None:
    pintor.setRenderHint(QPainter.SmoothPixmapTransform)
    pintor.drawImage(QRectF(area.x(), area.y(), imagem.width() / resolucao, imagem.height() / resolucao), imagem)


def _area_de(pontos, escala: float) -> QRectF:
    xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
    return QRectF(QPointF((min(xs) - _MARGEM) * escala, (min(ys) - _MARGEM) * escala),
                  QPointF((max(xs) + _MARGEM) * escala, (max(ys) + _MARGEM) * escala))


def _fio(escala: float) -> float:
    return min(1.0, 0.7 / escala)


def _pintar_grupo(pintor, area, resolucao, tubos, palma, escala, tom, bordas=None) -> None:
    pixels = escala * resolucao
    camadas = 6 if pixels < 0.5 or not palma else 8
    cores = _cores(tom, camadas)
    avancos = [i / camadas for i in range(camadas)]
    larguras = [1 - a ** 0.95 * 0.94 for a in avancos]
    fio = _fio(escala)
    pintor.setPen(Qt.NoPen)

    folgas = (0.0, fio)
    bordas_da_palma = _caminhos([palma.contornos((1, 1), escala, folgas)]) if palma else []
    bordas = bordas or _caminhos([tubo.contornos((0, 0), (1.0, 1.0), escala, folgas) for tubo in tubos])

    def silhueta_inteira(qual):
        if palma:
            pintor.drawPath(bordas_da_palma[qual])
        pintor.drawPath(bordas[qual])
        _arredondar(pintor, tubos, 1.0, escala, folgas[qual])

    pintor.setBrush(cor(tom.contorno))
    silhueta_inteira(0)
    pintor.save()
    pintor.translate(0.6, 0.7)
    pintor.setBrush(cores[0])
    silhueta_inteira(1)
    metade = resolucao * (0.5 if pixels > 0.7 else 1.0)
    volume, p = _tela_vazia(area, metade)
    da_palma = [i for i in range(1, camadas) if avancos[i] < 0.67] if palma else []
    formas_da_palma = _caminhos([palma.contornos([larguras[i] for i in da_palma], escala, fio)]) if palma else []
    formas = _caminhos([tubo.contornos(avancos[1:], larguras[1:], escala, fio) for tubo in tubos])
    for i in range(1, camadas):
        p.setBrush(cores[i])
        if i <= len(formas_da_palma):
            p.drawPath(formas_da_palma[i - 1])
            if i == len(formas_da_palma):
                palma.modelar(p, escala, tom)
                p.setBrush(cores[i])
        p.drawPath(formas[i - 1])
        _arredondar(p, tubos, larguras[i], escala, fio)
    p.end()
    _colar(pintor, area, volume, metade)
    pintor.restore()


def _pintar_corpo(pintor, area, resolucao, pontos, dedos, escala, tom) -> None:
    fila = [list(pontos[1 + d * 4:5 + d * 4]) for d in range(5)]
    pulso = pontos[0]
    todos, dobrados = [], []
    for d, dedo in enumerate(fila):
        if d == 0:
            tubo = _tubo_do_polegar(pulso, dedo)
            surge = dedo[0], entre_pontos(dedo[0], dedo[1], 1.15)
        else:
            base = (dedo[0][0] + (pulso[0] - dedo[0][0]) * 0.13, dedo[0][1] + (pulso[1] - dedo[0][1]) * 0.13)
            if dedos[d] > 0.4:
                tubo = _Tubo([base, *dedo], (RAIOS[d][0], *RAIOS[d]), afina=7)
            else:
                tubo = _Tubo(dedo, RAIOS[d])
            surge = entre_pontos(dedo[0], pulso, 0.10), entre_pontos(dedo[0], dedo[1], 0.34)
        if dedos[d] > 0.8:
            todos.append(tubo)
        else:
            if d == 0 or dedos[d] > 0.4:
                todos.append(tubo)
            dobrados.append((tubo, surge))
    _pintar_grupo(pintor, area, resolucao, todos, _Palma(pontos), escala, tom)
    for tubo, surge in reversed(dobrados):
        _pintar_na_frente(pintor, resolucao, tubo, surge, escala, tom)


def _tubo_do_polegar(pulso: XY, dedo: Sequence[XY]) -> _Tubo:
    base = (pulso[0] * 0.5 + dedo[0][0] * 0.5, pulso[1] * 0.5 + dedo[0][1] * 0.5 - 8)
    return _Tubo([base, *dedo], (21, *RAIOS[0]), passos=6, afina=9)


def entre_pontos(a: XY, b: XY, t: float) -> XY:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _pintar_na_frente(pintor, resolucao, tubo, surge, escala, tom) -> None:
    area = _area_de(tubo.amostras, escala)
    imagem, p = _tela_vazia(area, resolucao)
    sombra, q = _tela_vazia(area, resolucao * 0.4)
    formas = _caminhos([tubo.contornos((0,) * 5, [k for k, _ in _FATIAS] + [1.0, 1.0], escala,
                                       (0, 0, 0, 0, _fio(escala)))])
    _sombra(q, tubo, formas[:3], escala)
    q.end()
    _colar(p, area, sombra, resolucao * 0.4)
    _pintar_grupo(p, area, resolucao, [tubo], None, escala, tom, formas[3:])
    (x0, y0), (x1, y1) = surge
    g = QLinearGradient(QPointF(x0 * escala, y0 * escala), QPointF(x1 * escala, y1 * escala))
    g.setColorAt(0, QColor(0, 0, 0, 0))
    g.setColorAt(1, QColor(0, 0, 0, 255))
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    ux, uy = x1 - x0, y1 - y0
    ponta = tubo.amostras[-1]
    if ((ponta[0] - x0) * ux + (ponta[1] - y0) * uy) / (ux * ux + uy * uy) > 0.3:
        p.fillRect(area.adjusted(-2, -2, 2, 2), g)
    p.end()
    _colar(pintor, area, imagem, resolucao)


def pintar_mao(pintor: QPainter, pontos: Sequence[XY], dedos: Sequence[float], escala: float,
               tom: Tom = TOM_VIVO, em_uso: Sequence[int] = (), brilho: float = 0.0,
               esqueleto: float = 1.0, opacidade: float = 1.0) -> None:
    if opacidade <= 0.01:
        return
    (x0, y0), (xm, ym) = pontos[0], pontos[9]
    braco = [(x0 - (xm - x0) * 0.4 + lado, y0 - (ym - y0) * 0.4) for lado in (-20, 20)]
    area = _area_de([*pontos, *braco], escala)
    resolucao = min(pintor.device().devicePixelRatioF(), max(1.0, _DEFINICAO / escala))
    canto = pintor.deviceTransform().map(area.topLeft())
    area.translate((math.floor(canto.x()) - canto.x()) / resolucao, (math.floor(canto.y()) - canto.y()) / resolucao)
    imagem, p = _tela_vazia(area, resolucao)
    _pintar_corpo(p, area, resolucao, pontos, dedos, escala, tom)
    ux, uy = (xm - x0), (ym - y0)
    g = QLinearGradient(QPointF((x0 + ux * 0.02) * escala, (y0 + uy * 0.02) * escala),
                        QPointF((x0 - ux * 0.36) * escala, (y0 - uy * 0.36) * escala))
    for i in range(7):
        t = i / 6
        g.setColorAt(t, QColor(0, 0, 0, round(255 * (1 - t * t * (3 - 2 * t)))))
    p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
    p.fillRect(area.adjusted(-2, -2, 2, 2), g)
    p.end()
    pintor.save()
    pintor.setRenderHint(QPainter.Antialiasing)
    pintor.setOpacity(pintor.opacity() * opacidade)
    _colar(pintor, area, imagem, resolucao)
    if esqueleto > 0.01:
        _pintar_esqueleto(pintor, pontos, escala, em_uso, brilho, esqueleto)
    pintor.restore()


def _pintar_esqueleto(pintor, pontos, escala, em_uso, brilho, forca) -> None:
    p = [QPointF(x * escala, y * escala) for x, y in pontos]
    ossos = [QLineF(p[a], p[b]) for a, b in _OSSOS]
    pintor.setBrush(Qt.NoBrush)
    pintor.setPen(QPen(cor("#dff6fc", 0.30 * forca), max(1.0, 1.2 * escala), Qt.SolidLine, Qt.FlatCap))
    pintor.drawLines(ossos)
    pintor.setPen(Qt.NoPen)
    r = max(1.3, 2.5 * escala)
    comuns = []
    for i, q in enumerate(p):
        ponta = i and i % 4 == 0
        if ponta and (i // 4 - 1) in em_uso:
            halo = r * (3.4 + 1.6 * brilho)
            pintor.setBrush(cor(COBRE, (0.20 + 0.25 * brilho) * forca))
            pintor.drawEllipse(q, halo, halo)
            pintor.setBrush(misturar(cor(COBRE, forca), cor("#f6dfc6", forca), brilho))
            pintor.drawEllipse(q, r * 2.0, r * 2.0)
        else:
            comuns.append(q)
    for tinta, largura in ((cor("#0b1d26", 0.5 * forca), 3.2 * r), (cor("#e9fbff", 0.92 * forca), 2 * r)):
        pintor.setPen(QPen(tinta, largura, Qt.SolidLine, Qt.RoundCap))
        pintor.drawPoints(comuns)


def silhueta(pontos: Sequence[XY], escala: float) -> QPainterPath:
    def forma(poligono):
        caminho = QPainterPath()
        caminho.setFillRule(Qt.WindingFill)
        caminho.addPolygon(poligono)
        caminho.closeSubpath()
        return caminho

    corpo = _Palma(pontos).forma(1, escala, 0)
    for d in range(5):
        dedo = pontos[1 + d * 4:5 + d * 4]
        tubo = _tubo_do_polegar(pontos[0], dedo) if d == 0 else _Tubo(dedo, RAIOS[d])
        ida, volta = [], []
        for x, y, tx, ty, r in tubo.amostras:
            ida.append(QPointF((x - ty * r) * escala, (y + tx * r) * escala))
            volta.append(QPointF((x + ty * r) * escala, (y - tx * r) * escala))
        ida += tubo._capa(tubo.amostras[-1], 1, escala, 0, 1)
        volta.reverse()
        ida += volta + tubo._capa(tubo.amostras[0], 1, escala, 0, -1)
        corpo = corpo.united(forma(QPolygonF(ida)))
        for x, y, r in tubo.dobras:
            junta = QPainterPath()
            junta.addEllipse(QPointF(x * escala, y * escala), r * escala, r * escala)
            corpo = corpo.united(junta)
    return corpo.simplified()


def miniatura(gesto: str, lado: int, tom: Tom, modelo=None) -> QPixmap:
    if modelo:
        pontos, dedos = do_modelo(modelo)
    else:
        pontos, dedos = [(x - CENTRO[0], y - CENTRO[1]) for x, y in postura(gesto)], extensao(gesto)
    dpr = 2
    imagem = QPixmap(lado * dpr, lado * dpr)
    imagem.setDevicePixelRatio(dpr)
    imagem.fill(Qt.transparent)
    p = QPainter(imagem)
    p.translate(lado / 2, lado / 2)
    if gesto == "zoom":
        for sinal in (-1, 1):
            p.save()
            p.translate(sinal * lado * 0.24, 0)
            p.scale(sinal, 1)
            pintar_mao(p, pontos, dedos, lado / 520, tom, esqueleto=0)
            p.restore()
    else:
        pintar_mao(p, pontos, dedos, lado / 350, tom, esqueleto=0)
    p.end()
    return imagem
