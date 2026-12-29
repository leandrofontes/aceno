import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from aceno.contratos import GESTOS, Acao, ConfigGesto, GestoProprio, TipoAcao
from aceno.interface import ponte
from aceno.interface.demonstracao import maos
from aceno.interface.palco import dica_de_correcao
from aceno.textos import nome_acao, nome_gesto, t


def do(config, perfil, gesto):
    return ponte.resolver(config, perfil, gesto)


def com_proprio(mundo):
    from aceno.motor.gestos_proprios import criar_modelo
    modelo = criar_modelo([maos("rock", 1.0)[0]] * 30)

    def mudar(config):
        config.gestos_proprios.append(GestoProprio("proprio_00000001", "Meu gesto", modelo))
        config.perfis[0].gestos["proprio_00000001"] = ConfigGesto(True, Acao(), 500, 50, 1000)
    mundo.controle.alterar(mudar)
    return "proprio_00000001"


def test_todos_os_gestos_abrem_com_nome_e_opcoes(mundo):
    tela = mundo.mostrar("gestos")
    for g in GESTOS:
        QTest.mouseClick(tela.faixa.cartao(g.id), Qt.LeftButton)
        assert tela.gesto == g.id and tela.titulo.text() == nome_gesto(g.id)
        assert tela.bloco.isVisible() == g.configuravel
        assert tela.fixo.isVisible() != g.configuravel
        assert tela.confirmacao.isVisible() == (g.configuravel and not g.continuo)
        mundo.app.processEvents()


def test_mudar_num_perfil_nao_mexe_no_geral_e_da_para_voltar(mundo):
    tela = mundo.mostrar("gestos")
    tela.escolher_perfil("fotos")
    assert not tela.voltar.isVisible()
    QTest.mouseClick(tela.ligado.chave, Qt.LeftButton)
    assert do(mundo.config, "fotos", "deslizar_direita").ligado is False
    assert do(mundo.config, "geral", "deslizar_direita").ligado is True
    assert tela.origem.text() == t("gestos.origem.proprio") and tela.voltar.isVisible()
    QTest.mouseClick(tela.voltar, Qt.LeftButton)
    assert do(mundo.config, "fotos", "deslizar_direita").ligado is True
    assert tela.ligado.chave.isChecked() and not tela.voltar.isVisible()


def test_deslizantes_gravam_no_perfil(mundo):
    tela = mundo.mostrar("gestos")
    tela.sensibilidade.controle.setValue(80)
    tela.confirmacao.controle.setValue(300)
    tela.intervalo.controle.setValue(1200)
    r = do(mundo.config, "geral", "deslizar_direita")
    assert (r.sensibilidade, r.confirmacao_ms, r.intervalo_ms) == (80, 300, 1200)
    mundo.esperar(lambda: mundo.salvos)


def test_abrir_a_tela_nao_grava_nada(mundo):
    tela = mundo.mostrar("gestos")
    for g in GESTOS:
        tela.escolher_gesto(g.id)
    tela.escolher_perfil("navegador")
    mundo.mostrar("ajustes")
    mundo.mostrar("perfis")
    mundo.mostrar("calibracao")
    assert mundo.salvos == []


def test_trocar_a_acao_pelo_editor(mundo):
    tela = mundo.mostrar("gestos")
    tela.escolher_gesto("joia")
    QTest.mouseClick(tela.acao, Qt.LeftButton)
    editor = mundo.folha()
    nome = "Tocar ou pausar"
    escolha = next(b for b in editor._grupo.buttons() if b.text() == nome)
    escolha.click()
    editor.usar.click()
    assert do(mundo.config, "geral", "joia").acao == Acao(TipoAcao.ATALHO, "playpause")
    assert tela.acao.text() == nome and nome in tela.acao.accessibleName()


def test_teste_liga_simulacao_e_sair_da_tela_desliga(mundo):
    tela = mundo.mostrar("gestos")
    tela.escolher_perfil("navegador")
    QTest.mouseClick(tela.testar, Qt.LeftButton)
    mundo.assentar()
    assert mundo.motor.simulando and mundo.motor.perfil_fixo == "navegador"
    assert tela.testar.text() == t("gestos.parar_teste")
    tela.escolher_perfil("fotos")
    assert mundo.motor.perfil_fixo == "fotos"
    mundo.janela.ir_para("inicio")
    mundo.assentar()
    assert not mundo.motor.simulando and not tela.testando


def test_reconhecido_aparece_na_legenda(mundo):
    tela = mundo.mostrar("gestos")
    mundo.ligar()
    mundo.cena("deslizar_direita", 1.0)
    assert tela.palco.legenda == t("gestos.reconhecido", acao="Voltar página")


def test_correcao_diz_o_dedo_errado():
    aberta = maos("mover", 1.0)[0]
    assert dica_de_correcao(aberta, "deslizar_direita") == ("dobrar", "3")
    assert dica_de_correcao(maos("pausa", 1.0)[0], "tres_dedos") == ("esticar", "1")
    assert dica_de_correcao(aberta, "clique")[0] == "encostar"
    for g in GESTOS:
        if g.id not in ("clique", "direito"):
            assert dica_de_correcao(maos(g.id, 1.0)[0], g.id) is None, g.id


def test_gesto_gravado_renomear_e_apagar(mundo):
    tela = mundo.mostrar("gestos")
    gesto = com_proprio(mundo)
    tela.escolher_gesto(gesto)
    assert tela.nome.isVisible() and tela.apagar.isVisible()
    tela.nome.setText("Chifrinho")
    tela.nome.editingFinished.emit()
    assert mundo.config.gestos_proprios[0].nome == "Chifrinho" and tela.titulo.text() == "Chifrinho"
    tela.nome.setText("   ")
    tela.nome.editingFinished.emit()
    assert mundo.config.gestos_proprios[0].nome == "Chifrinho"
    ponte.ajustar_gesto(mundo.config, "fotos", gesto, ligado=False)
    tela.apagar.click()
    folha = mundo.folha()
    assert mundo.config.gestos_proprios, "só apaga depois de confirmar"
    folha.botao_sim.click()
    assert mundo.config.gestos_proprios == []
    assert all(gesto not in p.gestos for p in mundo.config.perfis)
    assert tela.gesto == "deslizar_direita"


def test_clicar_em_outro_gesto_enquanto_edita_o_nome(mundo):
    tela = mundo.mostrar("gestos")
    gesto = com_proprio(mundo)
    tela.escolher_gesto(gesto)
    mundo.app.processEvents()
    tela.nome.setFocus()
    tela.nome.setText("Outro nome")
    tela.nome.editingFinished.emit()
    mundo.app.processEvents()
    clicar(mundo.janela, tela.faixa.cartao("joia"))
    assert tela.gesto == "joia" and mundo.config.gestos_proprios[0].nome == "Outro nome"


def clicar(janela, alvo):
    QTest.mouseClick(janela.windowHandle(), Qt.LeftButton, Qt.NoModifier,
                     alvo.mapTo(janela, QPoint(alvo.width() // 2, alvo.height() // 2)))


@pytest.mark.parametrize("largura, altura", [(1000, 640), (1360, 860)])
def test_gesto_escolhido_fica_a_vista(mundo, largura, altura):
    tela = mundo.mostrar("gestos", largura, altura)
    for g in GESTOS:
        tela.escolher_gesto(g.id)
        mundo.app.processEvents()
        cartao = tela.faixa.cartao(g.id)
        x = cartao.mapTo(tela.faixa, QPoint(0, 0)).x()
        assert x >= 0 and x + cartao.width() <= tela.faixa.width(), g.id


def test_o_mesmo_gesto_faz_coisas_diferentes_em_cada_programa(mundo):
    tela = mundo.mostrar("gestos")
    tela.escolher_gesto("deslizar_direita")
    tela.usar_programa("SumatraPDF.exe")
    novo = mundo.controle.config.perfis[-1]
    assert novo.programas == ["sumatrapdf.exe"] and tela.perfil == novo.id
    tela._mudar(acao=Acao(TipoAcao.ATALHO, "pagedown"))
    linhas = [b.accessibleName() for b in tela._grupo_perfis.buttons()]
    assert f"{novo.nome}: {nome_acao(Acao(TipoAcao.ATALHO, 'pagedown'))}" in linhas
    assert do(mundo.controle.config, "geral", "deslizar_direita").acao.valor == "left"
    quantos = len(mundo.controle.config.perfis)
    tela.usar_programa("sumatrapdf.exe")
    assert len(mundo.controle.config.perfis) == quantos
