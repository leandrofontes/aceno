import numpy as np

from aceno.motor.luz import MedidorDeLuz


def _passar(medidor, brilho, inicio, segundos):
    imagem = np.full((540, 960, 3), brilho, np.uint8)
    for i in range(int(segundos * 20)):
        medidor.medir(imagem, inicio + i / 20)
    return inicio + segundos


def test_avisa_so_depois_de_escuro_por_um_tempo_e_volta_com_folga():
    m = MedidorDeLuz()
    t = _passar(m, 75, 10.0, 2.0)
    assert not m.pouca
    t = _passar(m, 75, t, 3.0)
    assert m.pouca
    t = _passar(m, 92, t, 6.0)
    assert m.pouca
    _passar(m, 145, t, 5.0)
    assert not m.pouca


def test_sombra_rapida_nao_avisa():
    m = MedidorDeLuz()
    t = 10.0
    for _ in range(5):
        t = _passar(m, 40, t, 1.5)
        t = _passar(m, 145, t, 1.0)
        assert not m.pouca
