from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from aceno.contratos import Estado, MaoLida, Situacao
from aceno.interface.mao_3d import Mao3D
from aceno.interface.telas.inicio import Inicio
from aceno.textos import t

MAO = MaoLida(((0.5, 0.5, 0.0),) * 21, "direita", (1.0,) * 5, True)
ATIVO = Estado(Situacao.ATIVO, maos=(MAO,), cursor=(400, 300))


def _camada(**k):
    return MagicMock(**{"available": True, "logical_pixels": False, **k})


def test_acompanha_o_cursor_e_some_sem_mao(app):
    camada = _camada()
    m = Mao3D(lambda: camada)
    m.definir_ligada(True)
    m.atualizar(ATIVO)
    camada.update_pose.assert_called_with(MAO.pontos, 400.0, 300.0)
    m.atualizar(replace(ATIVO, cursor=None))
    camada.update_pose.assert_called_with(MAO.pontos, 400.0, 300.0)
    m.atualizar(replace(ATIVO, situacao=Situacao.PAUSADO))
    assert camada.update_pose.call_args.args[0] is None
    m.definir_ligada(False)
    camada.set_enabled.assert_called_with(False)


def test_desenho_sem_opengl_converte_a_escala(app, monkeypatch):
    camada = _camada(logical_pixels=True)
    m = Mao3D(lambda: camada)
    m.definir_ligada(True)
    monkeypatch.setattr("aceno.interface.mao_3d.QGuiApplication",
                        MagicMock(**{"primaryScreen.return_value.devicePixelRatio.return_value": 1.25}))
    m.atualizar(ATIVO)
    camada.update_pose.assert_called_with(MAO.pontos, 320.0, 240.0)


@pytest.mark.parametrize("fabrica", [lambda: _camada(available=False), MagicMock(side_effect=RuntimeError)])
def test_sem_suporte_nao_derruba_nem_insiste(app, fabrica):
    chamadas = []
    m = Mao3D(lambda: (chamadas.append(1), fabrica())[1])
    m.definir_ligada(True)
    m.definir_ligada(True)
    m.atualizar(ATIVO)
    m.fechar()
    assert len(chamadas) == 1


def test_inicio_avisa_pouca_luz(mundo):
    tela = Inicio(mundo.controle, MagicMock())
    tela.receber(Estado(Situacao.ATIVO, pouca_luz=True))
    assert tela.dica.text() == t("inicio.dica.pouca_luz")
    assert tela._valores["camera"].text() == t("camera.pouca_luz")
