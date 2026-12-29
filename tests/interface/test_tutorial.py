from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from aceno.contratos import Situacao


def abrir(m):
    m.janela.resize(1360, 860)
    m.janela.abrir_tutorial()
    m.janela.show()
    m.app.processEvents()
    return m.janela.tutorial


def test_camera_so_liga_depois_do_primeiro_botao(novato):
    tutorial = abrir(novato)
    novato.assentar()
    assert novato.motor.estado().situacao is Situacao.PARADO and tutorial.privacidade.isVisible()
    tutorial.principal.click()
    novato.assentar()
    assert novato.motor.simulando and novato.motor.estado().situacao is not Situacao.PARADO


def test_praticar_ate_o_fim_deixa_ligado(novato):
    tutorial = abrir(novato)
    tutorial.proximo()
    novato.assentar()
    for passo, gesto in ((1, "mover"), (2, "clique"), (3, "rolar")):
        assert tutorial.passo == passo
        tutorial._seguir.setInterval(100000)
        for _ in range(4):
            novato.motor.ir_para(gesto, 0.4)
            if passo == 1:
                visitar_alvos(novato, tutorial)
            elif novato.passar(2.9 if gesto == "rolar" else 1.9, lambda: tutorial._completo):
                break
            if tutorial._completo:
                break
        assert tutorial._completo, passo
        tutorial.proximo()
    assert tutorial.passo == 4 and not tutorial.pular.isVisible()
    tutorial.principal.click()
    novato.assentar()
    assert novato.controle.ligado and not novato.motor.simulando
    assert novato.config.ajustes.tutorial_visto and novato.salvos
    assert not novato.janela.no_tutorial


def visitar_alvos(m, tutorial):
    from aceno.contratos import Estado, MaoLida, Modo
    from aceno.interface.demonstracao import maos
    from aceno.interface.tutorial import ALVOS
    base = maos("mover", 0.0)[0]
    dx = dy = 0.0
    for x, y in ALVOS:
        for _ in range(200):
            m.relogio.agora += 0.033
            mao = MaoLida(tuple((a + dx, b + dy, c) for a, b, c in base.pontos), base.lado, base.dedos, True)
            tutorial.receber(Estado(Situacao.ATIVO, modo=Modo.MOUSE, maos=(mao,), gesto="mover"))
            tutorial.palco.avancar()
            px, py = tutorial.palco.ponto_da_mao()
            if abs(px - x) < 0.05 and abs(py - y) < 0.05:
                break
            dx += (x - px) * 0.05
            dy += (y - py) * 0.05
        assert 0 <= base.pontos[9][0] + dx <= 1 and 0 <= base.pontos[9][1] + dy <= 1, "alvo fora do alcance"
        tutorial.receber(Estado(Situacao.ATIVO, modo=Modo.MOUSE, maos=(mao,), gesto="mover"))


def test_pular_nao_deixa_a_camera_ligada(novato):
    tutorial = abrir(novato)
    tutorial.proximo()
    QTest.mouseClick(tutorial.pular, Qt.LeftButton)
    novato.assentar()
    assert novato.motor.estado().situacao is Situacao.PARADO and not novato.motor.simulando
    assert novato.config.ajustes.tutorial_visto


def test_esc_sai(novato):
    abrir(novato)
    QTest.keyClick(novato.janela, Qt.Key_Escape)
    assert not novato.janela.no_tutorial


def test_fechar_a_janela_no_meio_solta_a_simulacao(novato):
    tutorial = abrir(novato)
    tutorial.proximo()
    novato.janela.close()
    novato.assentar()
    assert not novato.motor.simulando and not novato.janela.isVisible()


def test_rever_com_a_camera_ligada_volta_a_agir(mundo):
    mundo.ligar()
    mundo.mostrar("ajustes")
    tutorial = abrir(mundo)
    tutorial.proximo()
    tutorial.sair()
    mundo.assentar()
    assert mundo.motor.estado().situacao is Situacao.ATIVO and not mundo.motor.simulando
