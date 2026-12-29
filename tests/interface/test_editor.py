import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from aceno.contratos import Acao, TipoAcao
from aceno.interface.captura_atalho import _ESPECIAIS, CampoDeAtalho
from aceno.interface.editor_acao import EditorDeAcao, destino_valido
from aceno.motor.teclas import ler_atalho, ler_sequencia


@pytest.fixture
def editar(mundo):
    mundo.mostrar("gestos")

    def abrir(atual=Acao(), continuo=False):
        editor = EditorDeAcao(mundo.janela, "Rock", atual, continuo)
        editor.recebidas = []
        editor.escolhida.connect(editor.recebidas.append)
        editor.abrir()
        mundo.app.processEvents()
        return editor
    return abrir


def teclar(campo, tecla, modificadores=Qt.NoModifier, codigo=0):
    campo.gravar.click()
    assert campo.visor.gravando
    QApplication.sendEvent(campo.visor, QKeyEvent(QEvent.KeyPress, tecla, modificadores, 0, codigo, 0))


def test_continuos_so_oferecem_o_que_acompanha_a_mao(editar):
    editor = editar(Acao(TipoAcao.ROLAGEM), continuo=True)
    assert {a.tipo for a in editor._opcoes} == {TipoAcao.ROLAGEM, TipoAcao.ZOOM, TipoAcao.VOLUME,
                                                 TipoAcao.RODA, TipoAcao.NENHUMA}
    assert editor.paginas.count() == 2
    assert editor._grupo.checkedButton() is not None


def test_acoes_comuns_nao_oferecem_as_continuas(editar):
    assert {a.tipo for a in editar()._opcoes} == {TipoAcao.ATALHO, TipoAcao.NENHUMA}


@pytest.mark.parametrize("acao, pagina", [
    (Acao(TipoAcao.ATALHO, "alt+left"), 0), (Acao(TipoAcao.ATALHO, "ctrl+k"), 1),
    (Acao(TipoAcao.ABRIR, "https://exemplo.com"), 2), (Acao(TipoAcao.SEQUENCIA, "ctrl+c, ctrl+v"), 3)])
def test_abre_na_acao_atual_e_usar_devolve_a_mesma(editar, acao, pagina):
    editor = editar(acao)
    assert editor.paginas.currentIndex() == pagina
    editor.usar.click()
    assert editor.recebidas == [acao]


def test_cancelar_nao_muda_nada(editar):
    editor = editar()
    editor._grupo.buttons()[3].click()
    editor.reject()
    assert editor.recebidas == []


def test_gravar_atalho_pelo_teclado(editar):
    editor = editar()
    editor.ir_para(1)
    assert not editor.usar.isEnabled()
    teclar(editor.atalho, Qt.Key_Control, Qt.ControlModifier, 0x11)
    assert editor.atalho.visor.gravando, "modificador sozinho ainda não é um atalho"
    QApplication.sendEvent(editor.atalho.visor, QKeyEvent(
        QEvent.KeyPress, Qt.Key_Exclam, Qt.ControlModifier | Qt.ShiftModifier, 0, 0x31, 0))
    assert editor.atalho.valor == "ctrl+shift+1"
    editor.usar.click()
    assert editor.recebidas == [Acao(TipoAcao.ATALHO, "ctrl+shift+1")]


def test_esc_e_tab_sao_gravados_em_vez_de_fechar(editar):
    editor = editar()
    editor.ir_para(1)
    for tecla, nome in ((Qt.Key_Escape, "esc"), (Qt.Key_Tab, "tab")):
        teclar(editor.atalho, tecla)
        assert editor.atalho.valor == nome and editor.isVisible()


def test_combinacao_que_o_windows_intercepta_se_monta_nos_botoes(app):
    campo = CampoDeAtalho()
    campo._chaves["win"].click()
    assert campo.valor == "win"
    teclar(campo, Qt.Key_L, codigo=0x4C)
    assert campo.valor == "win+l"
    campo._chaves["win"].click()
    assert campo.valor == "l"
    campo.definir("")
    campo._chaves["ctrl"].click()
    assert campo.valor == ""


def test_teclas_gravadas_existem_no_motor():
    for nome in set(_ESPECIAIS.values()) | {f"f{n}" for n in range(1, 25)}:
        assert ler_atalho(nome)


def test_ctrl_mais_vai_e_volta(app):
    campo = CampoDeAtalho("ctrl++")
    assert ler_atalho(campo.valor)


def test_sequencia(editar):
    editor = editar()
    editor.ir_para(3)
    assert not editor.usar.isEnabled() and not editor.adicionar.isEnabled()
    for tecla, codigo in ((Qt.Key_C, 0x43), (Qt.Key_V, 0x56), (Qt.Key_X, 0x58)):
        teclar(editor.novo_passo, tecla, Qt.ControlModifier, codigo)
        editor.adicionar.click()
    editor._mover(2, -1)
    editor._tirar(0)
    editor.usar.click()
    assert editor.recebidas == [Acao(TipoAcao.SEQUENCIA, "ctrl+x, ctrl+v")]
    assert ler_sequencia(editor.recebidas[0].valor)


def test_sequencia_tem_limite(editar):
    editor = editar(Acao(TipoAcao.SEQUENCIA, ", ".join(["a"] * 20)))
    teclar(editor.novo_passo, Qt.Key_B, codigo=0x42)
    assert not editor.adicionar.isEnabled()


def test_endereco_invalido_explica_e_nao_fecha(editar):
    editor = editar()
    editor.ir_para(2)
    editor.destino.setText("qualquer coisa")
    editor.usar.click()
    assert editor.erro.text() and editor.isVisible() and editor.recebidas == []
    editor.destino.setText("youtube.com")
    assert editor.erro.text() == ""
    QTest.mouseClick(editor.usar, Qt.LeftButton)
    assert editor.recebidas == [Acao(TipoAcao.ABRIR, "https://youtube.com")]


def test_destino_valido(tmp_path):
    arquivo = tmp_path / "meu programa.exe"
    arquivo.touch()
    assert destino_valido(f'"{arquivo}"') == str(arquivo)
    assert destino_valido(" www.exemplo.com/a ") == "https://www.exemplo.com/a"
    for ruim in ("", "calc", "javascript:alert(1)", "file:///c:/x.exe", r"C:\nao\existe.exe", "ftp://a.com", "a b.com"):
        with pytest.raises(ValueError):
            destino_valido(ruim)


def test_teclas_para_os_dois_sentidos_do_zoom(mundo):
    mundo.mostrar("gestos")
    editor = EditorDeAcao(mundo.janela, "Zoom", Acao(TipoAcao.ZOOM), True, "zoom")
    recebidas = []
    editor.escolhida.connect(recebidas.append)
    editor.abrir()
    editor.ir_para(1)
    assert not editor.usar.isEnabled()
    teclar(editor.sentidos[0], Qt.Key_Plus, Qt.ControlModifier)
    assert not editor.usar.isEnabled()
    teclar(editor.sentidos[1], Qt.Key_Minus, Qt.ControlModifier)
    editor.usar.click()
    assert recebidas == [Acao(TipoAcao.TECLAS, "ctrl+add, ctrl+-")]
    assert len(ler_sequencia(recebidas[0].valor)) == 2


def test_editor_abre_nas_teclas_ja_escolhidas(editar):
    acao = Acao(TipoAcao.TECLAS, "pageup, pagedown")
    editor = editar(acao, continuo=True)
    assert editor.paginas.currentIndex() == 1
    editor.usar.click()
    assert editor.recebidas == [acao]
