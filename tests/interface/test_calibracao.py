import pytest

from aceno.contratos import Ajustes, Disparo, Acao, Estado, MaoLida, Situacao
from aceno.interface.demonstracao import maos
from aceno.interface.telas.calibracao import ContadorDePincas


@pytest.fixture
def tela(mundo):
    return mundo.mostrar("calibracao")


def em(x, y):
    m = maos("mover", 0.0)[0]
    dx, dy = x - m.pontos[9][0], y - m.pontos[9][1]
    return Estado(Situacao.ATIVO, maos=(MaoLida(tuple((a + dx, b + dy, c) for a, b, c in m.pontos), m.lado, m.dedos, True),))


def passear(mundo, tela, e=0.2, c=0.25, d=0.8, b=0.7, parado=4.0):
    pontos = [(e + (d - e) * i / 60, c) for i in range(61)] + [(d, c + (b - c) * i / 60) for i in range(61)]
    pontos += [(d - (d - e) * i / 60, b) for i in range(61)] + [((e + d) / 2, (c + b) / 2)] * int(parado / 0.033)
    for x, y in pontos:
        if tela.fase != "area":
            break
        mundo.relogio.agora += 0.033
        tela.receber(em(x, y))


def pinca(tela, numero):
    tela.receber(Estado(Situacao.ATIVO, ultimo_disparo=Disparo(numero, "clique", Acao(), tela._relogio())))


def test_calibrar_ate_o_fim(mundo, tela):
    tela.principal.click()
    mundo.assentar()
    assert tela.fase == "area" and mundo.motor.simulando
    passear(mundo, tela)
    assert tela.fase == "pinca", "a mão parada depois do passeio já continua sozinha"
    assert mundo.salvos == []
    tela.pinca.controle.setValue(70)
    assert mundo.motor._config.ajustes.sensibilidade_pinca == 70
    assert mundo.config.ajustes.sensibilidade_pinca == 50, "só vale para sempre no fim"
    for n in range(4):
        pinca(tela, n)
    assert tela.fase == "fim"
    tela.principal.click()
    mundo.assentar()
    e, c, d, b = mundo.config.ajustes.area
    assert 0.2 <= e < 0.35 and 0.25 <= c < 0.35 and 0.65 < d <= 0.8 and 0.6 < b <= 0.7
    assert mundo.config.ajustes.sensibilidade_pinca == 70
    assert not mundo.motor.simulando and tela.fase == "intro" and mundo.salvos
    tela.padrao.click()
    assert tuple(mundo.config.ajustes.area) == Ajustes().area and not tela.padrao.isVisible()


def test_movimento_pequeno_explica(mundo, tela):
    tela.principal.click()
    passear(mundo, tela, 0.48, 0.48, 0.52, 0.52)
    assert tela.fase == "area"
    tela.principal.click()
    assert tela.fase == "area" and tela.recado.text()


@pytest.mark.parametrize("como", ["cancelar", "sair", "fechar"])
def test_desistir_devolve_tudo(mundo, tela, como):
    tela.principal.click()
    passear(mundo, tela)
    tela.pinca.controle.setValue(90)
    {"cancelar": tela.cancelar.click, "sair": lambda: mundo.janela.ir_para("inicio"),
     "fechar": mundo.janela.close}[como]()
    mundo.assentar()
    assert mundo.motor._config.ajustes.sensibilidade_pinca == 50 and mundo.salvos == []
    assert not mundo.motor.simulando and tela.fase == "intro"


def test_cada_pinca_conta_uma_vez():
    import time
    c = ContadorDePincas()
    c.receber(Estado())
    c.receber(Estado(gesto="clique", progresso=0.5))
    disparo = Disparo(1, "clique", Acao(), time.perf_counter())
    for _ in range(5):
        c.receber(Estado(gesto="clique", progresso=1.0, ultimo_disparo=disparo))
    assert c.total == 1
    c.receber(Estado(ultimo_disparo=Disparo(2, "joia", Acao(), time.perf_counter())))
    assert c.total == 1
