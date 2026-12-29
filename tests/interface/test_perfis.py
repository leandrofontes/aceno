import json

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from aceno.contratos import Acao, TipoAcao
from aceno.interface import ponte
from aceno.interface.telas.perfis import EscolherPrograma


@pytest.fixture
def tela(mundo):
    return mundo.mostrar("perfis")


def perfil(mundo, pid):
    return next((p for p in mundo.config.perfis if p.id == pid), None)


def test_criar_renomear_e_apagar(mundo, tela):
    tela.novo.click()
    novo = mundo.config.perfis[-1]
    assert tela.escolhido == novo.id and tela.nome.hasFocus()
    tela.nome.setText("Jogos")
    tela.nome.editingFinished.emit()
    assert novo.nome == "Jogos"
    tela.apagar.click()
    assert perfil(mundo, novo.id)
    mundo.folha().botao_sim.click()
    assert perfil(mundo, novo.id) is None and tela.escolhido == "geral"


def test_geral_nao_se_apaga_nem_se_renomeia(mundo, tela):
    tela.escolher("geral")
    assert not tela.apagar.isVisible() and not tela.nome.isEnabled() and not tela.bloco.isVisible()


def test_trocar_de_perfil_enquanto_edita_o_nome(mundo, tela):
    tela.escolher("fotos")
    mundo.janela.activateWindow()
    tela.nome.setFocus()
    mundo.app.processEvents()
    tela.nome.selectAll()
    QTest.keyClicks(tela.nome, "Imagens")
    alvo = next(c for c in tela._cartoes if c.perfil.id == "navegador")
    QTest.mouseClick(mundo.janela.windowHandle(), Qt.LeftButton, Qt.NoModifier,
                     alvo.mapTo(mundo.janela, QPoint(60, 30)))
    mundo.app.processEvents()
    assert perfil(mundo, "fotos").nome == "Imagens"
    assert tela.escolhido == "navegador" and tela.nome.text() == perfil(mundo, "navegador").nome


def test_programa_pertence_a_um_perfil_so(mundo, tela):
    tela.escolher("fotos")
    tela.associar("CHROME.EXE")
    assert "chrome.exe" in perfil(mundo, "fotos").programas
    assert "chrome.exe" not in perfil(mundo, "navegador").programas
    assert mundo.avisos
    tela._tirar("chrome.exe")
    assert "chrome.exe" not in perfil(mundo, "fotos").programas


def test_lista_de_programas_abertos(mundo, tela):
    escolhidos = []
    folha = EscolherPrograma(tela, escolhidos.append, ["code.exe"],
                             lambda: [("code.exe", "Editor"), ("vlc.exe", "Filme")])
    folha.abrir()
    mundo.esperar(lambda: folha.lista.count() == 2 and folha.lista.itemAt(0).widget().toolTip() == "vlc.exe")
    folha.lista.itemAt(0).widget().click()
    assert escolhidos == ["vlc.exe"] and not folha.isVisible()


def test_exportar_e_importar(mundo, tela, tmp_path):
    arquivo = str(tmp_path / "navegador.json")
    tela.escolher("navegador")
    tela.exportar_para(arquivo)
    antes = len(mundo.config.perfis)
    assert tela.importar_de(arquivo) is None, "atalhos comuns não pedem confirmação"
    novo = mundo.config.perfis[-1]
    assert len(mundo.config.perfis) == antes + 1 and novo.nome == "Navegador 2" and novo.id != "navegador"
    assert novo.programas == [], "os programas continuam com o perfil que já os usava"


@pytest.mark.parametrize("acao", [Acao(TipoAcao.ABRIR, "https://exemplo.com/a"),
                                  Acao(TipoAcao.SEQUENCIA, "win+r, c, m, d, enter")])
def test_importar_acao_perigosa_pede_confirmacao(mundo, tela, tmp_path, acao):
    from PySide6.QtWidgets import QLabel
    arquivo = str(tmp_path / "p.json")
    ponte.ajustar_gesto(mundo.config, "fotos", "joia", ligado=True, acao=acao)
    tela.escolher("fotos")
    tela.exportar_para(arquivo)
    antes = len(mundo.config.perfis)
    folha = tela.importar_de(arquivo)
    assert len(mundo.config.perfis) == antes
    assert any(acao.valor in r.text() for r in folha.findChildren(QLabel)), "mostra o que vai acontecer"
    folha.reject()
    assert len(mundo.config.perfis) == antes
    tela.importar_de(arquivo).botao_sim.click()
    assert mundo.config.perfis[-1].gestos["joia"].acao == acao


def test_arquivo_ruim_so_avisa(mundo, tela, tmp_path):
    for conteudo in ("isto não é json", json.dumps({"perfil": 3}), "[]"):
        ruim = tmp_path / "ruim.json"
        ruim.write_text(conteudo, "utf-8")
        assert tela.importar_de(str(ruim)) is None
    assert tela.importar_de(str(tmp_path / "nao_existe.json")) is None
    assert len(mundo.avisos) == 4 and mundo.salvos == []


def test_exportar_sem_permissao_avisa(mundo, tela, tmp_path):
    tela.exportar_para(str(tmp_path / "pasta" / "que" / "nao" / "existe.json"))
    assert mundo.avisos


def test_perfil_em_uso_aparece(mundo, tela):
    mundo.ligar()
    mundo.cena("mover", 1.0)
    assert [c.perfil.id for c in tela._cartoes if c.em_uso] == ["navegador"]


def test_editar_leva_aos_gestos_do_perfil(mundo, tela):
    tela.escolher("fotos")
    tela.editar.click()
    assert mundo.janela.pilha.currentWidget() is mundo.janela.gestos and mundo.janela.gestos.perfil == "fotos"
