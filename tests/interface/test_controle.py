import threading
import time

from aceno.contratos import Situacao
from aceno.interface import ponte
from aceno.interface.controle import Controle
from aceno.interface.trabalho import Fila, em_segundo_plano


def test_mudanca_grava_e_aplica_na_hora(mundo):
    mundo.controle.ajustar(mao_dominante="esquerda")
    assert len(mundo.salvos) == 1
    assert mundo.motor._config.ajustes.mao_dominante == "esquerda"


def test_deslizante_junta_as_gravacoes(mundo):
    for v in range(20, 60, 5):
        mundo.controle.ajustar(True, suavidade=v)
    assert mundo.salvos == []
    mundo.esperar(lambda: mundo.salvos)
    assert len(mundo.salvos) == 1
    assert mundo.motor._config.ajustes.suavidade == 55


def test_fechar_grava_o_que_estava_esperando(mundo):
    mundo.controle.ajustar(True, suavidade=77)
    mundo.controle.encerrar()
    assert mundo.salvos[-1].ajustes.suavidade == 77


def test_falha_ao_salvar_avisa_e_nao_derruba(mundo):
    def falha(_config):
        raise PermissionError
    mundo.controle._salvar = falha
    mundo.controle.ajustar(suavidade=10)
    assert mundo.avisos


def test_simulacao_liga_a_camera_e_devolve_como_estava(mundo):
    c, dono = mundo.controle, object()
    c.entrar_simulacao(dono, "navegador")
    mundo.assentar()
    assert mundo.motor.simulando and mundo.motor.perfil_fixo == "navegador"
    assert mundo.motor.estado().situacao is not Situacao.PARADO
    c.sair_simulacao(dono)
    mundo.assentar()
    assert not mundo.motor.simulando and mundo.motor.perfil_fixo is None
    assert mundo.motor.estado().situacao is Situacao.PARADO and not c.ligado


def test_simulacao_devolve_a_pausa(mundo):
    mundo.ligar()
    mundo.controle.pausar(True)
    mundo.controle.entrar_simulacao("a")
    mundo.assentar()
    assert mundo.motor.estado().situacao is Situacao.ATIVO
    mundo.controle.sair_simulacao("a")
    mundo.assentar()
    assert mundo.motor.estado().situacao is Situacao.PAUSADO and mundo.controle.pausado


def test_dois_donos_de_simulacao(mundo):
    mundo.ligar()
    c = mundo.controle
    c.entrar_simulacao("a")
    c.entrar_simulacao("b")
    c.sair_simulacao("a")
    mundo.assentar()
    assert mundo.motor.simulando
    c.sair_simulacao("b")
    mundo.assentar()
    assert not mundo.motor.simulando and mundo.motor.estado().situacao is Situacao.ATIVO


def test_so_volta_a_agir_depois_de_pausar(mundo):
    ordem = []
    mundo.ligar()
    mundo.controle.pausar(True)
    mundo.controle.entrar_simulacao("a")
    mundo.assentar()
    mundo.motor.pausar = lambda sim: ordem.append(("pausar", sim))
    mundo.motor.simular = lambda sim: ordem.append(("simular", sim))
    mundo.controle.sair_simulacao("a")
    mundo.assentar()
    assert ordem == [("pausar", True), ("simular", False)]


def test_disparo_antigo_nao_e_anunciado(app, mundo):
    mundo.ligar()
    mundo.cena("joia", 1.2)
    vistos = []
    novo = Controle(mundo.config, mundo.motor, lambda c: None)
    novo.disparou.connect(vistos.append)
    novo.consultar()
    assert vistos == []


def test_botao_principal_liga_pausa_e_retoma(mundo):
    c = mundo.controle
    c.alternar()
    assert c.ligado and not c.pausado
    c.alternar()
    assert c.pausado
    c.alternar()
    assert c.ligado and not c.pausado


def test_motor_lento_nao_trava_a_interface(mundo):
    solta = threading.Event()
    mundo.motor.iniciar = lambda: solta.wait(5)
    antes = time.monotonic()
    mundo.controle.ligar()
    mundo.controle.consultar()
    assert time.monotonic() - antes < 0.5
    solta.set()


def test_pedido_que_falha_nao_trava_os_proximos():
    fila, feitos = Fila(), []
    fila.pedir(lambda: 1 / 0)
    fila.pedir(lambda: feitos.append(1))
    fila.esperar()
    fila.encerrar()
    assert feitos == [1]


def test_tarefa_entrega_erro_na_thread_da_interface(mundo):
    recebidos = []
    em_segundo_plano(lambda: 1 / 0, None, lambda e: recebidos.append((type(e), threading.current_thread())), mundo.janela)
    mundo.esperar(lambda: recebidos)
    assert recebidos == [(ZeroDivisionError, threading.main_thread())]


def test_heranca_do_geral():
    config = ponte.config_padrao()
    assert ponte.personalizados(config, "fotos", "deslizar_direita") == set()
    ponte.ajustar_gesto(config, "fotos", "deslizar_direita", sensibilidade=80)
    assert ponte.personalizados(config, "fotos", "deslizar_direita") == {"sensibilidade"}
    ponte.ajustar_gesto(config, "geral", "deslizar_direita", intervalo_ms=1500)
    r = ponte.resolver(config, "fotos", "deslizar_direita")
    assert (r.sensibilidade, r.intervalo_ms) == (80, 1500)
    ponte.voltar_ao_geral(config, "fotos", "deslizar_direita")
    assert ponte.personalizados(config, "fotos", "deslizar_direita") == set()
    ponte.voltar_ao_geral(config, "geral", "deslizar_direita")
    assert "deslizar_direita" in config.perfis[0].gestos


def test_motor_de_verdade_e_criado_sem_ligar_a_camera(app):
    motor = ponte.criar_motor(ponte.config_padrao())
    assert motor.estado().situacao is Situacao.PARADO
    for metodo in ("iniciar", "parar", "pausar", "simular", "fixar_perfil", "aplicar", "estado"):
        assert callable(getattr(motor, metodo))
