from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request

import pytest

if "--gpu" not in sys.argv:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QDialog


@pytest.fixture(scope="session")
def app():
    programa = QApplication.instance() or QApplication([])
    from aceno.interface import tema
    tema.aplicar(programa)
    return programa


@pytest.fixture(autouse=True)
def _nada_de_verdade(app, monkeypatch):
    erros = []
    monkeypatch.setattr(sys, "excepthook", lambda tipo, erro, rastro: erros.append(erro))
    monkeypatch.setattr(threading, "excepthook", lambda a: erros.append(a.exc_value))

    def sem_rede(*_a, **_k):
        raise AssertionError("teste tentou usar a rede")

    def sem_registro(*_a, **_k):
        raise AssertionError("teste tentou mexer no registro")

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", sem_rede)
    import winreg
    for nome in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx", "SetValueEx", "DeleteValue"):
        monkeypatch.setattr(winreg, nome, sem_registro)
    yield
    for janela in app.topLevelWidgets():
        janela.hide()
        janela.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    if erros:
        raise erros[0]


class Relogio:
    def __init__(self):
        self.agora = time.perf_counter() + 1.0

    def __call__(self) -> float:
        return self.agora


class InicioFalso:
    def __init__(self):
        self.valor, self.recusa, self.escritas = False, False, []

    def ligado(self) -> bool:
        return self.valor

    def definir(self, sim: bool) -> None:
        if self.recusa:
            raise OSError("recusado")
        self.escritas.append(sim)
        self.valor = sim


class Mundo:
    def __init__(self, app, *, tutorial_visto=True):
        from aceno.interface import ponte
        from aceno.interface.controle import Controle
        from aceno.interface.janela import Janela
        from aceno.interface.motor_falso import MotorFalso
        self.app, self.relogio = app, Relogio()
        self.config = ponte.config_padrao()
        self.config.ajustes.tutorial_visto = tutorial_visto
        self.motor = MotorFalso(self.config, self.relogio)
        self.salvos, self.paginas, self.avisos = [], [], []
        self.controle = Controle(self.config, self.motor, self.salvos.append)
        self.inicio_windows = InicioFalso()
        self.versao = None
        self.janela = Janela(self.controle, abrir_pagina=self.paginas.append,
                             listar_cameras=lambda: [(0, "Webcam"), (1, "Outra câmera")],
                             inicio_windows=self.inicio_windows, consultar=self._consultar)
        j = self.janela
        for dono in (j.inicio, j.calibracao, *(x.palco for x in (j.inicio, j.gestos, j.calibracao, j.tutorial))):
            dono._relogio = self.relogio
        avisar = j.avisar
        j.avisar = lambda texto, *a, **k: (self.avisos.append(texto), avisar(texto, *a, **k))

    def _consultar(self):
        if isinstance(self.versao, Exception):
            raise self.versao
        return self.versao

    def mostrar(self, tela="inicio", largura=1360, altura=860):
        self.janela.resize(largura, altura)
        self.janela.show()
        self.janela.ir_para(tela)
        self.app.processEvents()
        return getattr(self.janela, tela)

    def ligar(self):
        self.controle.ligar()
        self.assentar()
        self.passar(1.0)

    def assentar(self):
        self.controle._fila.esperar()
        self.app.processEvents()

    def passar(self, segundos: float, ate=None):
        fim = self.relogio.agora + segundos
        while self.relogio.agora < fim:
            self.relogio.agora += 0.033
            self.controle.consultar()
            palco = self.janela.tutorial.palco if self.janela.no_tutorial else \
                getattr(self.janela.pilha.currentWidget(), "palco", None)
            if palco:
                palco.avancar()
            self.app.processEvents()
            if ate and ate():
                return True
        return False

    def cena(self, gesto: str, instante: float, antes: float = 0.4):
        self.motor.ir_para(gesto, max(0.0, instante - antes))
        self.passar(min(antes, instante))

    def folha(self):
        self.app.processEvents()
        abertas = [w for w in self.app.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()]
        return abertas[-1] if abertas else None

    def esperar(self, condicao, limite=5.0):
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            self.app.processEvents()
            if condicao():
                return
            time.sleep(0.005)
        raise AssertionError("não aconteceu a tempo")


@pytest.fixture
def mundo(app):
    m = Mundo(app)
    yield m
    m.assentar()
    m.controle.encerrar()


@pytest.fixture
def novato(app):
    m = Mundo(app, tutorial_visto=False)
    yield m
    m.assentar()
    m.controle.encerrar()
