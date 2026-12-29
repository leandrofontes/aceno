import copy
import subprocess
import sys
import threading
import time

import numpy as np
import pytest

from aceno.contratos import Acao, ConfigGesto, Modo, Situacao, TipoAcao
from aceno.motor import motor as modulo
from aceno.motor.armazenamento import config_padrao
from aceno.motor.motor import MSG_CAMERA, MSG_ERRO, Motor, maos_necessarias
from core.camera import CameraOpenError
from tests.motor.apoio import Ator
from tests.motor.test_acoes import SaidaFalsa, esperar


class Mundo:
    def __init__(self, *atores, fps=30):
        self.atores, self.fps = list(atores), fps
        self.inicio = None
        self.abre = True
        self.parada = False
        self.quebrar = False
        self.atraso_abrir = 0.0
        self.travada = None
        self.leitura_presa = None
        self.abertas = self.abriram = 0
        self.indices = []
        self.maos_pedidas = []
        self.formato = (90, 160, 3)

    def camera(self, indice):
        self.indices.append(indice)
        return _Camera(self)

    def rastreador(self, maos):
        self.maos_pedidas.append(maos)
        return _Rastreador(self)

    def filmar(self, *atores):
        self.atores, self.inicio = list(atores), time.perf_counter()

    @property
    def acabou(self):
        return self.inicio is not None and time.perf_counter() - self.inicio > max(
            a.duracao for a in self.atores)


class _Camera:
    def __init__(self, mundo):
        self.m = mundo
        self.aberta = False

    @property
    def is_stalled(self):
        return self.m.parada

    def open(self):
        time.sleep(self.m.atraso_abrir)
        if self.m.travada is not None:
            self.m.travada.wait(10)
        if not self.m.abre:
            raise CameraOpenError("ocupada")
        self.aberta = True
        self.m.abertas += 1
        self.m.abriram += 1

    def close(self):
        if self.aberta:
            self.aberta = False
            self.m.abertas -= 1

    def read_new(self, sequencia, timeout, mirror=True):
        time.sleep(1 / self.m.fps)
        if self.m.leitura_presa is not None:
            self.m.leitura_presa.wait(10)
        if self.m.parada:
            return None, sequencia
        return np.zeros(self.m.formato, np.uint8), sequencia + 1


class _Rastreador:
    def __init__(self, mundo):
        self.m = mundo
        self.fechado = False

    def process(self, _):
        if self.m.quebrar:
            raise RuntimeError("quebrou")
        if self.m.inicio is None:
            return []
        t = time.perf_counter() - self.m.inicio
        return [m for a in self.m.atores if (m := a.em(t, None))]

    def set_max_hands(self, n):
        self.m.maos_pedidas.append(n)

    def close(self):
        self.fechado = True


@pytest.fixture
def cena():
    motores = []

    def criar(config=None, programa="outro.exe", **mundo):
        m = Mundo(**mundo)
        saida = SaidaFalsa()
        motor = Motor(config or config_padrao(), nova_camera=m.camera, novo_rastreador=m.rastreador,
                      saida=saida, programa_ativo=lambda agora: m.programa)
        m.programa = programa
        motores.append(motor)
        return motor, m, saida

    yield criar
    for motor in motores:
        motor.parar()
    esperar(lambda: not any(t.name.startswith("Aceno") for t in threading.enumerate()))


def _ativo(motor):
    motor.iniciar()
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO, 5)


def _dois():
    return Ator().espera(0.5).ate(0.2, "dois").espera(0.3)


def test_iniciar_nao_bloqueia_e_parar_libera_a_camera(cena):
    motor, mundo, _ = cena()
    assert motor.estado().situacao is Situacao.PARADO
    mundo.atraso_abrir = 0.4
    antes = time.perf_counter()
    motor.iniciar()
    motor.iniciar()
    assert time.perf_counter() - antes < 0.1
    assert motor.estado().situacao is Situacao.INICIANDO
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO)
    assert mundo.indices == [0]
    motor.parar()
    assert motor.estado().situacao is Situacao.PARADO
    assert mundo.abertas == 0


def test_deslizar_vira_a_tecla_do_perfil_do_programa(cena):
    motor, mundo, saida = cena(programa="chrome.exe")
    _ativo(motor)
    mundo.filmar(_dois().ate(0.28, dx=2).espera(0.4))
    esperar(lambda: motor.estado().ultimo_disparo is not None, 4)
    d = motor.estado().ultimo_disparo
    assert (d.gesto, d.acao.valor, d.simulado, d.numero) == ("deslizar_direita", "alt+left", False, 1)
    esperar(lambda: len(saida.feito) == 4)
    estado = motor.estado()
    assert (estado.perfil, estado.programa, estado.modo) == ("navegador", "chrome.exe", Modo.TELA)
    assert len(estado.maos) == 1 and len(estado.maos[0].pontos) == 21
    assert estado.proporcao == pytest.approx(16 / 9)
    mundo.programa = "outro.exe"
    esperar(lambda: motor.estado().perfil == "geral")


def test_rolagem_chega_suave_e_punho_corta(cena):
    motor, mundo, saida = cena()
    _ativo(motor)
    mundo.filmar(_dois().ate(0.7, dy=-1.8).ate(0.12, "punho").espera(0.5))
    esperar(lambda: mundo.acabou, 4)
    partes = [v for nome, v in saida.feito if nome == "roda"]
    assert 400 < sum(partes) < 1000
    assert len(partes) > 15 and max(partes) <= 120
    assert motor.estado().modo is Modo.SEM_MAO or motor.estado().modo is Modo.PAUSA


def test_simular_reconhece_sem_tocar_em_nada(cena):
    import pyautogui

    motor, mundo, saida = cena()
    motor.simular(True)
    motor.fixar_perfil("navegador")
    _ativo(motor)
    mundo.filmar(Ator().espera(0.5).ate(0.12, "pinca").espera(0.1).ate(0.12, "aberta").espera(0.3)
                 .ate(0.2, "dois").espera(0.3).ate(0.28, dx=-2).espera(0.3))
    vistos = {}
    while not mundo.acabou:
        d = motor.estado().ultimo_disparo
        if d:
            vistos[d.numero] = (d.gesto, d.simulado, d.acao.valor)
        time.sleep(0.01)
    assert vistos == {1: ("clique", True, ""), 2: ("deslizar_esquerda", True, "alt+right")}
    assert saida.feito == []
    for nome in ("moveTo", "click", "mouseDown", "mouseUp"):
        assert not getattr(pyautogui, nome).called


@pytest.mark.parametrize("como", ["pausar", "parar", "camera", "mao", "simular", "erro"])
def test_o_botao_sempre_e_solto(cena, como):
    import pyautogui

    motor, mundo, _ = cena()
    _ativo(motor)
    mundo.filmar(Ator().espera(0.5).ate(0.12, "pinca").espera(0.9).ate(0.5, dx=1.5).espera(5))
    esperar(lambda: pyautogui.mouseDown.called, 4)
    assert not pyautogui.mouseUp.called
    if como == "pausar":
        motor.pausar(True)
    elif como == "parar":
        motor.parar()
    elif como == "camera":
        mundo.parada = True
    elif como == "mao":
        mundo.filmar(Ator().sumir(5))
    elif como == "simular":
        motor.simular(True)
    else:
        mundo.quebrar = True
    esperar(lambda: pyautogui.mouseUp.call_count == 1, 1)


def test_ctrl_do_zoom_e_solto_ao_pausar(cena):
    motor, mundo, saida = cena()
    _ativo(motor)
    a = Ator(x=0.62, tamanho=0.16).espera(0.4).ate(0.2, "dois").espera(0.3).ate(2.0, dx=2.5)
    b = Ator(x=0.38, tamanho=0.16, lado="esquerda").espera(0.4).ate(0.2, "dois").espera(0.3).ate(2.0, dx=-2.5)
    mundo.filmar(a, b)
    esperar(lambda: saida.presas == [0x11], 4)
    motor.pausar(True)
    assert saida.presas == []
    esperar(lambda: motor.estado().situacao is Situacao.PAUSADO)
    assert motor.estado().maos == ()
    motor.pausar(False)
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO)


def test_camera_ocupada_tenta_de_novo_e_troca_sem_esperar(cena):
    motor, mundo, _ = cena()
    mundo.abre = False
    motor.iniciar()
    esperar(lambda: motor.estado().situacao is Situacao.SEM_CAMERA)
    assert motor.estado().mensagem == MSG_CAMERA
    mundo.abre = True
    config = config_padrao()
    config.ajustes.camera = 3
    motor.aplicar(config)
    config.ajustes.camera = 9
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO, 1.0)
    assert mundo.indices[-1] == 3 and mundo.abertas == 1


def test_camera_removida_e_devolvida(cena):
    motor, mundo, _ = cena()
    _ativo(motor)
    mundo.parada = True
    esperar(lambda: motor.estado().situacao is Situacao.SEM_CAMERA)
    assert motor.estado().mensagem == MSG_CAMERA
    mundo.parada = False
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO)


def test_aplicar_com_o_motor_ligado(cena):
    motor, mundo, _ = cena()
    _ativo(motor)
    config = config_padrao()
    config.ajustes.camera, config.ajustes.sensibilidade_pinca = 1, 80
    for perfil in config.perfis:
        perfil.gestos["zoom"] = ConfigGesto(ligado=False)
    motor.aplicar(config)
    esperar(lambda: mundo.indices == [0, 1] and mundo.maos_pedidas[-1] == 1)
    assert mundo.maos_pedidas[0] == 2
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO and mundo.abertas == 1)
    config.perfis[1].gestos["zoom"] = ConfigGesto(ligado=True)
    assert maos_necessarias(config) == 2


def test_erro_repetido_vira_estado_de_erro_e_da_para_religar(cena):
    motor, mundo, _ = cena()
    _ativo(motor)
    mundo.quebrar = True
    esperar(lambda: motor.estado().situacao is Situacao.ERRO)
    assert motor.estado().mensagem == MSG_ERRO
    assert mundo.abertas == 0
    mundo.quebrar = False
    _ativo(motor)


def test_religar_logo_depois_de_parar(cena):
    motor, mundo, _ = cena()
    for _ in range(4):
        _ativo(motor)
        motor.parar()
        assert mundo.abertas == 0
    mundo.atraso_abrir = 0.3
    motor.iniciar()
    motor.parar()
    motor.iniciar()
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO)
    assert mundo.abertas == 1


def test_proporcao_acompanha_a_camera(cena):
    motor, mundo, _ = cena()
    mundo.formato = (120, 160, 3)
    _ativo(motor)
    esperar(lambda: motor.estado().proporcao == pytest.approx(4 / 3))


def test_gesto_sem_acao_so_publica(cena):
    config = config_padrao()
    config.perfis[0].gestos["deslizar_direita"].acao = Acao(TipoAcao.NENHUMA)
    motor, mundo, saida = cena(copy.deepcopy(config))
    _ativo(motor)
    mundo.filmar(_dois().ate(0.28, dx=2).espera(0.4))
    esperar(lambda: motor.estado().ultimo_disparo is not None, 4)
    time.sleep(0.1)
    assert saida.feito == []


@pytest.mark.parametrize("inverter", [False, True])
def test_inverter_rolagem_so_muda_a_rolagem(cena, inverter):
    config = config_padrao()
    config.ajustes.inverter_rolagem = inverter
    motor, mundo, saida = cena(config)
    _ativo(motor)
    mundo.filmar(_dois().ate(0.7, dy=-1.8).espera(0.3))
    esperar(lambda: mundo.acabou, 4)
    assert (saida.rodou < 0) is inverter and abs(saida.rodou) > 300


def test_inverter_rolagem_nao_muda_o_volume(cena):
    config = config_padrao()
    config.ajustes.inverter_rolagem = True
    config.perfis[0].gestos["rolar"].acao = Acao(TipoAcao.VOLUME)
    motor, mundo, saida = cena(config)
    saida.codigos = lambda teclas: list(teclas)
    _ativo(motor)
    mundo.filmar(_dois().ate(0.7, dy=-1.8).espera(0.3))
    esperar(lambda: mundo.acabou, 4)
    assert {nome for nome, _ in saida.feito} == {"volumeup"}


def test_programa_que_sumiu_publica_a_falha(cena):
    config = config_padrao()
    config.perfis[0].gestos["deslizar_direita"].acao = Acao(TipoAcao.ABRIR, "C:\\sumiu\\a.exe")
    motor, mundo, saida = cena(config)

    def sumiu(destino):
        raise FileNotFoundError(destino)
    saida.abrir = sumiu
    _ativo(motor)
    assert motor.estado().ultima_falha is None
    mundo.filmar(_dois().ate(0.28, dx=2).espera(0.4))
    esperar(lambda: motor.estado().ultima_falha is not None, 4)
    assert motor.estado().ultima_falha == motor.estado().ultimo_disparo
    motor.parar()
    assert motor.estado().ultima_falha.gesto == "deslizar_direita"


def test_camera_que_nunca_abre_vira_sem_camera(cena, monkeypatch):
    monkeypatch.setattr(modulo, "ABRIR_CAMERA", 0.4)
    motor, mundo, _ = cena()
    mundo.travada = threading.Event()
    motor.iniciar()
    time.sleep(0.2)
    assert motor.estado().situacao is Situacao.INICIANDO
    esperar(lambda: motor.estado().situacao is Situacao.SEM_CAMERA)
    antes = time.perf_counter()
    motor.parar()
    assert time.perf_counter() - antes < 0.5
    motor.iniciar()
    esperar(lambda: motor.estado().situacao is Situacao.SEM_CAMERA)
    assert mundo.indices == [0]
    mundo.travada.set()
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO)
    assert mundo.abertas == 1


def test_trocar_de_camera_com_a_outra_presa(cena):
    motor, mundo, _ = cena()
    presa = mundo.travada = threading.Event()
    motor.iniciar()
    esperar(lambda: mundo.indices == [0])
    mundo.travada = None
    config = config_padrao()
    config.ajustes.camera = 1
    motor.aplicar(config)
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO)
    presa.set()
    esperar(lambda: mundo.abriram == 2 and mundo.abertas == 1)


def test_parar_com_a_abertura_presa_fecha_a_camera_quando_ela_volta(cena):
    motor, mundo, _ = cena()
    presa = mundo.travada = threading.Event()
    motor.iniciar()
    esperar(lambda: mundo.indices == [0])
    motor.parar()
    assert motor.estado().situacao is Situacao.PARADO
    presa.set()
    esperar(lambda: mundo.abriram == 1 and mundo.abertas == 0)


def test_thread_antiga_presa_nao_deixa_o_motor_mudo(cena, monkeypatch):
    monkeypatch.setattr(modulo, "ABRIR_CAMERA", 0.3)
    monkeypatch.setattr(modulo, "PARAR_MAXIMO", 0.2)
    motor, mundo, _ = cena()
    _ativo(motor)
    mundo.leitura_presa = threading.Event()
    motor.parar()
    presa, mundo.leitura_presa = mundo.leitura_presa, None
    motor.iniciar()
    esperar(lambda: motor.estado().situacao is Situacao.ATIVO, 3)
    presa.set()


def test_motor_nao_importa_qt():
    codigo = ("import sys, pkgutil, importlib, aceno.motor as m\n"
              "[importlib.import_module('aceno.motor.' + x.name) for x in pkgutil.iter_modules(m.__path__)]\n"
              "print([n for n in sys.modules if n.startswith(('PySide6', 'mediapipe'))])")
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
    assert saida.stdout.strip() == "[]", saida.stderr


def test_zoom_com_teclas_no_visualizador_classico(cena):
    from aceno.motor.perfis import VISUALIZADOR_DE_FOTOS, perfil_do_programa, programa_hospedado
    exe = programa_hospedado("dllhost.exe", "Photo_Lightweight_Viewer")
    assert exe == VISUALIZADOR_DE_FOTOS == programa_hospedado("rundll32.exe", "Photo_Lightweight_Viewer")
    assert programa_hospedado("dllhost.exe", "OutraJanela") == "dllhost.exe"
    assert programa_hospedado("chrome.exe", "Photo_X") == "chrome.exe"
    config = config_padrao()
    perfil = next(p for p in config.perfis if p.id == perfil_do_programa(config, exe))
    assert perfil.gestos["zoom"].acao == Acao(TipoAcao.RODA)
    config.perfis[0].gestos["rolar"].acao = Acao(TipoAcao.TECLAS, "pageup, pagedown")
    motor, mundo, saida = cena(config)
    saida.codigos = lambda teclas: list(teclas)
    _ativo(motor)
    mundo.filmar(_dois().ate(0.7, dy=-1.8).espera(0.3))
    esperar(lambda: mundo.acabou, 4)
    assert {nome for nome, _ in saida.feito} == {"pageup"} and len(saida.feito) >= 4


def test_inverter_rolagem_nao_inverte_o_zoom(cena):
    config = config_padrao()
    config.ajustes.inverter_rolagem = True
    config.perfis[0].gestos["zoom"].acao = Acao(TipoAcao.RODA)
    motor, mundo, saida = cena(config)
    _ativo(motor)
    a = Ator("dois", 0.62, 0.5, tamanho=0.16).espera(0.6).ate(0.6, x=0.8).espera(0.3)
    b = Ator("dois", 0.38, 0.5, tamanho=0.16, lado="esquerda").espera(0.6).ate(0.6, x=0.2).espera(0.3)
    mundo.filmar(a, b)
    esperar(lambda: mundo.acabou, 4)
    assert saida.rodou >= 120 and saida.rodou % 120 == 0
