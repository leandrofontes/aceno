import random

import pytest

from aceno.contratos import ConfigGesto
from aceno.motor.eventos import Tipo
from tests.motor.apoio import FPS, Ator, novo, rodar
from tests.synthetic_hand import POSTURAS

PERMITIDO = {"pinca": {"clique"}, "pinca_medio": {"direito"}}
SEMENTES = (None, 1, 2)


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("de", POSTURAS)
def test_ir_e_voltar_entre_quaisquer_posturas(de, fps):
    for para in POSTURAS:
        permitido = PERMITIDO.get(de, set()) | PERMITIDO.get(para, set())
        for passagem in (0.12, 0.25, 0.5):
            ator = Ator(de).espera(0.6).ate(passagem, para).espera(0.35).ate(passagem, de).espera(0.4)
            for semente in (None, 1):
                fita = rodar(ator, fps=fps, semente=semente)
                assert set(fita.acoes) <= permitido, (para, passagem, semente, fita.acoes)


@pytest.mark.parametrize("bloco", range(8))
def test_dedos_fora_de_sincronia_em_qualquer_distancia(bloco):
    for semente in range(bloco * 25, bloco * 25 + 25):
        r = random.Random(semente)
        ator = Ator(
            r.choice(["aberta", "relaxada"]), tamanho=r.choice([0.10, 0.16, 0.22, 0.34]),
            giro=r.uniform(-25, 25), atrasos=[r.uniform(-0.45, 0.45) for _ in range(5)])
        alvo = r.choice(["punho", "punho", "dois", "rock", "tres_dedos", "ele", "joia", "meio_fechada"])
        passagem = r.uniform(0.12, 0.6)
        ator.espera(0.6).ate(passagem, alvo).espera(0.3).ate(passagem, "aberta").espera(0.4)
        for fps in FPS:
            assert rodar(ator, fps=fps, semente=semente).acoes == [], (semente, fps, alvo)


@pytest.mark.parametrize("fps", FPS)
def test_abrir_e_fechar_a_mao_repetidamente(fps):
    ator = Ator().espera(0.6)
    for _ in range(6):
        ator.ate(0.22, "punho").espera(0.05).ate(0.22, "aberta").espera(0.15)
    for semente in SEMENTES:
        assert rodar(ator, fps=fps, semente=semente).acoes == []


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("postura", ["aberta", "relaxada", "punho", "dois", "meio_fechada"])
@pytest.mark.parametrize("borda", [(0.5, 1.35), (1.25, 0.5), (-0.25, 0.5)])
def test_entrar_e_sair_do_quadro(fps, postura, borda):
    x, y = borda
    ator = Ator(postura, x, y).ate(0.45, x=0.5, y=0.5).espera(0.5)
    if postura == "dois" and y == 0.5:
        ator.ate(0.2, "aberta")
    ator.ate(0.45, x=x, y=y)
    for semente in SEMENTES:
        assert rodar(ator, fps=fps, semente=semente).acoes == []


@pytest.mark.parametrize("fps", FPS)
def test_cocar_o_rosto(fps):
    ator = Ator("aberta", 0.6, 0.6).espera(0.6).ate(0.3, "meio_fechada", dy=-1)
    for _ in range(8):
        ator.ate(0.09, "relaxada", dy=0.25).ate(0.09, "meio_fechada", dy=-0.25)
    ator.ate(0.3, "aberta", dy=1).espera(0.3)
    for semente in SEMENTES:
        assert rodar(ator, fps=fps, semente=semente).acoes == []


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("semente", range(12))
def test_gesticular_falando(fps, semente):
    r = random.Random(semente)
    atores = []
    for lado, centro in (("direita", 0.68), ("esquerda", 0.32))[: 1 + semente % 2]:
        ator = Ator("relaxada", centro, 0.5, tamanho=0.17, lado=lado,
                    atrasos=[r.uniform(-0.4, 0.4) for _ in range(5)]).espera(0.6)
        for _ in range(20):
            ator.ate(r.uniform(0.15, 0.5),
                     r.choice(["aberta", "relaxada", "meio_fechada", "punho", "ele", "apontar"]),
                     x=centro + r.uniform(-0.12, 0.12), y=r.uniform(0.3, 0.7))
        atores.append(ator)
    ligados = {g: ConfigGesto(ligado=True) for g in ("joia", "tres_dedos", "quatro_dedos", "rock")}
    assert rodar(*atores, fps=fps, semente=semente, rec=novo(**ligados)).acoes == []


@pytest.mark.parametrize("fps", FPS)
def test_deteccao_que_pisca_nao_vira_mao(fps):
    ator = Ator().espera(4.0)
    fita = rodar(ator, fps=fps, falha=lambda t: int(t * fps) % 12 != 0)
    assert fita.tipos(*Tipo) == []
