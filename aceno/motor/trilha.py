from __future__ import annotations

import math
from collections import deque
from typing import Optional

SUAVIZAR_TAMANHO = 0.3


class Trilha:
    def __init__(self, duracao: float = 0.8) -> None:
        self.duracao = duracao
        self._amostras: deque[tuple[float, float, float]] = deque()

    def limpar(self) -> None:
        self._amostras.clear()

    def adicionar(self, agora: float, x: float, y: float) -> None:
        self._amostras.append((agora, x, y))
        while agora - self._amostras[0][0] > self.duracao:
            self._amostras.popleft()

    def deslocamento(self, janela: float) -> tuple[float, float]:
        if not self._amostras:
            return 0.0, 0.0
        t, x, y = self._amostras[-1]
        for ta, xa, ya in self._amostras:
            if t - ta <= janela + 1e-6:
                return x - xa, y - ya
        return 0.0, 0.0

    def parada_por(self, janela: float, raio: float) -> bool:
        if not self._amostras:
            return False
        t, x, y = self._amostras[-1]
        for ta, xa, ya in reversed(self._amostras):
            if math.hypot(x - xa, y - ya) > raio:
                return False
            if t - ta >= janela - 1e-6:
                return True
        return False

    def velocidade(self, janela: float = 0.1) -> float:
        if len(self._amostras) < 2:
            return 0.0
        t, x, y = self._amostras[-1]
        antiga: Optional[tuple[float, float, float]] = None
        for amostra in reversed(self._amostras):
            if amostra[0] < t:
                antiga = amostra
            if t - amostra[0] >= janela - 1e-6:
                break
        if antiga is None:
            return 0.0
        return math.hypot(x - antiga[1], y - antiga[2]) / (t - antiga[0])


class TamanhoSuave:
    def __init__(self) -> None:
        self.valor: Optional[float] = None
        self._t = 0.0

    def atualizar(self, medida: float, agora: float) -> float:
        if self.valor is None:
            self.valor = medida
        else:
            alfa = 1.0 - math.exp(-max(0.0, agora - self._t) / SUAVIZAR_TAMANHO)
            self.valor += alfa * (medida - self.valor)
        self._t = agora
        return self.valor


class TrilhaMao(Trilha):
    def __init__(self, duracao: float = 0.8) -> None:
        super().__init__(duracao)
        self._reiniciar()

    def _reiniciar(self) -> None:
        self.x = self.y = 0.0
        self._t = 0.0
        self._tamanho = TamanhoSuave()
        self._anterior: Optional[tuple[float, float]] = None

    def limpar(self) -> None:
        super().limpar()
        self._reiniciar()

    def recomecar(self) -> None:
        super().limpar()
        self.adicionar(self._t, self.x, self.y)

    def seguir(self, agora: float, ponto: tuple[float, float], tamanho: float) -> None:
        escala = self._tamanho.atualizar(tamanho, agora)
        if self._anterior is not None:
            self.x += (ponto[0] - self._anterior[0]) / escala
            self.y += (ponto[1] - self._anterior[1]) / escala
        self._anterior = ponto
        self._t = agora
        self.adicionar(agora, self.x, self.y)
