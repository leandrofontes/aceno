import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QAbstractSlider, QApplication, QComboBox, QLineEdit, QScrollArea, QScrollBar

from aceno.contratos import Acao, TipoAcao
from aceno.interface.componentes import Rolagem
from aceno.interface.editor_acao import EditorDeAcao
from aceno.interface.gravar_gesto import GravarGesto
from aceno.interface.janela import tamanho_inicial
from aceno.interface.telas.perfis import EscolherPrograma

BARRA = 32
TAMANHOS = [(1280, 672 - BARRA), (1092, 566 - BARRA)]
TELAS = ("inicio", "gestos", "perfis", "calibracao", "ajustes")


def visivel_inteiro(w, janela):
    area = QRect(w.mapTo(janela, QPoint(0, 0)), w.size())
    return janela.rect().contains(area) and w.visibleRegion().boundingRect().size() == w.size()


def principais(j, nome):
    tela = getattr(j, nome)
    return {"inicio": [j.inicio.principal, j.inicio.desligar], "gestos": [j.gestos.testar, j.gestos.gravar],
            "perfis": [tela.exportar if nome == "perfis" else None, j.perfis.novo, j.perfis.importar],
            "calibracao": [j.calibracao.principal], "ajustes": [j.ajustes.apoiar]}[nome]


@pytest.mark.parametrize("tamanho", TAMANHOS)
@pytest.mark.parametrize("nome", TELAS)
def test_botoes_principais_sempre_a_vista(mundo, nome, tamanho):
    mundo.mostrar(nome, *tamanho)
    j = mundo.janela
    assert (j.width(), j.height()) == tamanho, "o conteúdo não pode forçar a janela a crescer"
    for b in (*principais(j, nome), j.alternar, *(b for b, _ in j._botoes.values())):
        assert visivel_inteiro(b, j), b.text()


@pytest.mark.parametrize("tamanho", TAMANHOS)
def test_calibracao_inteira(mundo, tamanho):
    tela = mundo.mostrar("calibracao", *tamanho)
    for fase in ("area", "pinca", "fim"):
        tela._area = (0.1, 0.1, 0.9, 0.9)
        tela._ir(fase)
        mundo.app.processEvents()
        for b in (tela.principal, tela.cancelar):
            assert visivel_inteiro(b, mundo.janela), (fase, b.text())
        assert tela.visuais.height() >= 200


@pytest.mark.parametrize("tamanho", TAMANHOS)
@pytest.mark.parametrize("passo", range(5))
def test_tutorial_cabe(novato, tamanho, passo):
    novato.mostrar("inicio", *tamanho)
    novato.janela.abrir_tutorial()
    tutorial = novato.janela.tutorial
    tutorial.ir(passo)
    novato.app.processEvents()
    for w in (tutorial.principal, tutorial.titulo, tutorial.texto, *([tutorial.pular] if passo < 4 else [])):
        assert visivel_inteiro(w, novato.janela)
    assert (novato.janela.width(), novato.janela.height()) == tamanho


@pytest.mark.parametrize("tamanho", TAMANHOS)
@pytest.mark.parametrize("qual", ["gravar", "prontas", "sequencia", "atalho", "programa"])
def test_dialogos_cabem(mundo, tamanho, qual):
    mundo.mostrar("gestos", *tamanho)
    j = mundo.janela
    if qual == "gravar":
        f = GravarGesto(j, mundo.controle)
        for w in (f.recado, f.nome, f.salvar):
            w.show()
        f.recado.setText("Parecido com um gesto que já existe. " * 3)
    elif qual == "programa":
        f = EscolherPrograma(j, print, [], lambda: [])
    else:
        f = EditorDeAcao(j, "Rock", Acao(TipoAcao.SEQUENCIA, "ctrl+c, alt+tab, ctrl+v"), False)
        f.ir_para({"prontas": 0, "atalho": 1, "sequencia": 3}[qual])
    f.abrir()
    mundo.app.processEvents()
    assert f.height() <= j.height() and f.minimumSizeHint().height() <= f.height()
    for b in f.findChildren(QAbstractButton):
        if b.text() and b.isVisible() and not any(isinstance(p, QScrollArea) for p in pais(b)):
            assert QRect(b.mapTo(f, QPoint(0, 0)), b.size()).bottom() <= f.height(), b.text()
    f.reject()


def pais(w):
    while w := w.parentWidget():
        yield w


def test_tamanho_inicial():
    assert tamanho_inicial(QSize(1920, 1032)) == (QSize(1360, 860), False)
    for area in (QSize(1536, 816), QSize(1280, 672), QSize(1092, 566)):
        tamanho, maximizada = tamanho_inicial(area)
        assert maximizada and tamanho.width() <= area.width() and tamanho.height() < area.height()


def interativos(raiz):
    tipos = (QAbstractButton, QComboBox, QLineEdit, QAbstractSlider)
    return [w for w in raiz.findChildren(object) if isinstance(w, tipos) and not isinstance(w, QScrollBar)
            and w.isVisible() and w.isEnabled() and not isinstance(w.parent(), QComboBox)]


def percorrer(janela, limite=150):
    janela.activateWindow()
    QApplication.processEvents()
    vistos = []
    for _ in range(limite):
        QTest.keyClick(QApplication.focusWidget() or janela, Qt.Key_Tab)
        atual = QApplication.focusWidget()
        assert atual is not None
        if atual in vistos:
            return vistos
        vistos.append(atual)
    raise AssertionError("o Tab não dá a volta")


def alcancaveis(vistos):
    todos = set(vistos)
    for w in vistos:
        if isinstance(w, QAbstractButton) and w.group():
            todos.update(w.group().buttons())
    return todos


def conferir(janela):
    vistos = percorrer(janela)
    todos = alcancaveis(vistos)
    for w in interativos(janela):
        assert w in todos, f"{type(w).__name__} {w.accessibleName() or getattr(w, 'text', str)()}"
    return vistos


@pytest.mark.parametrize("tamanho", [(1360, 860), TAMANHOS[1]])
@pytest.mark.parametrize("nome", TELAS)
def test_tudo_se_alcanca_com_o_tab(mundo, nome, tamanho):
    tela = mundo.mostrar(nome, *tamanho)
    mundo.ligar()
    if nome == "perfis":
        tela.escolher("navegador")
    vistos = conferir(mundo.janela)
    if nome == "gestos":
        for gesto in ("mover", "clique", "pausa", "rolar"):
            tela.escolher_gesto(gesto)
            conferir(mundo.janela)
    for area in tela.findChildren(Rolagem):
        if area.isVisible() and area.verticalScrollBar().maximum():
            assert area in vistos, "texto que só o mouse rola"


@pytest.mark.parametrize("nome", ["ajustes", "gestos", "perfis"])
def test_quem_recebe_o_foco_rola_ate_aparecer(mundo, nome):
    mundo.mostrar(nome, *TAMANHOS[1])
    j = mundo.janela
    j.activateWindow()
    for _ in range(45):
        QTest.keyClick(QApplication.focusWidget() or j, Qt.Key_Tab)
        w = QApplication.focusWidget()
        for _ in range(40):
            mundo.app.processEvents()
            if w.visibleRegion().boundingRect().height() >= min(30, w.height()):
                break
            QTest.qWait(10)
        if not isinstance(w, QScrollArea):
            assert w.visibleRegion().boundingRect().height() >= min(30, w.height()), w.accessibleName() or w


def test_setas_trocam_de_gesto_perfil_e_mao(mundo):
    gestos = mundo.mostrar("gestos")
    mundo.janela.activateWindow()
    atual = gestos.faixa.cartao(gestos.gesto)
    atual.setFocus()
    QTest.keyClick(atual, Qt.Key_Right)
    assert gestos.gesto != "deslizar_direita"
    perfis = mundo.mostrar("perfis")
    cartao = next(c for c in perfis._cartoes if c.isChecked())
    cartao.setFocus()
    QTest.keyClick(cartao, Qt.Key_Down)
    assert perfis.escolhido != "geral"


def test_tutorial_pelo_teclado(novato):
    novato.mostrar()
    novato.janela.abrir_tutorial()
    for passo in range(5):
        novato.janela.tutorial.ir(passo)
        conferir(novato.janela)
    novato.janela.tutorial.ir(1)
    QTest.keyClick(novato.janela, Qt.Key_2, Qt.ControlModifier)
    assert novato.janela.pilha.currentWidget() is novato.janela.inicio, "atalho do menu não mexe por baixo do tutorial"


def test_calibracao_devolve_o_foco(mundo):
    tela = mundo.mostrar("calibracao")
    mundo.janela.activateWindow()
    tela.principal.setFocus()
    for _ in range(3):
        QTest.keyClick(QApplication.focusWidget(), Qt.Key_Space)
        assert QApplication.focusWidget() is not None and QApplication.focusWidget().isVisible()
        if tela.fase == "area":
            tela._area = (0.1, 0.1, 0.9, 0.9)
            tela._ir("pinca")
    tela.cancelar.setFocus()
    QTest.keyClick(tela.cancelar, Qt.Key_Space)
    assert tela.fase == "intro" and QApplication.focusWidget().isVisible()


@pytest.mark.parametrize("qual", ["gravar", "editor", "vazio", "programa"])
def test_dialogos_pelo_teclado(mundo, qual):
    mundo.mostrar("gestos")
    j = mundo.janela
    if qual == "gravar":
        f = GravarGesto(j, mundo.controle)
    elif qual == "programa":
        f = EscolherPrograma(j, print, [], lambda: [("vlc.exe", "Filme"), ("code.exe", "Editor")])
    else:
        acao = Acao(TipoAcao.SEQUENCIA, "ctrl+c, alt+tab, ctrl+v") if qual == "editor" else Acao(TipoAcao.ATALHO, "ctrl+f9")
        f = EditorDeAcao(j, "Rock", acao, False)
    f.abrir()
    if qual == "programa":
        mundo.esperar(lambda: f.lista.count() == 3)
    for pagina in range(4 if qual in ("editor", "vazio") else 1):
        if qual in ("editor", "vazio"):
            f.ir_para(pagina)
        conferir(f)
    QTest.keyClick(f, Qt.Key_Escape)
    assert not f.isVisible()


@pytest.mark.parametrize("tamanho", [(1360, 860), *TAMANHOS])
def test_aviso_nao_cobre_os_botoes_do_inicio(mundo, tamanho):
    tela = mundo.mostrar("inicio", *tamanho)
    j = mundo.janela
    j.avisar("Não consegui abrir jogo. Confira a ação deste gesto.", erro=True)
    mundo.app.processEvents()
    aviso = QRect(j.aviso.mapTo(j, QPoint(0, 0)), j.aviso.size())
    for b in (tela.principal, tela.desligar):
        assert not aviso.intersects(QRect(b.mapTo(j, QPoint(0, 0)), b.size()))
