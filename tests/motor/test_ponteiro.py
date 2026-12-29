import random

import pytest

from aceno.contratos import Ajustes
from aceno.motor import calibracao, cameras, ponteiro
from aceno.motor.eventos import Evento, Tipo
from tests.motor.apoio import FPS, Ator, novo
from tests.synthetic_hand import FakeClock


@pytest.fixture
def relogio(monkeypatch):
    import pyautogui
    from core import cursor_controller, smoothing

    r = FakeClock(100.0)
    monkeypatch.setattr(cursor_controller, "time", r)
    monkeypatch.setattr(smoothing, "time", r)
    monkeypatch.setattr(pyautogui, "size", lambda: (1920, 1080))
    return r


def _passar(ator, fps, relogio, ajustes=None):
    ajustes = ajustes or Ajustes()
    p, rec, rng = ponteiro.Ponteiro(ajustes), novo(ajustes), random.Random(3)
    posicoes, cliques = [], []
    for i in range(int(ator.duracao * fps)):
        t = i / fps
        relogio.t = 100.0 + t
        for ev in rec.processar([ator.em(t, rng)], relogio.t)[0]:
            p.tratar(ev)
            if ev.tipo in (Tipo.CLIQUE, Tipo.DIREITO):
                cliques.append(p.posicao)
        posicoes.append((t, p.posicao))
    return p, posicoes, cliques


@pytest.mark.parametrize("fps", FPS)
def test_duplo_clique_cai_no_mesmo_pixel_mesmo_com_a_mao_derivando(fps, relogio):
    ator = (Ator().espera(1.0).ate(0.1, "pinca", dx=0.02).espera(0.05).ate(0.1, "aberta", dx=0.02)
            .espera(0.05).ate(0.1, "pinca", dx=0.02).espera(0.05).ate(0.1, "aberta").espera(0.5))
    _, _, cliques = _passar(ator, fps, relogio)
    assert len(cliques) == 2 and cliques[0] == cliques[1]


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("gesto", ["pinca", "pinca_medio", "dois", "punho"])
def test_fazer_um_gesto_quase_nao_tira_o_cursor_do_alvo(gesto, fps, relogio):
    ator = Ator().espera(1.0).ate(0.18, gesto).espera(0.2)
    _, posicoes, _ = _passar(ator, fps, relogio)
    x0, y0 = [p for t, p in posicoes if t < 0.98][-1]
    assert max(max(abs(p[0] - x0), abs(p[1] - y0)) for t, p in posicoes if t > 1.0) <= 14


def test_depois_do_clique_o_cursor_volta_a_seguir_sem_esperar(relogio):
    ator = Ator().espera(1.0).ate(0.1, "pinca").espera(0.05).ate(0.1, "aberta").ate(0.35, dx=1.5).espera(0.6)
    _, posicoes, _ = _passar(ator, 30, relogio)
    no_clique = [p for t, p in posicoes if t < 1.2][-1]
    logo = [p for t, p in posicoes if t < 1.55][-1]
    assert logo[0] - no_clique[0] > 100


@pytest.mark.parametrize("velocidade", [0, 50, 100])
def test_todos_os_cantos_alcancaveis_em_qualquer_velocidade(velocidade, relogio):
    p = ponteiro.Ponteiro(Ajustes(velocidade_cursor=velocidade))
    for x, y, canto in ((0.02, 0.02, (0, 0)), (0.98, 0.98, (1919, 1079))):
        for _ in range(60):
            relogio.advance(0.05)
            p.tratar(Evento(Tipo.MOVER, x=x, y=y))
        assert p.posicao == canto


def test_velocidade_muda_quanto_o_cursor_anda():
    def largura(v):
        e, _, d, _ = ponteiro.area_com_velocidade((0.2, 0.2, 0.8, 0.8), v)
        return d - e
    assert largura(0) == largura(50) == pytest.approx(0.6)
    assert largura(100) < 0.5


def test_area_calibrada_de_um_lado_so(relogio):
    p = ponteiro.Ponteiro(Ajustes(area=(0.55, 0.3, 0.95, 0.7)))
    for _ in range(60):
        relogio.advance(0.05)
        p.tratar(Evento(Tipo.MOVER, x=0.75, y=0.5))
    assert p.posicao[0] == pytest.approx(960, abs=3)
    assert p.posicao[1] == pytest.approx(540, abs=3)


def test_simulado_calcula_mas_nao_toca_no_mouse(relogio):
    import pyautogui

    p = ponteiro.Ponteiro(Ajustes())
    p.simular(True)
    for tipo in (Tipo.MOVER, Tipo.CLIQUE, Tipo.DIREITO, Tipo.ARRASTO_INICIO, Tipo.ARRASTO_FIM):
        p.tratar(Evento(tipo, x=0.5, y=0.5))
    assert p.posicao is not None
    for nome in ("moveTo", "click", "rightClick", "mouseDown", "mouseUp"):
        assert not getattr(pyautogui, nome).called


def test_soltar_larga_o_botao(relogio):
    import pyautogui

    p = ponteiro.Ponteiro(Ajustes())
    p.tratar(Evento(Tipo.ARRASTO_INICIO))
    assert pyautogui.mouseDown.call_count == 1
    p.soltar()
    p.soltar()
    assert pyautogui.mouseUp.call_count == 1


def _passeio(x0, y0, x1, y1, n=100):
    cantos = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, 0.0)
            for a, b in zip(cantos, cantos[1:]) for i in range(n)]


def test_calcular_area_ignora_ponto_perdido():
    pontos = _passeio(0.2, 0.3, 0.8, 0.7)
    pontos[50] = (0.0, 5.0, 0.0)
    pontos[60] = (float("nan"), 0.5, 0.0)
    assert calibracao.calcular_area(pontos) == pytest.approx((0.218, 0.312, 0.782, 0.688), abs=0.01)


@pytest.mark.parametrize("pontos", [[], [(0.5, 0.5, 0)] * 50, _passeio(0.4, 0.1, 0.5, 0.9), _passeio(0.1, 0.5, 0.9, 0.55)])
def test_movimento_pequeno_e_recusado(pontos):
    with pytest.raises(ValueError, match="movimento_pequeno"):
        calibracao.calcular_area(pontos)


def test_listar_cameras_nao_abre_nenhuma():
    lista = cameras.listar()
    assert [i for i, _ in lista] == list(range(len(lista)))
    assert all(isinstance(nome, str) and nome for _, nome in lista)


def test_listar_cameras_sem_o_servico_do_windows(monkeypatch):
    def falhar():
        raise OSError
    monkeypatch.setattr(cameras, "_enumerar", falhar)
    assert cameras.listar() == []
