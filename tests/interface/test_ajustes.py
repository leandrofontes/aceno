import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from aceno.interface import atualizador
from aceno.interface.telas import ajustes as modulo
from aceno.textos import t


@pytest.fixture
def tela(mundo):
    tela = mundo.mostrar("ajustes")
    mundo.esperar(lambda: tela.camera.isEnabled())
    return tela


def test_cada_opcao_grava(mundo, tela):
    a = mundo.config.ajustes
    tela.camera.setCurrentIndex(1)
    next(b for b in tela._mao.buttons() if b.property("lado") == "esquerda").click()
    tela.velocidade.controle.setValue(65)
    tela.suavidade.controle.setValue(20)
    tela.pinca.controle.setValue(35)
    tela.posicao.setCurrentIndex(0)
    for linha in (tela.indicador, tela.ligar_ao_abrir, tela.avisar_versao):
        QTest.mouseClick(linha.chave, Qt.LeftButton)
    assert (a.camera, a.mao_dominante, a.velocidade_cursor, a.suavidade, a.sensibilidade_pinca) == \
        (1, "esquerda", 65, 20, 35)
    assert (a.posicao_indicador, a.mostrar_indicador, a.iniciar_ligado, a.procurar_atualizacao) == \
        ("superior_esquerdo", False, False, False)
    assert not tela.posicao.isEnabled()


def test_camera_desligada_da_tomada_continua_na_lista(mundo, tela):
    mundo.controle.ajustar(camera=4)
    assert tela.camera.currentData() == 4 and tela.camera.count() == 3


def test_iniciar_com_o_windows_so_escreve_quando_pedido(mundo, tela):
    assert mundo.inicio_windows.escritas == []
    tela.com_windows.chave.click()
    assert mundo.inicio_windows.escritas == [True] and mundo.config.ajustes.iniciar_com_windows
    tela.com_windows.chave.click()
    assert mundo.inicio_windows.escritas == [True, False]
    mundo.inicio_windows.recusa = True
    tela.com_windows.chave.click()
    assert not tela.com_windows.chave.isChecked() and mundo.avisos


def test_mostra_o_que_o_windows_tem_de_verdade(mundo, tela):
    mundo.config.ajustes.iniciar_com_windows = True
    tela.atualizar()
    assert not tela.com_windows.chave.isChecked()


def test_nenhuma_versao_publicada(mundo, tela):
    mundo.versao = atualizador.SemAtualizacao("atualizar.nenhuma")
    tela.procurar.click()
    mundo.esperar(tela.procurar.isEnabled)
    assert tela.situacao_versao.text() == t("atualizar.nenhuma") and not tela.instalar.isVisible()


def test_procura_silenciosa_nao_incomoda(mundo, tela):
    mundo.versao = atualizador.SemAtualizacao("atualizar.sem_internet")
    tela.procurar_versao(silencioso=True)
    mundo.esperar(tela.procurar.isEnabled)
    assert not tela.situacao_versao.isVisible()


def test_versao_nova_no_codigo_fonte_so_abre_a_pagina(mundo, tela):
    mundo.versao = atualizador.Versao("9.0", "https://x/a.exe", 10, "0" * 64, "https://github.com/x/y/releases/9")
    tela.procurar.click()
    mundo.esperar(tela.instalar.isVisible)
    tela.instalar.click()
    assert mundo.paginas == ["https://github.com/x/y/releases/9"]


def test_empacotado_pergunta_antes_de_baixar(mundo, tela, monkeypatch):
    pedidos, reabertos = [], []
    monkeypatch.setattr(modulo, "CONGELADO", True)
    monkeypatch.setattr(atualizador, "baixar_e_instalar", lambda v, p: (pedidos.append(v), p(40), "novo.exe")[-1])
    tela.reabrir.connect(reabertos.append)
    versao = atualizador.Versao("9.0", "https://x/a.exe", 50_000_000, "0" * 64, "https://x")
    tela._mostrar_versao(versao)
    tela.instalar.click()
    folha = mundo.folha()
    assert pedidos == []
    folha.reject()
    assert pedidos == []
    tela.instalar.click()
    mundo.folha().botao_sim.click()
    mundo.esperar(lambda: reabertos)
    assert pedidos == [versao] and reabertos == ["novo.exe"]


def test_ligacoes_e_apoio(mundo, tela):
    tela.apoiar.click()
    assert mundo.paginas[-1].startswith("https://ko-fi.com/")
