from __future__ import annotations

import math
from typing import Optional

import config as base
from core.cursor_controller import CursorController
from core.smoothing import make_smoother

from ..contratos import Ajustes
from .eventos import Evento, Tipo

DESTRAVAR = 0.025


def area_com_velocidade(area: tuple[float, float, float, float], velocidade: int):
    fator = 1.0 + 0.6 * max(0.0, velocidade / 100.0 - 0.5) / 0.5
    saida = []
    for a, b in ((area[0], area[2]), (area[1], area[3])):
        centro, meia = (a + b) / 2, (b - a) / 2 / fator
        saida.append((centro - meia, centro + meia))
    return saida[0][0], saida[1][0], saida[0][1], saida[1][1]


def precisao(posicao: float, velocidade: int) -> float:
    if velocidade >= 50:
        return posicao
    ganho = 0.65 + 0.35 * velocidade / 50
    u = 2 * max(0.0, min(1.0, posicao)) - 1
    return (1 + ganho * u + (1 - ganho) * u ** 3) / 2


def _interpolar(inicio: float, fim: float, s: float) -> float:
    return inicio + (fim - inicio) * s


class Ponteiro:
    def __init__(self, ajustes: Ajustes, tempo_duplo: float = 0.5) -> None:
        self._trava_clique = tempo_duplo
        self._cursor = CursorController(
            dead_zone_pixels=base.DEAD_ZONE_PIXELS,
            failsafe=False,
            pyautogui_pause=0.0,
            click_freeze_seconds=base.CLICK_FREEZE_SECONDS,
            drag_precision_factor=base.DRAG_PRECISION_FACTOR,
            y_bottom_boost_enabled=base.CURSOR_Y_BOTTOM_BOOST_ENABLED,
            y_bottom_boost_knee=base.CURSOR_Y_BOTTOM_BOOST_KNEE,
            y_bottom_boost_power=base.CURSOR_Y_BOTTOM_BOOST_POWER,
            bottom_reach_enabled=base.CURSOR_BOTTOM_REACH_ENABLED,
            bottom_reach_band_px=base.CURSOR_BOTTOM_REACH_BAND_PX,
            bottom_reach_max_gain=base.CURSOR_BOTTOM_REACH_MAX_GAIN,
            bottom_reach_max_extra_px=base.CURSOR_BOTTOM_REACH_MAX_EXTRA_PX,
        )
        self._ancora: Optional[tuple[float, float]] = None
        self._travado = False
        self.configurar(ajustes)

    def configurar(self, ajustes: Ajustes) -> None:
        self._velocidade = ajustes.velocidade_cursor
        self._cursor.set_area(*area_com_velocidade(ajustes.area, self._velocidade))
        s = ajustes.suavidade / 100.0
        self._filtro = make_smoother(
            "one_euro", freq=base.ONE_EURO_FREQ,
            min_cutoff=_interpolar(2.0, 0.4, s), beta=_interpolar(10.0, 1.5, s),
            d_cutoff=base.ONE_EURO_D_CUTOFF,
        )

    def simular(self, sim: bool) -> None:
        if sim:
            self.soltar()
        self._cursor.drives_os_cursor = not sim

    @property
    def posicao(self) -> Optional[tuple[int, int]]:
        x, y = self._cursor.last_position
        return None if x is None or y is None else (x, y)

    def atualizar_tela(self) -> None:
        import pyautogui

        self._cursor.screen_width, self._cursor.screen_height = pyautogui.size()

    def tratar(self, ev: Evento) -> None:
        real = self._cursor.drives_os_cursor
        if ev.tipo is Tipo.MOVER:
            self._mover(ev.x, ev.y)
        elif ev.tipo is Tipo.CLIQUE:
            if real:
                self._cursor.click()
            self._cursor.freeze(self._trava_clique)
            self._travado, self._ancora = True, None
        elif ev.tipo is Tipo.DIREITO:
            if real:
                self._cursor.right_click()
        elif ev.tipo is Tipo.ARRASTO_INICIO:
            self._destravar()
            if real:
                self._cursor.drag_start()
        elif ev.tipo is Tipo.ARRASTO_FIM:
            self._cursor.drag_end()

    def _mover(self, x: float, y: float) -> None:
        x, y = self._filtro(x, y)
        if self._travado:
            if self._ancora is None:
                self._ancora = (x, y)
            if not self._cursor.is_frozen():
                self._travado = False
            elif math.hypot(x - self._ancora[0], y - self._ancora[1]) > DESTRAVAR:
                self._destravar()
        e, t, d, b = self._cursor.area
        self._cursor.move(
            e + (d - e) * precisao((x - e) / (d - e), self._velocidade),
            t + (b - t) * precisao((y - t) / (b - t), self._velocidade))

    def _destravar(self) -> None:
        if self._travado:
            self._travado = False
            self._cursor.unfreeze()

    def soltar(self) -> None:
        self._cursor.force_release()
        self._filtro.reset()
