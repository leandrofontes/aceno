import json
import os
import threading
from dataclasses import replace

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from aceno.contratos import Acao, Disparo, Estado, MaoLida, Modo, Situacao, TipoAcao
from aceno.interface import atualizador, ponte
from aceno.interface.aplicativo import Aplicativo
from aceno.interface.controle import RITMO_VISIVEL, Controle
from aceno.interface.demonstracao import maos
from aceno.interface.indicador import Indicador
from aceno.interface.motor_falso import MotorFalso
from aceno.interface.palco import Palco
from aceno.textos import t


def mao_em(x, y, ancora=None, gesto="mover"):
    m = maos(gesto, 0.0)[0]
    dx, dy = x - m.pontos[9][0], y - m.pontos[9][1]
    return MaoLida(tuple((a + dx, b + dy, c) for a, b, c in m.pontos), m.lado, m.dedos, True, ancora)


def ativo(mao, **campos):
    return Estado(Situacao.ATIVO, maos=(mao,), **{"modo": Modo.MOUSE, **campos})


def textos_de(widget):
    return " ".join(r.text() for r in widget.findChildren(QLabel))


def test_motor_de_demonstracao_publica_a_ancora(mundo):
    mundo.ligar()
    mundo.cena("mover", 1.0)
    assert mundo.motor.estado().maos[0].ancora is not None
    mundo.cena("rolar", 1.0)
    assert mundo.motor.estado().maos[0].ancora is None, "como no motor de verdade, só há âncora no modo Mouse"


def test_calibracao_mede_a_ancora(mundo):
    tela = mundo.mostrar("calibracao")
    tela.principal.click()
    tela.receber(ativo(mao_em(0.5, 0.4, (0.5, 0.55))))
    assert tuple(tela._pontos[-1][:2]) == (0.5, 0.55)
    assert tuple(tela.mapa._rastro[-1]) == (0.5, 0.55)


def test_calibracao_nao_mistura_dois_pontos_da_mao(mundo):
    tela = mundo.mostrar("calibracao")
    tela.principal.click()
    tela.receber(ativo(mao_em(0.5, 0.1)))
    tela.receber(ativo(mao_em(0.5, 0.4, (0.5, 0.55))))
    tela.receber(ativo(mao_em(0.5, 0.1), modo=Modo.TELA))
    assert [tuple(p[:2]) for p in tela._pontos] == [(0.5, 0.55)]
    assert tela.mapa.legenda == t("calibracao.area.abra")


def test_alvos_do_tutorial_seguem_a_ancora(app):
    def ponto(ancora):
        p = Palco()
        p.resize(500, 500)
        p.definir_estado(ativo(mao_em(0.5, 0.5, ancora)))
        p.assentar()
        return p.ponto_da_mao()
    base, mais_baixo = ponto(None), ponto((0.5, 0.6))
    assert mais_baixo[1] > base[1] + 0.1 and mais_baixo[0] == pytest.approx(base[0], abs=0.02)


@pytest.mark.parametrize("inverter", [False, True])
def test_tutorial_rola_no_mesmo_sentido_do_motor(novato, inverter):
    novato.config.ajustes.inverter_rolagem = inverter
    novato.mostrar()
    novato.janela.abrir_tutorial()
    tutorial = novato.janela.tutorial
    tutorial.ir(3)
    tutorial.pagina.posicao = 0.5
    for y in (0.60, 0.55):
        tutorial.receber(ativo(mao_em(0.5, y, gesto="rolar"), modo=Modo.TELA, gesto="rolar"))
    assert (tutorial.pagina.posicao < 0.5) is not inverter, "mão para cima sobe a barra"


def test_ajuste_de_inverter_a_rolagem(mundo):
    tela = mundo.mostrar("ajustes")
    tela.inverter.chave.click()
    assert mundo.config.ajustes.inverter_rolagem and mundo.salvos[-1].ajustes.inverter_rolagem


@pytest.fixture
def programa(app):
    from tests.interface.conftest import InicioFalso
    config = ponte.config_padrao()
    config.ajustes.tutorial_visto, config.ajustes.procurar_atualizacao = True, False
    feitos = []

    def fazer(**opcoes):
        p = Aplicativo(app, config=config, motor=MotorFalso(config), salvar=lambda c: None,
                       listar_cameras=lambda: [], inicio_windows=InicioFalso(), abrir_pagina=lambda _u: None, **opcoes)
        feitos.append(p)
        return p
    yield fazer
    for p in feitos:
        p.encerrar()
    app.setQuitOnLastWindowClosed(True)


def test_reabrir_que_falha_mostra_o_erro_e_fecha(programa, monkeypatch):
    p, saidas = programa(), []

    def recusado(_programa):
        raise OSError(225, "bloqueado")
    monkeypatch.setattr(atualizador, "abrir_programa", recusado)
    monkeypatch.setattr(p, "_fechar_tudo", lambda: saidas.append(1))
    p.reabrir("Aceno.exe")
    QApplication.processEvents()
    assert p.janela.isVisible() and not saidas, "o erro aparece antes de sumir tudo"
    folha = next(w for w in QApplication.topLevelWidgets() if w.isVisible() and w is not p.janela and w.isModal())
    assert t("atualizar.nao_abriu") in textos_de(folha)
    folha.reject()
    assert saidas and p._saindo, "fechar o recado fecha o programa: nunca fica um processo escondido"


def test_reabrir_libera_a_trava_antes_e_fecha_depois(programa, monkeypatch):
    ordem = []
    p = programa(liberar_instancia=lambda: ordem.append("trava"))
    monkeypatch.setattr(atualizador, "abrir_programa", lambda _p: ordem.append("abrir"))
    monkeypatch.setattr(p, "_fechar_tudo", lambda: ordem.append("fechar"))
    p.reabrir("Aceno.exe")
    assert ordem == ["trava", "abrir", "fechar"] and p._saindo


def _troca_que_falha(monkeypatch, vezes):
    real, chamadas = os.replace, []

    def trocar(de, para):
        chamadas.append((de, para))
        if 2 <= len(chamadas) < 2 + vezes:
            raise PermissionError
        real(de, para)
    monkeypatch.setattr(atualizador.os, "replace", trocar)
    monkeypatch.setattr(atualizador, "baixar", lambda _v, destino, _p: destino.write_bytes(b"novo"))
    monkeypatch.setattr(atualizador, "ESPERA_S", 0.001)


def test_troca_insiste_ate_ter_um_programa_no_lugar(tmp_path, monkeypatch):
    exe = tmp_path / "Aceno.exe"
    exe.write_bytes(b"velho")
    _troca_que_falha(monkeypatch, 6)
    try:
        atualizador.baixar_e_instalar(None, None, exe)
    except atualizador.SemAtualizacao:
        pass
    assert exe.read_bytes() in (b"velho", b"novo")


def test_troca_e_volta_falhando_guardam_o_download(tmp_path, monkeypatch):
    exe = tmp_path / "Aceno.exe"
    exe.write_bytes(b"velho")
    _troca_que_falha(monkeypatch, 10 ** 6)
    with pytest.raises(atualizador.SemAtualizacao) as erro:
        atualizador.baixar_e_instalar(None, None, exe)
    assert erro.value.args == ("atualizar.troca_incompleta",)
    assert (tmp_path / "Aceno.exe.novo").read_bytes() == b"novo"
    assert (tmp_path / "Aceno.exe.antigo").read_bytes() == b"velho"
    atualizador.limpar_sobras(exe)
    assert (tmp_path / "Aceno.exe.antigo").exists(), "sem o programa no lugar, a cópia antiga é a única que abre"


def test_indicador_marca_o_que_foi_so_teste(mundo):
    indicador = Indicador(mundo.controle, mundo.relogio)
    acao = Acao(TipoAcao.ATALHO, "win+l")
    for simulado in (True, False):
        indicador.registrar(Disparo(5, "deslizar_direita", acao, 0.0, simulado))
        cara, _ = indicador._decidir(ativo(mao_em(0.5, 0.5)), mundo.relogio())
        assert (t("inicio.simulado").lower() in cara[3].lower()) is simulado
    indicador.hide()


def test_historico_marca_o_que_foi_so_teste(mundo):
    tela = mundo.mostrar("inicio")
    tela.registrar(Disparo(5, "deslizar_direita", Acao(TipoAcao.ATALHO, "win+l"), 0.0, True))
    assert t("inicio.simulado") in [p for r in tela.findChildren(QLabel) for p in r.text().split(", ")]


def test_erro_interno_nao_culpa_a_camera():
    for chave in ("inicio.titulo.erro", "inicio.dica.erro", "situacao.erro"):
        assert "câmera" not in t(chave).lower()


def test_falha_da_acao_avisa_uma_vez(mundo):
    mundo.mostrar("inicio")
    mundo.ligar()
    falha = Disparo(9, "joia", Acao(TipoAcao.ABRIR, "C:\\sumiu\\jogo.exe"), 0.0)
    real = mundo.motor.estado
    mundo.motor.estado = lambda: replace(real(), ultima_falha=falha)
    mundo.avisos.clear()
    mundo.controle.consultar()
    mundo.controle.consultar()
    assert mundo.avisos == ["Não consegui abrir jogo. Confira a ação deste gesto."]


def test_falha_antiga_nao_e_anunciada(mundo):
    falha = Disparo(9, "joia", Acao(TipoAcao.ABRIR, "C:\\sumiu\\jogo.exe"), 0.0)
    mundo.motor.estado = lambda: Estado(ultima_falha=falha)
    novo, vistos = Controle(mundo.config, mundo.motor, lambda c: None), []
    novo.falhou.connect(vistos.append)
    novo.consultar()
    assert vistos == []


def test_sair_e_entrar_em_teste_respeita_a_ordem(mundo):
    mundo.ligar()
    c, pedidos, porta = mundo.controle, [], threading.Event()
    mundo.motor.simular = pedidos.append
    c._fila.pedir(lambda: porta.wait(5))
    c.entrar_simulacao("a")
    c.sair_simulacao("a")
    c.entrar_simulacao("a")
    porta.set()
    c._fila.esperar()
    assert pedidos == [True, False, True]


def test_falha_ao_salvar_tenta_de_novo(mundo):
    presos = [1, 1]

    def salvar(config):
        if presos:
            presos.pop()
            raise PermissionError
        mundo.salvos.append(config)
    mundo.controle._salvar = salvar
    mundo.controle.ajustar(suavidade=10)
    assert len(mundo.avisos) == 1
    mundo.controle.gravar_ja()
    mundo.controle.gravar_ja()
    assert mundo.salvos and len(mundo.avisos) == 1, "avisa uma vez só enquanto o arquivo está preso"


def arquivo_de_perfil(pasta, n, usados, acao=None):
    ids = ["proprio_%08x" % i for i in range(n)]
    gestos = {i: {"ligado": True} for i in ids[:usados]}
    if acao:
        gestos["joia"] = {"ligado": True, "acao": acao}
    caminho = pasta / "perfil.json"
    caminho.write_text(json.dumps({
        "formato": "aceno-perfil", "versao": 1, "perfil": {"id": "x", "nome": "Vindo de fora", "gestos": gestos},
        "gestos_proprios": [{"id": i, "nome": f"g{i}", "modelo": [[0.1] * 40]} for i in ids]}), "utf-8")
    return str(caminho)


def retrato(config):
    return repr(config)


def test_importacao_com_erro_no_meio_nao_muda_nada(mundo, tmp_path, monkeypatch):
    tela = mundo.mostrar("perfis")
    antes = retrato(mundo.config)

    def quebra(*_a):
        raise KeyError("no meio")
    monkeypatch.setattr(ponte, "resolver", quebra)
    monkeypatch.setattr(tela, "atualizar", lambda: None)
    tela.importar_de(arquivo_de_perfil(tmp_path, 2, 2))
    assert retrato(mundo.config) == antes and mundo.salvos == [] and len(mundo.avisos) == 1


def test_importar_gesto_que_o_perfil_nao_usa(mundo, tmp_path):
    tela = mundo.mostrar("perfis")
    tela.importar_de(arquivo_de_perfil(tmp_path, 2, 1))
    assert mundo.config.perfis[-1].nome == "Vindo de fora" and mundo.avisos


def test_importar_alem_do_limite_explica(mundo, tmp_path):
    tela = mundo.mostrar("perfis")
    arquivo = arquivo_de_perfil(tmp_path, 60, 60)
    tela.importar_de(arquivo)
    antes = retrato(mundo.config)
    tela.importar_de(arquivo)
    assert retrato(mundo.config) == antes
    assert "100" in mundo.avisos[-1]


def test_gravar_alem_do_limite_explica(mundo, monkeypatch):
    monkeypatch.setattr(ponte, "MAX_GESTOS_PROPRIOS", 0)
    tela = mundo.mostrar("gestos")
    tela.gravar.click()
    assert mundo.folha() is None and mundo.avisos


def test_perfis_tem_limite(mundo, monkeypatch):
    tela = mundo.mostrar("perfis")
    monkeypatch.setattr(ponte, "MAX_PERFIS", len(mundo.config.perfis))
    antes = len(mundo.config.perfis)
    tela.novo.click()
    assert len(mundo.config.perfis) == antes and mundo.avisos


@pytest.mark.parametrize("tipo, valor, espera", [
    ("sequencia", "win+r, c, m, d, enter", ("Executar", "digita “cmd”", "Enter")),
    ("atalho", "win+r", ("Executar",)),
    ("abrir", "https://exemplo.com/a", ("site", "https://exemplo.com/a")),
])
def test_confirmacao_diz_o_que_cada_acao_faz(mundo, tmp_path, tipo, valor, espera):
    tela = mundo.mostrar("perfis")
    folha = tela.importar_de(arquivo_de_perfil(tmp_path, 0, 0, {"tipo": tipo, "valor": valor}))
    assert folha is not None
    for trecho in espera:
        assert trecho in textos_de(folha)
    folha.reject()


def test_principal_liga_o_registro_antes_do_motor(app, monkeypatch):
    import main
    import PySide6.QtWidgets
    from aceno.interface import aplicativo, instancia, tema
    from aceno.motor import registro
    ordem = []

    class AppFalso:
        setApplicationName = setApplicationVersion = lambda self, _v: None
        exec = lambda self: 0

    class InstanciaFalsa:
        primeira = True
        ao_ser_chamada = lambda self, _f: None
        liberar = lambda self: None

    class ProgramaFalso:
        abrir = encerrar = lambda self: None

        def __init__(self, *_a, **_k):
            ordem.append("programa")
    monkeypatch.setattr(PySide6.QtWidgets, "QApplication", lambda _a: AppFalso())
    monkeypatch.setattr(main, "_identificar_na_barra_de_tarefas", lambda: None)
    monkeypatch.setattr(instancia, "Instancia", lambda *_a: InstanciaFalsa())
    monkeypatch.setattr(tema, "aplicar", lambda _a: None)
    monkeypatch.setattr(aplicativo, "Aplicativo", ProgramaFalso)
    monkeypatch.setattr(registro, "configurar", lambda: ordem.append("registro"))
    assert main.principal(["main.py"]) == 0
    assert ordem == ["registro", "programa"]
    ordem.clear()
    main.principal(["main.py", "--demo"])
    assert ordem == ["programa"], "a demonstração não grava nada"


def test_botao_abre_a_pasta_do_registro(mundo):
    tela = mundo.mostrar("ajustes")
    abertas = []
    tela._abrir_pasta = abertas.append
    tela.registro.click()
    assert len(abertas) == 1 and str(abertas[0]).endswith("Aceno")

    def recusa(_pasta):
        raise OSError
    tela._abrir_pasta = recusa
    tela.registro.click()
    assert mundo.avisos


class Contador(Palco):
    def __init__(self, relogio):
        super().__init__(relogio=relogio)
        self.pedidos = 0

    def update(self, *_a):
        self.pedidos += 1


def test_mao_parada_nao_e_pintada_de_novo(app):
    agora = [10.0]
    p = Contador(lambda: agora[0])
    p.definir_estado(ativo(mao_em(0.5, 0.5), gesto="mover"))

    def andar(n):
        for _ in range(n):
            agora[0] += 0.033
            p.avancar()
    andar(60)
    p.pedidos = 0
    andar(30)
    assert p.pedidos == 0
    p.definir_estado(ativo(mao_em(0.6, 0.5), gesto="mover"))
    andar(3)
    assert p.pedidos == 3
    p.piscar()
    andar(3)
    assert p.pedidos == 6


def test_ritmo_cai_com_a_camera_desligada_mesmo_com_a_mao_3d(programa, monkeypatch):
    p = programa()
    p.tem_bandeja = True
    monkeypatch.setattr(p.mao_3d, "definir_ligada", lambda _s: None)
    monkeypatch.setattr(p.mao_3d, "atualizar", lambda _e: None)
    p.controle.ajustar(mao_3d=True)
    p.janela.close()
    p.controle.ligar()
    p.ajustar_ritmo()
    assert p.controle._relogio.interval() == RITMO_VISIVEL
    p.controle.desligar()
    p.ajustar_ritmo()
    assert p.controle._relogio.interval() > RITMO_VISIVEL
    p.abrir()
    p.ajustar_ritmo()
    assert p.controle._relogio.interval() > RITMO_VISIVEL, "nem a janela aberta precisa de pressa sem câmera"
