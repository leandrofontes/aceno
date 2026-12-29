import pytest

from aceno.contratos import Estado, MaoLida, Situacao
from aceno.interface.gravar_gesto import CONTAGEM_S, GRAVACAO_S
from aceno.interface.demonstracao import maos
from aceno.textos import t
from tests.interface.test_gestos import com_proprio


@pytest.fixture
def folha(mundo):
    tela = mundo.mostrar("gestos")
    tela.gravar.click()
    f = mundo.folha()
    f._relogio = f.palco._relogio = mundo.relogio
    mundo.assentar()
    return f


def gravar(mundo, folha, mao):
    folha.comecar()
    fim = mundo.relogio.agora + CONTAGEM_S + GRAVACAO_S + 0.3
    n = 0
    while mundo.relogio.agora < fim and folha._fase != "espera":
        mundo.relogio.agora += 0.033
        n += 1
        lida = mao(n) if mao else None
        folha._receber(Estado(Situacao.ATIVO, maos=(lida,) if lida else ()))
        folha._passo()
    mundo.app.processEvents()


def nova(gesto, desvio=0.0):
    m = maos(gesto, 1.0)[0]
    return MaoLida(tuple((x + desvio, y, z) for x, y, z in m.pontos), m.lado, m.dedos, True)


def test_grava_em_simulacao_e_devolve_o_estado(mundo, folha):
    assert mundo.motor.simulando
    folha.reject()
    mundo.assentar()
    assert not mundo.motor.simulando and mundo.config.gestos_proprios == []


def test_gravar_parecido_avisa_e_ainda_deixa_salvar(mundo, folha):
    com_proprio(mundo)
    gravar(mundo, folha, lambda n: nova("rock"))
    assert folha.salvar.isVisible() and folha.salvar.text() == t("gravar.salvar_mesmo")
    folha.nome.setText("Dois dedos")
    folha.salvar.click()
    proprio = mundo.config.gestos_proprios[1]
    assert proprio.nome == "Dois dedos" and proprio.id.startswith("proprio_") and len(proprio.id) == 16
    assert mundo.config.perfis[0].gestos[proprio.id].ligado
    assert mundo.janela.gestos.gesto == proprio.id
    assert mundo.salvos
    assert mundo.folha() not in (None, folha)


def test_posicao_fixa_nao_deixa_salvar_um_gesto_que_nunca_agiria(mundo, folha):
    for gesto in ("mover", "deslizar_direita", "pausa"):
        gravar(mundo, folha, lambda n: nova(gesto))
        assert not folha.salvar.isVisible() and not folha.usar.isVisible() and folha.gravar.isEnabled()
        assert "já é usada" in folha.recado.text()


def test_quatro_dedos_ja_vem_pronto(mundo, folha):
    gravar(mundo, folha, lambda n: nova("quatro_dedos"))
    assert not folha.salvar.isVisible() and "Quatro dedos" in folha.usar.text()
    folha.usar.click()
    assert mundo.config.gestos_proprios == [] and mundo.janela.gestos.gesto == "quatro_dedos"
    assert mundo.config.perfis[0].gestos["quatro_dedos"].ligado
    assert mundo.folha() not in (None, folha)


def test_sem_mao_e_mao_mexendo_nao_viram_gesto(mundo, folha):
    gravar(mundo, folha, None)
    assert folha.recado.text() == t("gravar.sem_mao") and not folha.salvar.isVisible()
    gravar(mundo, folha, lambda n: nova("rock" if n // 3 % 2 else "pausa"))
    assert folha.recado.text() == t("gravar.instavel") and not folha.salvar.isVisible()


def test_fechar_no_meio_nao_deixa_nada_rodando(mundo, folha):
    folha.comecar()
    folha.reject()
    mundo.assentar()
    mundo.controle.consultar()
    assert not mundo.motor.simulando
