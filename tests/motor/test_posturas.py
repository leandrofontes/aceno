import random

import pytest

from aceno.motor.geometria import ler
from aceno.motor.posturas import EXTRAS, Postura, classificar
from tests.synthetic_hand import esqueleto, mao, posar

ESPERADO = {
    "aberta": Postura.ABERTA, "relaxada": Postura.ABERTA, "pinca": Postura.PINCA,
    "pinca_medio": Postura.PINCA, "dois": Postura.DOIS, "dois_frouxo": Postura.DOIS,
    "punho": Postura.PUNHO, "joia": Postura.JOIA, "tres_dedos": Postura.TRES,
    "quatro_dedos": Postura.QUATRO,
    "rock": Postura.ROCK, "apontar": Postura.OUTRA, "ele": Postura.OUTRA,
}


def _classe(m, proporcao=16 / 9, extras=EXTRAS):
    return classificar(ler(m, proporcao), extras=extras)


@pytest.mark.parametrize("lado", ["direita", "esquerda"])
@pytest.mark.parametrize("tamanho", [0.12, 0.22, 0.40])
@pytest.mark.parametrize("nome", ESPERADO)
def test_postura_perto_e_longe_nas_duas_maos(nome, tamanho, lado):
    assert _classe(mao(nome, tamanho=tamanho, lado=lado)) is ESPERADO[nome]


@pytest.mark.parametrize("giro", [-35, -20, 20, 35])
@pytest.mark.parametrize("nome", [n for n in ESPERADO if n != "joia"])
def test_postura_com_a_mao_girada(nome, giro):
    assert _classe(mao(nome, giro=giro)) is ESPERADO[nome]


@pytest.mark.parametrize("proporcao", [4 / 3, 16 / 9])
@pytest.mark.parametrize("nome", ESPERADO)
def test_postura_em_outra_proporcao_de_quadro(nome, proporcao):
    assert _classe(mao(nome, proporcao=proporcao), proporcao) is ESPERADO[nome]


@pytest.mark.parametrize("nome", ESPERADO)
def test_postura_com_ruido_forte(nome):
    rng = random.Random(7)
    certas = sum(_classe(mao(nome, rng=rng, ruido=2.0)) is ESPERADO[nome] for _ in range(100))
    assert certas >= 97


def test_joia_deitado_ou_desligado_e_punho():
    assert _classe(mao("joia", giro=80)) is Postura.PUNHO
    assert _classe(mao("joia"), extras=()) is Postura.PUNHO
    assert _classe(mao("rock"), extras=()) is Postura.OUTRA
    assert _classe(mao("tres_dedos"), extras=()) is Postura.OUTRA
    assert _classe(mao("quatro_dedos"), extras=()) is Postura.ABERTA


def test_dois_dedos_segura_folga_que_nao_aceita_para_entrar():
    achou = False
    for i in range(100):
        leitura = ler(posar(esqueleto("dois", "aberta", i / 100), 0.5, 0.5), 16 / 9)
        entra = classificar(leitura) is Postura.DOIS
        fica = classificar(leitura, Postura.DOIS) is Postura.DOIS
        assert fica or not entra
        achou |= fica and not entra
    assert achou


def test_extensao_dos_dedos_publicada():
    dedos = ler(mao("aberta"), 16 / 9).dedos
    assert min(dedos) > 0.85
    dedos = ler(mao("dois"), 16 / 9).dedos
    assert min(dedos[1:3]) > 0.85 and max(dedos[3:]) < 0.15
    assert max(ler(mao("punho"), 16 / 9).dedos) < 0.15
