import sys
import threading
import time

import pytest

from aceno.contratos import Acao, TipoAcao
from aceno.motor import entrada
from aceno.motor.acoes import Executor, unidades_por_mao
from aceno.motor.teclas import ler_atalho, ler_sequencia

CTRL = entrada.CTRL


class SaidaFalsa:
    def __init__(self):
        self.feito = []
        self.abertos = []
        self.falhar = False

    def codigos(self, teclas):
        return [CTRL if t == "ctrl" else ord(t[0]) + 1000 for t in teclas]

    def tecla(self, codigo, baixo):
        if self.falhar and baixo:
            raise OSError("falhou")
        self.feito.append((codigo, baixo))

    def roda(self, unidades):
        self.feito.append(("roda", unidades))

    def abrir(self, destino):
        self.abertos.append(destino)

    @property
    def presas(self):
        presas = []
        for item in self.feito:
            if item[0] != "roda":
                presas.append(item[0]) if item[1] else presas.remove(item[0])
        return presas

    @property
    def rodou(self):
        return sum(v for nome, v in self.feito if nome == "roda")


def esperar(condicao, prazo=2.0):
    fim = time.perf_counter() + prazo
    while not condicao() and time.perf_counter() < fim:
        time.sleep(0.005)
    assert condicao()


@pytest.fixture
def saida():
    return SaidaFalsa()


@pytest.fixture
def executor(saida):
    e = Executor(saida)
    e.iniciar()
    yield e
    e.fechar()
    assert saida.presas == []


def test_atalho_aperta_na_ordem_e_solta_ao_contrario(executor, saida):
    executor.executar(Acao(TipoAcao.ATALHO, "ctrl+t"))
    esperar(lambda: len(saida.feito) == 4)
    assert saida.feito == [(CTRL, True), (1116, True), (1116, False), (CTRL, False)]


def test_sequencia_faz_um_passo_por_vez(executor, saida):
    executor.executar(Acao(TipoAcao.SEQUENCIA, "ctrl+k, s"))
    esperar(lambda: len(saida.feito) == 6)
    assert saida.feito[4:] == [(1115, True), (1115, False)]


def test_pedir_acao_nao_bloqueia_quem_chama(executor, saida):
    antes = time.perf_counter()
    for _ in range(5):
        executor.executar(Acao(TipoAcao.SEQUENCIA, "a, b, c, d"))
        executor.continuar(TipoAcao.ROLAGEM, 300)
    assert time.perf_counter() - antes < 0.05


def test_soltar_no_meio_da_sequencia_cancela_e_solta(executor, saida):
    executor.executar(Acao(TipoAcao.SEQUENCIA, ", ".join("abcdefgh")))
    esperar(lambda: len(saida.feito) >= 1)
    executor.soltar()
    assert saida.presas == []
    feito = len(saida.feito)
    time.sleep(0.2)
    assert len(saida.feito) == feito


def test_rolagem_sai_em_fracoes_e_soma_certo(executor, saida):
    executor.continuar(TipoAcao.ROLAGEM, 540)
    esperar(lambda: saida.rodou == 540)
    partes = [v for _, v in saida.feito]
    assert len(partes) > 8 and max(partes) < 200
    executor.continuar(TipoAcao.ROLAGEM, -333.4)
    esperar(lambda: abs(saida.rodou - 206.6) < 2)


def test_zoom_segura_ctrl_so_enquanto_dura(executor, saida):
    executor.continuar(TipoAcao.ZOOM, 240)
    esperar(lambda: saida.rodou == 240)
    assert saida.feito[0] == (CTRL, True)
    esperar(lambda: saida.presas == [])
    assert saida.feito[-1] == (CTRL, False)
    executor.continuar(TipoAcao.ZOOM, 500)
    esperar(lambda: saida.presas == [CTRL])
    executor.fim_continuo()
    assert saida.presas == []


def test_fim_do_gesto_descarta_o_que_faltava_rolar(executor, saida):
    executor.continuar(TipoAcao.ROLAGEM, 5000)
    esperar(lambda: saida.rodou > 0)
    executor.fim_continuo()
    rodou = saida.rodou
    time.sleep(0.1)
    assert saida.rodou - rodou < 1000
    assert saida.rodou < 4000


def test_volume_anda_em_toques_inteiros(executor, saida):
    executor.continuar(TipoAcao.VOLUME, 100)
    time.sleep(0.05)
    assert saida.feito == []
    executor.continuar(TipoAcao.VOLUME, 150)
    esperar(lambda: len(saida.feito) == 4)


def test_falha_no_teclado_nao_mata_a_thread_nem_prende_tecla(executor, saida):
    saida.falhar = True
    executor.executar(Acao(TipoAcao.ATALHO, "ctrl+t"))
    time.sleep(0.1)
    saida.falhar, saida.feito = False, []
    executor.executar(Acao(TipoAcao.ATALHO, "a"))
    esperar(lambda: len(saida.feito) == 2)


def test_fechar_e_iniciar_de_novo_deixa_uma_thread_so(executor):
    for _ in range(5):
        executor.fechar()
        executor.iniciar()
    esperar(lambda: sum(t.name == "AcenoAcoes" and t.is_alive() for t in threading.enumerate()) == 1)


def test_abrir_aceita_so_caminho_completo_e_http(executor, saida):
    ruins = ("notepad.exe", "file:///c:/x.exe", "javascript:alert(1)", "calc", "c:relativo.exe",
             "http://", "https://a b.com", "ms-settings:", "C:\\a.txt:oculto")
    for ruim in ruins:
        executor.executar(Acao(TipoAcao.ABRIR, ruim))
        time.sleep(0.01)
    time.sleep(0.05)
    assert saida.abertos == []
    executor.executar(Acao(TipoAcao.ABRIR, "https://exemplo.com/a?b=1&c=2"))
    esperar(lambda: saida.abertos == ["https://exemplo.com/a?b=1&c=2"])
    time.sleep(0.02)
    executor.executar(Acao(TipoAcao.ABRIR, "C:\\Programas\\meu app.exe"))
    esperar(lambda: saida.abertos[1:] == ["C:\\Programas\\meu app.exe"])


def test_abrir_com_sistema_nao_usa_shell_nem_argumentos(tmp_path, monkeypatch):
    chamadas = []
    monkeypatch.setattr(entrada.os, "startfile", lambda *a: chamadas.append(a), raising=False)
    entrada.abrir_com_sistema("https://exemplo.com")
    arquivo = tmp_path / "meu & arquivo.txt"
    arquivo.write_text("x")
    entrada.abrir_com_sistema(str(arquivo))
    assert chamadas == [("https://exemplo.com",), (str(arquivo), "open", "", str(tmp_path))]
    with pytest.raises(FileNotFoundError):
        entrada.abrir_com_sistema(str(tmp_path / "nada.exe"))


def test_sensibilidade_aumenta_o_passo():
    for tipo in (TipoAcao.ROLAGEM, TipoAcao.ZOOM, TipoAcao.VOLUME):
        assert unidades_por_mao(tipo, 10) < unidades_por_mao(tipo, 50) < unidades_por_mao(tipo, 100)


@pytest.mark.parametrize("texto, teclas", [
    ("ctrl+shift+t", ("ctrl", "shift", "t")), ("Alt+Left", ("alt", "left")), ("+", ("+",)),
    ("ctrl++", ("ctrl", "+")), ("ctrl+,", ("ctrl", ",")), ("playpause", ("playpause",)),
    ("win+d", ("win", "d")),
])
def test_ler_atalho(texto, teclas):
    assert ler_atalho(texto) == teclas


@pytest.mark.parametrize("texto", ["", "ctrl+", "ctrl+nada", "a+a", "+a", "a+b+c+d+e+f+g"])
def test_atalho_invalido(texto):
    with pytest.raises(ValueError):
        ler_atalho(texto)


def test_ler_sequencia():
    assert ler_sequencia("ctrl+k, ctrl+,") == (("ctrl", "k"), ("ctrl", ","))
    with pytest.raises(ValueError):
        ler_sequencia(", ".join("a" * 21))


@pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")
def test_codigos_do_windows():
    saida = entrada.SaidaWindows()
    assert saida.codigos(["ctrl", "shift", "t"]) == [0x11, 0x10, 0x54]
    assert saida.codigos(["alt", "left"]) == [0x12, 0x25]
    assert saida.codigos(["win", "tab"]) == [0x5B, 0x09]
    import ctypes
    assert ctypes.sizeof(entrada._Entrada) == (40 if sys.maxsize > 2**32 else 28)


@pytest.mark.parametrize("acao", [Acao(TipoAcao.ABRIR, "C:\\sumiu\\a.exe"), Acao(TipoAcao.ATALHO, "ctrl+t")])
def test_acao_que_falha_avisa_quem_pediu(saida, acao):
    falhas = []

    def sumiu(_):
        raise FileNotFoundError("C:\\sumiu\\a.exe")
    saida.abrir, saida.falhar = sumiu, True
    e = Executor(saida, ao_falhar=falhas.append)
    e.iniciar()
    e.executar(acao, "pedido 1")
    esperar(lambda: falhas == ["pedido 1"])
    e.fechar()


def test_cancelar_a_permissao_do_windows_nao_e_falha(saida):
    falhas, tentou = [], []

    def cancelar(_):
        tentou.append(1)
        erro = OSError("cancelado")
        erro.winerror = 1223
        raise erro
    saida.abrir = cancelar
    e = Executor(saida, ao_falhar=falhas.append)
    e.iniciar()
    e.executar(Acao(TipoAcao.ABRIR, "C:\\a.exe"), "pedido")
    esperar(lambda: tentou)
    time.sleep(0.05)
    e.fechar()
    assert falhas == []


@pytest.mark.parametrize("unidades, tecla", [(300, "a"), (-300, "b")])
def test_teclas_repetem_enquanto_a_mao_anda(executor, saida, unidades, tecla):
    executor.continuar(TipoAcao.TECLAS, 100, "ctrl+a, ctrl+b")
    time.sleep(0.05)
    assert saida.feito == []
    executor.fim_continuo()
    executor.continuar(TipoAcao.TECLAS, unidades, "ctrl+a, ctrl+b")
    esperar(lambda: len(saida.feito) == 8)
    codigo = ord(tecla) + 1000
    assert saida.feito == [(CTRL, True), (codigo, True), (codigo, False), (CTRL, False)] * 2


def test_trocar_de_programa_no_meio_nao_aperta_a_tecla_do_outro(saida):
    executor = Executor(saida)
    executor.continuar(TipoAcao.TECLAS, 1200, "a, b")
    executor.continuar(TipoAcao.TECLAS, 130, "c, d")
    executor.passo(0.01, 1.0)
    executor.passo(0.01, 1.1)
    assert [c for c, baixo in saida.feito if baixo] == [ord("c") + 1000]


def test_fim_do_gesto_para_as_teclas(executor, saida):
    executor.continuar(TipoAcao.TECLAS, 12000, "a, b")
    esperar(lambda: saida.feito)
    executor.fim_continuo()
    time.sleep(0.06)
    feitos = len(saida.feito)
    time.sleep(0.1)
    assert len(saida.feito) == feitos < 40


def test_roda_clique_a_clique_so_envia_cliques_inteiros(executor, saida):
    executor.continuar(TipoAcao.RODA, 290)
    esperar(lambda: saida.rodou == 240)
    executor.fim_continuo()
    executor.continuar(TipoAcao.RODA, -130)
    esperar(lambda: saida.rodou == 120)
    assert saida.feito == [("roda", 120), ("roda", 120), ("roda", -120)]
