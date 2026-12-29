import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from aceno.interface.bandeja import Bandeja
from aceno.interface.indicador import Indicador
from aceno.textos import t


@pytest.fixture
def indicador(mundo):
    i = Indicador(mundo.controle, mundo.relogio)
    mundo.ligar()
    yield i
    i.hide()


def test_nao_recebe_clique_nem_foco(indicador):
    for marca in (Qt.WindowTransparentForInput, Qt.WindowDoesNotAcceptFocus, Qt.WindowStaysOnTopHint, Qt.Tool):
        assert indicador.windowFlags() & marca
    assert indicador.testAttribute(Qt.WA_ShowWithoutActivating)


def test_mostra_modo_e_depois_a_acao(mundo, indicador):
    mundo.cena("mover", 1.0)
    assert indicador.aparecendo and indicador._cara[2:] == (t("modo.mouse"), "Navegador")
    mundo.cena("deslizar_direita", 1.1)
    assert indicador._cara[2] == "Voltar página"


def test_clique_nao_troca_o_que_esta_escrito(mundo, indicador):
    mundo.cena("clique", 0.9)
    assert indicador._cara[2] == t("modo.mouse")


def test_some_sem_mao_e_quando_desligado(mundo, indicador):
    mundo.cena("", 1.75, 1.75)
    assert not indicador.aparecendo
    mundo.cena("mover", 1.0)
    assert indicador.aparecendo
    mundo.controle.ajustar(mostrar_indicador=False)
    mundo.controle.consultar()
    assert not indicador.aparecendo


def test_pausa_aparece_por_pouco_tempo(mundo, indicador):
    mundo.cena("mover", 1.0)
    mundo.controle.pausar(True)
    mundo.assentar()
    mundo.passar(0.5)
    assert indicador.aparecendo and indicador._cara[2] == t("modo.pausa")
    mundo.passar(2.0)
    assert not indicador.aparecendo


@pytest.mark.parametrize("canto", ["superior_esquerdo", "superior_direito", "inferior_esquerdo", "inferior_direito"])
def test_fica_no_canto_escolhido(mundo, indicador, canto):
    mundo.controle.ajustar(posicao_indicador=canto)
    mundo.cena("mover", 1.0)
    indicador.posicionar()
    area, g = QGuiApplication.primaryScreen().availableGeometry(), indicador.geometry()
    assert area.contains(g)
    assert (g.center().y() < area.center().y()) == canto.startswith("superior")
    assert (g.center().x() < area.center().x()) == canto.endswith("esquerdo")


def test_menu_da_bandeja_acompanha_o_estado(mundo):
    b = Bandeja(mundo.controle)
    assert b.alternar.text() == t("menu.ligar")
    b.alternar.trigger()
    mundo.assentar()
    mundo.passar(1.2)
    assert b.alternar.text() == t("menu.pausar") and "Navegador" in b.icone.toolTip()
    b.alternar.trigger()
    mundo.assentar()
    mundo.controle.consultar()
    assert b.alternar.text() == t("menu.retomar")


def test_aviso_de_que_continua_so_uma_vez(mundo):
    b = Bandeja(mundo.controle)
    avisos = []
    b.icone.showMessage = lambda *a: avisos.append(a)
    b.avisar_que_continua()
    b.avisar_que_continua()
    assert len(avisos) == 1
