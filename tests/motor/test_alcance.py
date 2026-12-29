import random

import pytest

from aceno.contratos import Ajustes, Modo
from aceno.motor.calibracao import calcular_area
from aceno.motor.eventos import Tipo
from aceno.motor.ponteiro import Ponteiro, precisao
from tests.motor.apoio import Ator, novo, rodar
from tests.synthetic_hand import FakeClock

CANTOS = ((0.3, 0.4), (0.7, 0.4), (0.7, 0.7), (0.3, 0.7), (0.3, 0.4))


@pytest.fixture
def relogio(monkeypatch):
    import pyautogui
    from core import cursor_controller, smoothing

    r = FakeClock(100.0)
    monkeypatch.setattr(cursor_controller, "time", r)
    monkeypatch.setattr(smoothing, "time", r)
    monkeypatch.setattr(pyautogui, "size", lambda: (1920, 1080))
    return r


def _passeio(tamanho):
    ator = Ator(x=0.3, y=0.45, tamanho=tamanho).espera(0.5)
    for x, y in CANTOS:
        ator.ate(0.8, x=x, y=y).espera(0.6)
    return ator


@pytest.mark.parametrize("tamanho", [0.14, 0.22, 0.33])
@pytest.mark.parametrize("velocidade", [0, 25, 50, 75, 100])
@pytest.mark.parametrize("fps", [20, 30])
def test_repetir_o_passeio_alcanca_os_quatro_cantos(tamanho, velocidade, fps, relogio):
    medido = rodar(_passeio(tamanho), fps=fps, semente=1)
    area = calcular_area([q.maos[0].ancora for _, q in medido.quadros if q.maos and q.maos[0].ancora])
    ponteiro = Ponteiro(Ajustes(area=area, velocidade_cursor=velocidade))
    ponteiro.simular(True)
    rec, rng, visitados = novo(), random.Random(2), set()
    ator = _passeio(tamanho)
    for i in range(int(ator.duracao * fps)):
        relogio.t = 100.0 + i / fps
        for ev in rec.processar([ator.em(i / fps, rng)], relogio.t)[0]:
            ponteiro.tratar(ev)
        visitados.add(ponteiro.posicao)
    assert {(0, 0), (1919, 0), (1919, 1079), (0, 1079)} <= visitados


def test_ancora_e_o_ponto_que_move_o_cursor():
    fita = rodar(Ator(x=0.35).espera(0.8).ate(0.5, x=0.6).espera(0.8), fps=30, semente=None)
    ultima = [e for e in fita.eventos if e[1].tipo is Tipo.MOVER][-1][1]
    ancora = fita.quadros[-1][1].maos[0].ancora
    assert (ultima.x, ultima.y) == pytest.approx(ancora, abs=0.004)


def test_ancora_so_da_mao_que_move_o_cursor():
    fita = rodar(Ator(x=0.7).espera(1), Ator(x=0.3, lado="esquerda").espera(1), fps=30)
    maos = fita.quadros[-1][1].maos
    assert [m.ancora is not None for m in maos] == [m.dominante for m in maos] == [True, False]
    fita = rodar(Ator("dois").espera(1), fps=30)
    ultimo = fita.quadros[-1][1]
    assert ultimo.modo is Modo.TELA and ultimo.maos[0].ancora is None


def test_precisao_abranda_o_meio_sem_perder_as_bordas():
    for velocidade in (0, 25, 49):
        assert [precisao(v, velocidade) for v in (0.0, 0.5, 1.0)] == [0.0, 0.5, 1.0]
        assert precisao(0.6, velocidade) - 0.5 < 0.1
        valores = [precisao(i / 100, velocidade) for i in range(101)]
        assert valores == sorted(valores)
    assert precisao(0.6, 50) == 0.6 == precisao(0.6, 100)
