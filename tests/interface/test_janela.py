import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QAbstractButton, QAbstractSlider, QApplication, QComboBox, QLineEdit, QScrollArea,
                               QScrollBar, QWidget)

from aceno.contratos import GESTOS, Situacao
from aceno.interface import caminhos, icones, ponte
from aceno.interface.aplicativo import Aplicativo
from aceno.interface.controle import RITMO_ESCONDIDO, RITMO_INDICADOR, RITMO_VISIVEL
from aceno.interface.janela import MENU
from aceno.interface.motor_falso import ROTEIRO, MotorFalso

TELAS = [nome for nome, _ in MENU]


def controles(raiz):
    tipos = (QAbstractButton, QComboBox, QLineEdit, QAbstractSlider)
    return [w for w in raiz.findChildren(QWidget) if isinstance(w, tipos) and not isinstance(w, QScrollBar)
            and w.isVisible() and not isinstance(w.parent(), QComboBox)]


@pytest.mark.parametrize("nome", TELAS)
@pytest.mark.parametrize("tamanho", [(1000, 640), (1360, 860)])
def test_alvos_nomes_e_espaco(mundo, nome, tamanho):
    tela = mundo.mostrar(nome, *tamanho)
    mundo.ligar()
    assert (mundo.janela.width(), mundo.janela.height()) == tamanho, "o conteúdo não pode forçar a janela a crescer"
    achados = controles(mundo.janela)
    assert achados
    for w in achados:
        nome_do_controle = w.accessibleName() or (w.text() if hasattr(w, "text") else "")
        assert nome_do_controle.strip(), f"{type(w).__name__} sem nome"
        assert w.height() >= 40 and w.width() >= 40, f"{nome_do_controle}: {w.width()}x{w.height()}"
        grupo = w.group() if isinstance(w, QAbstractButton) else None
        assert any(b.focusPolicy() & Qt.TabFocus for b in (grupo.buttons() if grupo else [w])), nome_do_controle
        x = w.mapTo(mundo.janela, QPoint(0, 0)).x()
        if not mundo.janela.gestos.faixa.isAncestorOf(w):
            assert x >= 0 and x + w.width() <= mundo.janela.width(), nome_do_controle
    assert tela.isVisible()


@pytest.mark.parametrize("nome", TELAS)
def test_nada_rola_para_o_lado(mundo, nome):
    tela = mundo.mostrar(nome, 1000, 640)
    for area in tela.findChildren(QScrollArea):
        if area.isVisible() and not mundo.janela.gestos.faixa.isAncestorOf(area):
            assert area.widget().minimumSizeHint().width() <= area.viewport().width()


def test_menu_pelo_teclado(mundo):
    mundo.mostrar("inicio")
    mundo.janela.activateWindow()
    mundo.app.processEvents()
    for i, nome in enumerate(TELAS, 1):
        QTest.keyClick(mundo.janela, getattr(Qt, f"Key_{i}"), Qt.ControlModifier)
        assert mundo.janela.pilha.currentWidget() is getattr(mundo.janela, nome)


def test_historico_e_botoes_do_inicio(mundo):
    tela = mundo.mostrar("inicio")
    tela.principal.click()
    mundo.assentar()
    mundo.passar(1.0)
    mundo.cena("joia", 0.5)
    for gesto in ("clique", "deslizar_direita", "deslizar_esquerda"):
        mundo.cena(gesto, 1.2)
    assert [d.gesto for d in tela._historico][:2] == ["deslizar_esquerda", "deslizar_direita"]
    tela.desligar.click()
    mundo.assentar()
    mundo.controle.consultar()
    assert mundo.motor.estado().situacao is Situacao.PARADO and not tela.desligar.isEnabled()


def test_erro_do_motor_oferece_tentar_de_novo(mundo):
    from aceno.contratos import Estado
    from aceno.textos import t
    tela = mundo.mostrar("inicio")
    mundo.ligar()
    original = mundo.motor.estado
    mundo.motor.estado = lambda: Estado(Situacao.ERRO, "erro_interno")
    mundo.controle.consultar()
    assert tela.principal.text() == t("inicio.tentar")
    mundo.motor.estado = original
    tela.principal.click()
    mundo.assentar()
    mundo.passar(1.0)
    assert mundo.motor.estado().situacao is Situacao.ATIVO


def test_demonstracao_passa_por_todas_as_cenas_em_todas_as_telas(mundo):
    mundo.ligar()
    mundo.controle.ajustar(mao_dominante="esquerda")
    for nome in TELAS:
        mundo.mostrar(nome)
        for cena in ROTEIRO:
            mundo.cena(cena.gesto, cena.duracao * 0.6, 0.1)
        assert not mundo.janela.grab().isNull()


def test_motor_falso_respeita_o_que_esta_desligado():
    agora = [100.0]
    config = ponte.config_padrao()
    motor = MotorFalso(config, lambda: agora[0])
    motor.iniciar()
    motor.ir_para("joia", 1.1)
    assert motor.estado().ultimo_disparo is None
    ponte.ajustar_gesto(config, "geral", "joia", ligado=True)
    motor.aplicar(config)
    motor.simular(True)
    motor.ir_para("joia", 1.1)
    assert motor.estado().ultimo_disparo.gesto == "joia" and motor.estado().ultimo_disparo.simulado


def test_todo_gesto_e_icone_tem_desenho(app):
    from aceno.interface.pintura_mao import TOM_CLARO, miniatura
    for g in GESTOS:
        assert not miniatura(g.id, 48, TOM_CLARO).isNull()
    for arquivo in (caminhos.RAIZ / "recursos" / "simbolos").glob("*.svg"):
        assert not icones.simbolo(arquivo.stem, "#ffffff").pixmap(20, 20).isNull()
    assert (caminhos.RAIZ / "recursos" / "icones" / "aceno.ico").stat().st_size > 0


@pytest.fixture
def montar(app):
    feitos = []

    def fazer(**opcoes):
        class Quieto:
            ligado = staticmethod(lambda: False)
        p = Aplicativo(app, demo=True, abrir_pagina=lambda _u: None, listar_cameras=lambda: [(0, "Webcam")],
                       inicio_windows=Quieto, consultar=lambda: None, **opcoes)
        feitos.append(p)
        app.processEvents()
        return p
    yield fazer
    for p in feitos:
        p.encerrar()
    app.setQuitOnLastWindowClosed(True)


def test_abre_ligado_e_visivel(montar):
    p = montar()
    assert p.janela.isVisible() and p.controle.ligado and not p.janela.no_tutorial


def test_primeira_abertura_mostra_o_tutorial_sem_ligar_a_camera(montar):
    config = ponte.config_padrao()
    p = montar(config=config)
    p.encerrar()
    motor = MotorFalso(ponte.config_padrao())
    p = Aplicativo(QApplication.instance(), config=ponte.config_padrao(), motor=motor, salvar=lambda c: None,
                   abrir_pagina=lambda _u: None, listar_cameras=lambda: [], consultar=lambda: None,
                   inicio_windows=type("Q", (), {"ligado": staticmethod(lambda: False)}))
    p._espera.stop()
    p.controle._fila.esperar()
    assert p.janela.no_tutorial and p.janela.isVisible()
    assert motor.estado().situacao is Situacao.PARADO
    p.encerrar()


def test_ritmo_cai_com_a_janela_escondida(montar):
    p = montar()
    p.tem_bandeja = True
    assert p.controle._relogio.interval() == RITMO_VISIVEL
    p.janela.close()
    assert not p.janela.isVisible() and p.controle._relogio.interval() == RITMO_INDICADOR
    assert not p.janela.inicio.palco._timer.isActive(), "nada é desenhado sem ninguém vendo"
    p.controle.ajustar(mostrar_indicador=False)
    assert p.controle._relogio.interval() == RITMO_ESCONDIDO
    p.abrir()
    assert p.janela.isVisible() and p.controle._relogio.interval() == RITMO_VISIVEL


def test_sem_bandeja_fechar_a_janela_fecha_mesmo(montar):
    p = montar()
    p.tem_bandeja = False
    p.janela.close()
    assert not p.janela.isVisible()


def test_encerrar_para_o_motor(montar):
    p = montar()
    p.encerrar()
    p.encerrar()
    assert p.controle.motor.estado().situacao is Situacao.PARADO


def test_demonstracao_nao_grava_ajustes(montar, monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    p = montar()
    p.controle.ajustar(suavidade=1)
    p.encerrar()
    assert list(tmp_path.iterdir()) == []
