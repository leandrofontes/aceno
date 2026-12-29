import pytest

from aceno.contratos import Ajustes, Modo
from aceno.motor.eventos import Tipo
from tests.motor.apoio import FPS, Ator, novo, rodar
from tests.synthetic_hand import POSTURAS

SEMENTES = (None, 1, 2)


def _todos(ator, fps, **opcoes):
    return [rodar(*(ator if isinstance(ator, tuple) else (ator,)), fps=fps, semente=s, **opcoes)
            for s in SEMENTES]


def _pinca(ator, passagem=0.12, segura=0.1, postura="pinca"):
    return ator.ate(passagem, postura).espera(segura).ate(passagem, "aberta")


@pytest.mark.parametrize("fps", FPS)
def test_mao_aberta_move_o_cursor(fps):
    for fita in _todos(Ator().espera(0.5).ate(0.6, x=0.7).espera(0.2), fps):
        xs = [e.x for e in fita.tipos(Tipo.MOVER)]
        assert xs[-1] - xs[0] > 0.12
        assert fita.acoes == []
        assert fita.quadros[-1][1].modo is Modo.MOUSE


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("tamanho", [0.13, 0.22, 0.38])
def test_uma_pinca_e_um_clique_ao_encostar(fps, tamanho):
    ator = _pinca(Ator(tamanho=tamanho).espera(0.6), segura=0.3).espera(0.5)
    for fita in _todos(ator, fps):
        assert fita.acoes == ["clique"]
        quando = next(t for t, e in fita.eventos if e.tipo is Tipo.CLIQUE)
        assert quando < 0.6 + 0.12 + 0.10


@pytest.mark.parametrize("fps", FPS)
def test_duas_pincas_rapidas_sao_dois_cliques_dentro_do_prazo_do_windows(fps):
    ator = _pinca(_pinca(Ator().espera(0.6), 0.09, 0.05).espera(0.05), 0.09, 0.05).espera(0.6)
    for fita in _todos(ator, fps):
        assert fita.acoes == ["clique", "clique"]
        t1, t2 = (t for t, e in fita.eventos if e.tipo is Tipo.CLIQUE)
        assert t2 - t1 < 0.5


@pytest.mark.parametrize("fps", FPS)
def test_pinca_com_medio_e_so_clique_direito(fps):
    ator = _pinca(Ator().espera(0.6), 0.15, 0.15, "pinca_medio").espera(0.4)
    for fita in _todos(ator, fps):
        assert fita.acoes == ["direito"]


@pytest.mark.parametrize("fps", FPS)
def test_clique_direito_com_indicador_e_anelar_acompanhando_o_medio(fps, monkeypatch):
    monkeypatch.setitem(POSTURAS, "direito_real", ((0.42, 0.70, 0.45, 0.05), "no_medio"))
    ator = _pinca(Ator().espera(0.6), 0.15, 0.15, "direito_real").espera(0.4)
    for fita in _todos(ator, fps):
        assert fita.acoes == ["direito"]


@pytest.mark.parametrize("fps", FPS)
def test_segurar_e_mover_arrasta_e_solta(fps):
    ator = (Ator().espera(0.6).ate(0.15, "pinca").espera(0.8).ate(0.5, dx=1.5)
            .espera(0.2).ate(0.15, "aberta").espera(0.4))
    for fita in _todos(ator, fps):
        assert fita.acoes == ["clique", "arrastar"]
        assert len(fita.tipos(Tipo.ARRASTO_FIM)) == 1
        andou = [e.x for e in fita.tipos(Tipo.MOVER) if e.gesto == "clique"]
        assert andou[-1] - andou[0] > 0.08
        assert not fita.quadros[-1][1].arrastando
        t_clique = next(t for t, e in fita.eventos if e.tipo is Tipo.CLIQUE)
        t_botao = next(t for t, e in fita.eventos if e.tipo is Tipo.ARRASTO_INICIO)
        assert t_botao - t_clique > 0.5


@pytest.mark.parametrize("fps", FPS)
def test_pinca_demorada_e_parada_nao_aperta_o_botao_de_novo(fps):
    ator = _pinca(Ator().espera(0.6), segura=1.5).espera(0.4)
    for fita in _todos(ator, fps):
        assert fita.acoes == ["clique"]
        assert fita.tipos(Tipo.ARRASTO_FIM) == []
        assert any(0.2 < q.progresso < 0.9 for _, q in fita.quadros)


@pytest.mark.parametrize("fps", FPS)
def test_arrasto_resiste_a_dedos_relaxando(fps):
    ator = (Ator(atrasos=(0, 0, 0, 0, 0)).espera(0.6).ate(0.15, "pinca").espera(0.8)
            .ate(0.4, dx=1.0).ate(0.3, dx=0.5, dy=0.5).espera(0.3).ate(0.15, "aberta").espera(0.4))
    for fita in _todos(ator, fps, ruido=2.0):
        assert fita.acoes == ["clique", "arrastar"]


@pytest.mark.parametrize("fps", FPS)
def test_perder_a_mao_no_arrasto_solta_o_botao(fps):
    ator = Ator().espera(0.6).ate(0.15, "pinca").espera(0.8).ate(0.4, dx=1.2).sumir(0.8)
    for fita in _todos(ator, fps):
        t_fim = next(t for t, e in fita.eventos if e.tipo is Tipo.ARRASTO_FIM)
        assert t_fim < 1.95 + 0.45
        assert fita.quadros[-1][1].modo is Modo.SEM_MAO


@pytest.mark.parametrize("fps", FPS)
def test_falha_curta_do_rastreador_nao_solta_nem_clica_de_novo(fps):
    ator = (Ator().espera(0.6).ate(0.15, "pinca").espera(0.8).ate(0.4, dx=1.2).espera(0.4)
            .ate(0.15, "aberta").espera(0.3))
    for fita in _todos(ator, fps, falha=lambda t: 2.0 < t < 2.09):
        assert fita.acoes == ["clique", "arrastar"]
        assert len(fita.tipos(Tipo.ARRASTO_FIM)) == 1


@pytest.mark.parametrize("fps", FPS)
def test_punho_nao_move_e_nao_clica(fps):
    ator = (Ator().espera(0.6).ate(0.2, "punho").espera(0.3).ate(0.5, dx=2.0).espera(0.2)
            .ate(0.2, "aberta").espera(0.4))
    for fita in _todos(ator, fps):
        assert fita.acoes == []
        assert fita.modo_em(1.5) is Modo.PAUSA
        parado = [t for t, e in fita.eventos if e.tipo is Tipo.MOVER and 0.85 < t < 1.9]
        assert parado == []


@pytest.mark.parametrize("fps", FPS)
def test_punho_no_meio_do_arrasto_solta(fps):
    ator = (Ator().espera(0.6).ate(0.15, "pinca").espera(0.8).ate(0.4, dx=1.2)
            .ate(0.2, "punho").espera(0.6))
    for fita in _todos(ator, fps):
        assert len(fita.tipos(Tipo.ARRASTO_FIM)) == 1
        assert fita.quadros[-1][1].modo is Modo.PAUSA


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("origem", ["punho", "dois", "ele"])
def test_pinca_sem_mao_aberta_antes_nao_clica(fps, origem):
    ator = Ator(origem).espera(0.6).ate(0.2, "pinca").espera(1.2).ate(0.2, origem).espera(0.3)
    for fita in _todos(ator, fps):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
def test_mao_que_entra_ja_em_pinca_nao_clica_nem_arrasta(fps):
    ator = Ator("pinca", y=1.2).ate(0.4, y=0.5).espera(1.0).ate(0.4, dx=1.0).espera(0.2)
    for fita in _todos(ator, fps):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
def test_pinca_gesticulando_rapido_nao_clica(fps):
    ator = Ator().espera(0.5).ate(0.15, dx=1.5).ate(0.15, "pinca", dx=2.0).ate(0.15, "aberta", dx=1.5)
    for fita in _todos(ator, fps):
        assert "clique" not in fita.acoes


def test_sensibilidade_da_pinca_muda_o_alcance():
    def quase(sensibilidade):
        ator = Ator().espera(0.6)
        ator._estado = ("aberta", 0.5, 0.5)
        ator.ate(0.15, "pinca")
        cena = ator._cenas[-1]
        rec = novo(Ajustes(sensibilidade_pinca=sensibilidade))
        rec_eventos = []
        from tests.synthetic_hand import esqueleto, posar
        for i in range(40):
            t = i * 0.05
            k = 0.0 if t < 0.7 else 0.74
            maos = [posar(esqueleto(cena[2][0], cena[3][0], k), 0.5, 0.5)]
            rec_eventos += rec.processar(maos, 10 + t)[0]
        return [e for e in rec_eventos if e.tipo is Tipo.CLIQUE]

    assert not quase(0)
    assert quase(100)
