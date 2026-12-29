from __future__ import annotations

import logging
import queue
import threading
from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, Signal, Slot


class Tarefa(QObject):
    _acabou = Signal(bool, object)

    def __init__(self, funcao: Callable, ao_concluir: Optional[Callable], ao_falhar: Optional[Callable],
                 pai: QObject | None):
        super().__init__(pai)
        self._funcao, self._ao_concluir, self._ao_falhar = funcao, ao_concluir, ao_falhar
        self._acabou.connect(self._entregar, Qt.QueuedConnection)
        self.fio = threading.Thread(target=self._rodar, daemon=True)

    def _rodar(self) -> None:
        try:
            certo, resultado = True, self._funcao()
        except Exception as erro:
            certo, resultado = False, erro
        try:
            self._acabou.emit(certo, resultado)
        except RuntimeError:
            pass

    @Slot(bool, object)
    def _entregar(self, certo: bool, resultado) -> None:
        chamar = self._ao_concluir if certo else self._ao_falhar
        if chamar:
            chamar(resultado)


def em_segundo_plano(funcao: Callable, ao_concluir=None, ao_falhar=None, pai: QObject | None = None) -> Tarefa:
    tarefa = Tarefa(funcao, ao_concluir, ao_falhar, pai)
    tarefa.fio.start()
    return tarefa


class Fila:
    def __init__(self):
        self._itens: queue.Queue = queue.Queue()
        self._fio: threading.Thread | None = None

    def pedir(self, funcao: Callable) -> None:
        self._itens.put(funcao)
        if self._fio is None:
            self._fio = threading.Thread(target=self._rodar, daemon=True)
            self._fio.start()

    def _rodar(self) -> None:
        while True:
            funcao = self._itens.get()
            try:
                if funcao is None:
                    return
                funcao()
            except Exception:
                logging.getLogger(__name__).exception("pedido ao motor falhou")
            finally:
                self._itens.task_done()

    def esperar(self) -> None:
        self._itens.join()

    def encerrar(self, limite_s: float = 3.0) -> None:
        if self._fio:
            self._itens.put(None)
            self._fio.join(limite_s)
            self._fio = None
