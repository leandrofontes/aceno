import random
from dataclasses import replace

import pytest

from aceno.contratos import Acao, Ajustes, ConfigGesto, GestoProprio, MaoLida, Modo, TipoAcao
from aceno.motor import gestos_proprios
from aceno.motor.armazenamento import config_padrao
from aceno.motor.eventos import Tipo
from tests.motor.apoio import FPS, Ator, novo, rodar
from tests.synthetic_hand import mao

SEMENTES = (None, 1, 2)
LIGADO = ConfigGesto(ligado=True, confirmacao_ms=400, intervalo_ms=500, sensibilidade=50)


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("gesto", ["joia", "tres_dedos", "quatro_dedos", "rock"])
def test_segurar_dispara_uma_vez_depois_da_confirmacao(gesto, fps):
    ator = Ator().espera(0.6).ate(0.2, gesto).espera(1.5).ate(0.2, "aberta").espera(0.3)
    for semente in SEMENTES:
        fita = rodar(ator, fps=fps, semente=semente, rec=novo(**{gesto: LIGADO}))
        assert fita.acoes == [gesto]
        quando = next(t for t, e in fita.eventos if e.tipo is Tipo.DISPARO)
        assert 1.0 < quando < 1.4
        assert any(0.2 < q.progresso < 0.9 and q.gesto == gesto for _, q in fita.quadros)
        assert rodar(ator, fps=fps, semente=semente).acoes == []


@pytest.mark.parametrize("gesto", ["joia", "tres_dedos", "quatro_dedos", "rock"])
def test_curto_ou_em_movimento_nao_dispara(gesto):
    rec = {gesto: LIGADO}
    curto = Ator().espera(0.6).ate(0.15, gesto).espera(0.2).ate(0.15, "aberta").espera(0.3)
    assert rodar(curto, rec=novo(**rec)).acoes == []
    andando = Ator(x=0.2).espera(0.6).ate(0.15, gesto).ate(0.6, x=0.8).ate(0.15, "aberta").espera(0.3)
    assert rodar(andando, rec=novo(**rec)).acoes == []


def test_repetir_exige_refazer_e_respeitar_o_intervalo():
    ator = Ator().espera(0.6)
    for _ in range(2):
        ator.ate(0.15, "rock").espera(0.7).ate(0.15, "aberta").espera(0.2)
    assert rodar(ator, rec=novo(rock=LIGADO)).acoes == ["rock"] * 2
    longo = replace(LIGADO, intervalo_ms=3000)
    assert rodar(ator, rec=novo(rock=longo)).acoes == ["rock"]


def test_joia_ligado_nao_atrapalha_o_punho():
    fita = rodar(Ator().espera(0.6).ate(0.2, "punho").espera(1.0), rec=novo(joia=LIGADO))
    assert fita.acoes == []
    assert fita.quadros[-1][1].modo is Modo.PAUSA


def _amostras(postura, n=20, lado="direita", ruido=1.0, semente=3, **opcoes):
    rng = random.Random(semente)
    return [MaoLida(mao(postura, rng=rng, ruido=ruido, lado=lado, **opcoes).landmarks, lado,
                    (0.0,) * 5, True) for _ in range(n)]


def _proprio(postura="ele", **opcoes):
    return GestoProprio("proprio_0a1b2c3d", "L", gestos_proprios.criar_modelo(_amostras(postura, **opcoes)))


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("lado", ["direita", "esquerda"])
@pytest.mark.parametrize("tamanho", [0.15, 0.32])
def test_gesto_proprio_vale_nas_duas_maos_e_em_outra_distancia(fps, lado, tamanho):
    proprio = _proprio()
    ator = Ator(lado=lado, tamanho=tamanho).espera(0.6).ate(0.2, "ele").espera(1.0).ate(0.2, "aberta")
    for semente in SEMENTES:
        rec = novo(proprios=[proprio], **{proprio.id: LIGADO})
        assert rodar(ator, fps=fps, semente=semente, rec=rec).acoes == [proprio.id]


@pytest.mark.parametrize("postura", ["aberta", "punho", "dois", "apontar", "tres_dedos", "rock"])
def test_gesto_proprio_nao_dispara_com_outra_postura(postura):
    proprio = _proprio()
    ator = Ator().espera(0.6).ate(0.25, postura).espera(1.0).ate(0.25, "aberta").espera(0.2)
    rec = novo(proprios=[proprio], **{proprio.id: LIGADO})
    assert rodar(ator, rec=rec).acoes == []


def test_modelo_instavel_ou_curto_e_recusado():
    with pytest.raises(ValueError, match="poucas_amostras"):
        gestos_proprios.criar_modelo(_amostras("ele", 3))
    with pytest.raises(ValueError, match="instavel"):
        gestos_proprios.criar_modelo(_amostras("ele", 10) + _amostras("aberta", 10))
    modelo = gestos_proprios.criar_modelo(_amostras("ele"))
    assert len(modelo) == 4 and all(len(v) == 40 for v in modelo)


@pytest.mark.parametrize("postura, esperado", [
    ("aberta", "mover"), ("punho", "pausa"), ("dois", "rolar"), ("pinca", "clique"),
    ("joia", "joia"), ("quatro_dedos", "quatro_dedos"), ("ele", None), ("apontar", None), ("rock", None),
])
def test_conflito_com_gesto_existente(postura, esperado):
    modelo = gestos_proprios.criar_modelo(_amostras(postura))
    assert gestos_proprios.conflito(modelo, config_padrao()) == esperado


def test_conflito_com_extra_ligado_e_com_outro_proprio():
    config = config_padrao()
    config.perfis[1].gestos["rock"] = ConfigGesto(ligado=True, acao=Acao(TipoAcao.NENHUMA))
    assert gestos_proprios.conflito(gestos_proprios.criar_modelo(_amostras("rock")), config) == "rock"
    config.gestos_proprios.append(_proprio())
    igual = gestos_proprios.criar_modelo(_amostras("ele", lado="esquerda", tamanho=0.3, semente=9))
    assert gestos_proprios.conflito(igual, config) == "proprio_0a1b2c3d"


def _duas(principal="aberta", outra="aberta"):
    return (Ator(principal, 0.7, tamanho=0.16), Ator(outra, 0.3, tamanho=0.16, lado="esquerda"))


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("dominante", ["direita", "esquerda"])
def test_so_a_dominante_move_e_clica(fps, dominante):
    direita, esquerda = _duas()
    direita.espera(0.6).ate(0.12, "pinca").espera(0.1).ate(0.12, "aberta").espera(1.0)
    esquerda.espera(direita.duracao)
    fita = rodar(direita, esquerda, fps=fps, rec=novo(Ajustes(mao_dominante=dominante)))
    assert fita.acoes == (["clique"] if dominante == "direita" else [])
    x = fita.tipos(Tipo.MOVER)[-1].x
    assert (x > 0.5) == (dominante == "direita")
    maos = fita.quadros[-1][1].maos
    assert [m.lado for m in maos] == [dominante, "esquerda" if dominante == "direita" else "direita"]
    assert [m.dominante for m in maos] == [True, False]


@pytest.mark.parametrize("fps", FPS)
def test_a_outra_mao_sozinha_comanda_ate_a_dominante_aparecer(fps):
    esquerda = Ator("aberta", 0.3, tamanho=0.16, lado="esquerda").espera(2.5)
    direita = Ator("aberta", 0.7, tamanho=0.16).sumir(1.2).espera(1.3)
    fita = rodar(esquerda, direita, fps=fps)
    xs = [(t, e.x) for t, e in fita.eventos if e.tipo is Tipo.MOVER]
    assert all(x < 0.5 for t, x in xs if t < 1.2)
    assert all(x > 0.5 for t, x in xs if t > 1.8)


def test_dominante_nao_rouba_no_meio_do_arrasto():
    esquerda = (Ator("aberta", 0.3, tamanho=0.16, lado="esquerda").espera(0.6).ate(0.15, "pinca")
                .espera(0.8).ate(1.2, dx=-1.5).ate(0.15, "aberta").espera(0.6))
    direita = Ator("aberta", 0.7, tamanho=0.16).sumir(1.7).espera(1.8)
    fita = rodar(esquerda, direita)
    assert fita.acoes == ["clique", "arrastar"]
    solto = next(t for t, e in fita.eventos if e.tipo is Tipo.ARRASTO_FIM)
    assert solto > 2.7
    assert fita.tipos(Tipo.MOVER)[-1].x > 0.5


def test_rotulo_errado_de_vez_em_quando_nao_troca_o_lado():
    rec, rng = novo(), random.Random(5)
    lados = set()
    for i in range(60):
        m = mao("aberta", rng=rng)
        if i % 5 == 4:
            m = replace(m, handedness="Left")
        _, quadro = rec.processar([m], i * 0.05)
        lados |= {q.lado for q in quadro.maos}
    assert lados == {"direita"}
