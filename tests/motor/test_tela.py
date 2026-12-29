import pytest

from aceno.contratos import ConfigGesto, Modo
from aceno.motor.eventos import Tipo
from tests.motor.apoio import FPS, Ator, novo, rodar

SEMENTES = (None, 1, 2)
DIR, ESQ = "deslizar_direita", "deslizar_esquerda"


def _todos(*atores, fps, **opcoes):
    mudancas = opcoes.pop("gestos", {})
    return [rodar(*atores, fps=fps, semente=s, rec=novo(**mudancas), **opcoes) for s in SEMENTES]


def _dois(pausa=0.25, **opcoes):
    return Ator(**opcoes).espera(0.6).ate(0.2, "dois").espera(pausa)


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("tamanho", [0.13, 0.22, 0.38])
@pytest.mark.parametrize("sentido, gesto", [(1, DIR), (-1, ESQ)])
def test_deslizar_rapido_dispara_uma_vez(fps, tamanho, sentido, gesto):
    ator = _dois(tamanho=tamanho).ate(0.28, dx=2.0 * sentido).espera(0.5)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [gesto]


@pytest.mark.parametrize("fase", [0.0, 0.01, 0.02, 0.03, 0.04])
def test_deslizar_com_cinco_amostras_em_qualquer_fase(fase):
    for dx in (1.8, -1.8):
        ator = _dois().ate(0.25, dx=dx).espera(0.4)
        assert rodar(ator, fps=20, semente=None, atraso=fase).acoes == [DIR if dx > 0 else ESQ]


@pytest.mark.parametrize("fps", FPS)
def test_deslizar_inclinado_continua_horizontal(fps):
    ator = _dois().ate(0.3, dx=2.2, dy=-1.0).espera(0.4)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
def test_direcao_medida_na_proporcao_do_quadro(fps):
    ator = _dois().ate(0.4, dx=1.6, dy=1.25).espera(0.3)
    for fita in _todos(ator, fps=fps):
        assert "rolar" not in fita.acoes


@pytest.mark.parametrize("fps", FPS)
def test_volta_com_postura_desfeita_nao_dispara(fps):
    ator = _dois().ate(0.28, dx=2.2).espera(0.3).ate(0.15, "aberta").ate(0.3, dx=-2.2)
    ator.ate(0.15, "dois").espera(0.4)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("parada", [0.0, 0.3])
def test_volta_enquanto_a_postura_se_desfaz_nao_dispara(fps, parada):
    ator = _dois().ate(0.28, dx=2.2)
    if parada:
        ator.espera(parada)
    ator.ate(0.4, "aberta", dx=-2.2).ate(0.15, "dois").espera(0.2)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
def test_vai_e_volta_sem_parar_e_um_disparo_so(fps):
    ator = _dois().ate(0.28, dx=2.2).ate(0.3, dx=-2.2).espera(0.4)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
def test_novo_movimento_depois_de_parar_dispara(fps):
    ator = _dois().ate(0.28, dx=2.0).espera(0.5).ate(0.28, dx=-2.0).espera(0.4)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [DIR, ESQ]


@pytest.mark.parametrize("fps", FPS)
def test_refazer_a_postura_permite_repetir_o_mesmo_lado(fps):
    ator = _dois()
    for _ in range(3):
        ator.ate(0.28, dx=2.0).ate(0.12, "aberta").ate(0.3, dx=-2.0).ate(0.15, "dois").espera(0.2)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == [DIR] * 3


@pytest.mark.parametrize("fps", FPS)
def test_perda_de_quadros_no_deslizar_nao_atrapalha(fps):
    ator = _dois().ate(0.3, dx=2.4).espera(0.4)
    for fita in _todos(ator, fps=fps, falha=lambda t: 1.17 < t < 1.23):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
def test_rolar_segue_a_mao_e_nao_move_o_cursor(fps):
    ator = _dois().ate(0.8, dy=-1.8).espera(0.2)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == ["rolar"]
        assert fita.soma("rolar") == pytest.approx(1.4, abs=0.2)
        assert [t for t, e in fita.eventos if e.tipo is Tipo.MOVER and t > 0.85] == []
    ator = _dois().ate(0.8, dy=1.8).espera(0.2)
    for fita in _todos(ator, fps=fps):
        assert fita.soma("rolar") == pytest.approx(-1.4, abs=0.25)


@pytest.mark.parametrize("fps", FPS)
def test_rolagem_igual_perto_longe_e_em_qualquer_webcam(fps):
    for tamanho in (0.15, 0.35):
        ator = _dois(tamanho=tamanho).ate(0.8, dy=-1.5).espera(0.1)
        assert rodar(ator, fps=fps).soma("rolar") == pytest.approx(1.15, abs=0.2)


@pytest.mark.parametrize("fps", FPS)
def test_eixo_vertical_travado_ignora_o_lado(fps):
    ator = _dois().ate(0.4, dy=-1.2).ate(0.3, dx=2.2, dy=-0.5).espera(0.2)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == ["rolar"]


@pytest.mark.parametrize("fps", FPS)
def test_punho_para_a_rolagem_na_hora(fps):
    ator = _dois().ate(0.4, dy=-1.2).ate(0.12, "punho").ate(0.5, dy=2.0).espera(0.2)
    for fita in _todos(ator, fps=fps):
        fim = next(t for t, e in fita.eventos if e.tipo is Tipo.CONTINUO_FIM)
        assert fim < 1.05 + 0.4 + 0.12 + 0.14
        assert all(t <= fim for t, e in fita.eventos if e.tipo is Tipo.CONTINUO)


@pytest.mark.parametrize("fps", FPS)
def test_baixar_o_braco_com_dois_dedos_nao_rola(fps):
    ator = _dois(0.4).ate(0.5, y=1.4)
    for fita in _todos(ator, fps=fps):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
def test_dois_dedos_parados_nao_fazem_nada(fps):
    for fita in _todos(_dois(3.0), fps=fps, ruido=2.0):
        assert fita.acoes == []
        assert fita.quadros[-1][1].modo is Modo.TELA


@pytest.mark.parametrize("fps", FPS)
def test_perder_a_mao_encerra_a_rolagem(fps):
    ator = _dois().ate(0.5, dy=-1.5).sumir(0.6)
    for fita in _todos(ator, fps=fps):
        assert len(fita.tipos(Tipo.CONTINUO_FIM)) == 1


def test_gesto_desligado_nao_dispara():
    desligado = ConfigGesto(ligado=False)
    ator = _dois().ate(0.28, dx=2.0).espera(0.4)
    assert _todos(ator, fps=20, gestos={DIR: desligado})[0].acoes == []
    ator = _dois().ate(0.5, dy=-1.5).espera(0.4)
    assert _todos(ator, fps=20, gestos={"rolar": desligado})[0].acoes == []


def test_sensibilidade_confirmacao_e_intervalo_do_deslizar():
    curto = _dois().ate(0.25, dx=0.95).espera(0.3)
    assert _todos(curto, fps=20, gestos={DIR: ConfigGesto(sensibilidade=10)})[0].acoes == []
    assert _todos(curto, fps=20, gestos={DIR: ConfigGesto(sensibilidade=100)})[0].acoes == [DIR]
    cedo = _dois(0.25).ate(0.28, dx=2.0).espera(0.1)
    assert _todos(cedo, fps=20, gestos={DIR: ConfigGesto(confirmacao_ms=800)})[0].acoes == []
    dois = _dois().ate(0.28, dx=2.0).espera(0.5).ate(0.28, dx=-2.0).espera(0.4)
    assert _todos(dois, fps=20, gestos={ESQ: ConfigGesto(intervalo_ms=3000)})[0].acoes == [DIR, ESQ]


def _par(**opcoes):
    return (
        Ator(x=0.62, **opcoes).espera(0.6).ate(0.2, "dois").espera(0.3),
        Ator(x=0.38, lado="esquerda", **opcoes).espera(0.6).ate(0.2, "dois").espera(0.3),
    )


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("sentido", [1, -1])
def test_zoom_afastando_e_aproximando(fps, sentido):
    a, b = _par(tamanho=0.16)
    a.ate(0.7, dx=0.7 * sentido).espera(0.3)
    b.ate(0.7, dx=-0.7 * sentido).espera(0.3)
    for fita in _todos(a, b, fps=fps):
        assert fita.acoes == ["zoom"]
        assert fita.soma("zoom") * sentido == pytest.approx(1.1, abs=0.25)


@pytest.mark.parametrize("fps", FPS)
def test_zoom_tem_prioridade_com_as_maos_subindo_ou_andando_juntas(fps):
    a, b = _par(tamanho=0.16)
    for m in (a, b):
        m.ate(0.4, dy=-1.5).ate(0.3, dx=1.5).espera(0.2)
    for fita in _todos(a, b, fps=fps):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("fica", [0, 1])
def test_soltar_uma_mao_do_zoom_nao_vira_rolagem(fps, fica):
    par = _par(tamanho=0.16)
    par[0].ate(0.6, dx=0.8)
    par[1].ate(0.6, dx=-0.8)
    par[1 - fica].sumir(0.1)
    par[fica].espera(0.4).ate(0.5, dy=-2.0).ate(0.3, dx=2.0).espera(0.3)
    for fita in _todos(*par, fps=fps):
        assert fita.acoes == ["zoom"]
        assert len(fita.tipos(Tipo.CONTINUO_FIM)) == 1


@pytest.mark.parametrize("fps", FPS)
def test_depois_do_zoom_refazer_a_postura_libera_a_rolagem(fps):
    a, b = _par(tamanho=0.16)
    a.ate(0.6, dx=0.8).ate(0.2, "aberta").espera(0.3).ate(0.2, "dois").espera(0.3).ate(0.5, dy=-1.5).espera(0.1)
    b.ate(0.6, dx=-0.8).sumir(0.1)
    for fita in _todos(a, b, fps=fps):
        assert fita.acoes == ["zoom", "rolar"]


def test_com_zoom_desligado_a_segunda_mao_nao_atrapalha():
    a, b = _par(tamanho=0.16)
    a.ate(0.28, dx=1.8).espera(0.4)
    b.espera(0.68)
    fita = _todos(a, b, fps=20, gestos={"zoom": ConfigGesto(ligado=False)})[0]
    assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
def test_confirmacao_de_um_gesto_nao_atrasa_os_outros(fps):
    lento = {DIR: ConfigGesto(confirmacao_ms=800)}
    for fita in _todos(_dois().ate(0.8, dy=-1.8).espera(0.2), fps=fps, gestos=lento):
        assert fita.acoes == ["rolar"]
    for fita in _todos(_dois().ate(0.28, dx=-2.0).espera(0.4), fps=fps, gestos=lento):
        assert fita.acoes == [ESQ]
    for fita in _todos(_dois(0.9).ate(0.28, dx=2.0).espera(0.4), fps=fps, gestos=lento):
        assert fita.acoes == [DIR]
    for fita in _todos(_dois().ate(0.8, dy=-1.8).espera(0.2), fps=fps,
                       gestos={"rolar": ConfigGesto(confirmacao_ms=800)}):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
def test_intervalo_de_um_lado_nao_segura_o_outro(fps):
    ator = _dois(x=0.3).ate(0.28, dx=1.8).espera(0.5).ate(0.28, dx=-1.8).espera(0.4)
    for fita in _todos(ator, fps=fps, gestos={ESQ: ConfigGesto(intervalo_ms=3000)}):
        assert fita.acoes == [DIR, ESQ]
    for fita in _todos(ator, fps=fps, gestos={DIR: ConfigGesto(intervalo_ms=3000)}):
        assert fita.acoes == [DIR, ESQ]
    ator = _dois().ate(0.28, dx=1.8).ate(0.12, "aberta").ate(0.3, dx=-1.8).ate(0.15, "dois").espera(0.2)
    ator.ate(0.28, dx=1.8).espera(0.3)
    for fita in _todos(ator, fps=fps, gestos={DIR: ConfigGesto(intervalo_ms=3000)}):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
def test_volta_com_postura_refeita_no_caminho_nao_dispara_sem_intervalo(fps):
    sem = {g: ConfigGesto(intervalo_ms=0) for g in (DIR, ESQ)}
    ator = _dois(x=0.3).ate(0.25, dx=2.2).ate(0.12, "aberta", dx=-0.3).ate(0.12, "dois", dx=-0.3)
    ator.ate(0.25, dx=-1.6).espera(0.3)
    for fita in _todos(ator, fps=fps, gestos=sem):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("tamanho", [0.22, 0.33, 0.45])
@pytest.mark.parametrize("segundos", [0.6, 1.0, 1.5, 2.5])
def test_entrar_por_baixo_ja_com_dois_dedos_nao_rola(fps, tamanho, segundos):
    ator = Ator("dois", y=1.35, tamanho=tamanho).ate(segundos, y=0.55).espera(0.5)
    for fita in _todos(ator, fps=fps, ruido=1.5):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("tamanho", [0.22, 0.38])
def test_espiar_com_dois_dedos_e_sair_nao_rola(fps, tamanho):
    ator = Ator("dois", y=1.15, tamanho=tamanho).ate(0.4, y=0.55).espera(0.1).ate(0.4, y=1.15)
    for fita in _todos(ator, fps=fps, ruido=1.5):
        assert fita.acoes == []


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("de", [dict(y=1.35), dict(x=-0.3), dict(x=1.3)])
def test_depois_de_entrar_e_parar_os_gestos_valem(fps, de):
    entrar = lambda: Ator("dois", tamanho=0.3, **de).ate(0.8, x=0.5, y=0.6).espera(0.4)
    for fita in _todos(entrar().ate(0.6, dy=-1.2).espera(0.1), fps=fps):
        assert fita.acoes == ["rolar"]
    for fita in _todos(entrar().ate(0.28, dx=1.6).espera(0.3), fps=fps):
        assert fita.acoes == [DIR]


@pytest.mark.parametrize("fps", FPS)
@pytest.mark.parametrize("sumida", [0.1, 0.3, 0.5, 0.8])
def test_apos_o_zoom_a_mao_que_ficou_pisca_e_desliza_sem_disparar(fps, sumida):
    a, b = _par(tamanho=0.16)
    a.ate(0.6, dx=0.8).espera(0.3).sumir(sumida).espera(0.3).ate(0.25, dx=-1.8).espera(0.4)
    b.ate(0.6, dx=-0.8).sumir(0.1)
    for fita in _todos(a, b, fps=fps):
        assert fita.acoes == ["zoom"]
