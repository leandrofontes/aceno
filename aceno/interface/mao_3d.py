from __future__ import annotations

import logging

from PySide6.QtGui import QCursor, QGuiApplication

from ..contratos import Estado, Situacao

logger = logging.getLogger(__name__)


def _nova_camada():
    import config
    from core.hologram_overlay import HologramOverlay
    return HologramOverlay(hand_size_px=config.HOLOGRAM_HAND_SIZE_PX, opacity=config.HOLOGRAM_OPACITY,
                           target_fps=config.HOLOGRAM_FPS, particles_enabled=False, style=config.HOLOGRAM_STYLE)


class Mao3D:
    def __init__(self, nova_camada=_nova_camada):
        self._nova_camada = nova_camada
        self._camada = None
        self._falhou = False
        self._posicao = None

    def definir_ligada(self, sim: bool) -> None:
        if sim and self._camada is None and not self._falhou:
            try:
                camada = self._nova_camada()
                self._camada = camada if camada.available else None
            except Exception:
                logger.exception("Mão 3D indisponível")
            self._falhou = self._camada is None
        if self._camada is not None:
            self._camada.set_enabled(sim)

    def atualizar(self, estado: Estado) -> None:
        if self._camada is None:
            return
        mao = next((m for m in estado.maos if m.dominante), None) if estado.situacao is Situacao.ATIVO else None
        if estado.cursor is not None:
            self._posicao = estado.cursor
        elif self._posicao is None or mao is None:
            tela, ponto = QGuiApplication.primaryScreen(), QCursor.pos()
            self._posicao = ponto.x() * tela.devicePixelRatio(), ponto.y() * tela.devicePixelRatio()
        escala = QGuiApplication.primaryScreen().devicePixelRatio() if self._camada.logical_pixels else 1.0
        x, y = (v / escala for v in self._posicao)
        self._camada.set_frame_aspect(estado.proporcao)
        self._camada.update_pose(mao.pontos if mao else None, x, y)
        self._camada.paint()

    def fechar(self) -> None:
        if self._camada is not None:
            self._camada.close()
            self._camada = None
