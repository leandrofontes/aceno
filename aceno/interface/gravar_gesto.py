from __future__ import annotations

import secrets
import time

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QLineEdit

from ..contratos import Acao, ConfigGesto, GestoProprio, Situacao
from ..textos import nome_gesto, t
from . import ponte
from .componentes import botao, rotulo
from .folha import Folha
from .palco import Palco

CONTAGEM_S = 3.0
GRAVACAO_S = 1.6


class GravarGesto(Folha):
    salvo = Signal(str)

    def __init__(self, pai, controle, relogio=time.perf_counter):
        super().__init__(pai, t("gravar.titulo"), 560)
        self.controle = controle
        self._relogio = relogio
        self._fase = "espera"
        self._inicio = 0.0
        self._amostras: list = []
        self._modelo = None
        self.conteudo.addWidget(rotulo(t("gravar.dica"), "apagado", quebra=True))
        self.palco = Palco(relogio=relogio)
        self.palco.setMinimumHeight(160)
        self.setMinimumHeight(560)
        self.palco.definir_legenda(t("modo.dica.sem_mao"))
        self.conteudo.addWidget(self.palco, 1)
        self.recado = rotulo("", "cobre", quebra=True)
        self.recado.hide()
        self.conteudo.addWidget(self.recado)
        self.nome = QLineEdit()
        self.nome.setMaxLength(60)
        self.nome.setPlaceholderText(t("gravar.exemplo"))
        self.nome.setAccessibleName(t("gravar.nome"))
        self.nome.hide()
        self.conteudo.addWidget(self.nome)
        self.gravar = botao(t("gravar.comecar"), self.comecar, "principal", "gravar")
        self.salvar = botao(t("geral.salvar"), self._salvar, "principal", "confere")
        self.salvar.hide()
        self.usar = botao("", self._usar, "principal", "confere")
        self.usar.hide()
        self._pronto = ""
        self.rodape(botao(t("geral.cancelar"), self.reject), self.gravar, self.salvar, self.usar)

        self._timer = QTimer(self, interval=33)
        self._timer.timeout.connect(self._passo)
        controle.entrar_simulacao(self)
        controle.estado_mudou.connect(self._receber)
        self.finished.connect(self._encerrar)

    def _encerrar(self) -> None:
        self._timer.stop()
        self.controle.estado_mudou.disconnect(self._receber)
        self.controle.sair_simulacao(self)

    def comecar(self) -> None:
        self._fase = "contagem"
        self._inicio = self._relogio()
        self._amostras.clear()
        self._modelo = None
        self.recado.hide()
        self.nome.hide()
        self.salvar.hide()
        self.usar.hide()
        self.gravar.setEnabled(False)
        self.palco.definir_legenda(t("gravar.prepare"))
        self._timer.start()

    def _receber(self, estado) -> None:
        self.palco.definir_estado(estado)
        if self._fase == "gravando" and estado.situacao is Situacao.ATIVO and estado.maos:
            mao = next((m for m in estado.maos if m.dominante), estado.maos[0])
            if not self._amostras or self._amostras[-1] is not mao:
                self._amostras.append(mao)

    def _passo(self) -> None:
        passou = self._relogio() - self._inicio
        if self._fase == "contagem":
            if passou >= CONTAGEM_S:
                self._fase = "gravando"
                self._inicio = self._relogio()
                self.palco.definir_sobreposicao("", 0.0)
                self.palco.definir_legenda(t("gravar.parada"))
            else:
                self.palco.definir_sobreposicao(str(int(CONTAGEM_S - passou) + 1), None)
        elif self._fase == "gravando":
            self.palco.definir_sobreposicao("", min(1.0, passou / GRAVACAO_S))
            if passou >= GRAVACAO_S:
                self._terminar()

    def _terminar(self) -> None:
        self._timer.stop()
        self._fase = "espera"
        self.palco.definir_sobreposicao("", None)
        self.palco.definir_legenda("")
        self.gravar.setEnabled(True)
        self.gravar.setText(t("gravar.de_novo"))
        try:
            self._modelo = ponte.criar_modelo(self._amostras)
        except ValueError as erro:
            self._dizer(t("gravar.instavel" if "instavel" in str(erro) else "gravar.sem_mao"))
            return
        self.palco.piscar()
        config = self.controle.config
        parecido = ponte.conflito(self._modelo, config)
        nome = nome_gesto(parecido, config.gestos_proprios) if parecido else ""
        if parecido in ponte.EXTRAS:
            self._pronto = parecido
            self._dizer(t("gravar.ja_existe", gesto=nome))
            self.usar.setText(t("gravar.usar", gesto=nome))
            self._oferecer(self.usar)
            return
        if parecido and not ponte.proprio_por_id(config, parecido):
            self._dizer(t("gravar.ocupada", gesto=nome))
            return
        if parecido:
            self._dizer(t("gravar.parecido", gesto=nome))
        else:
            self._dizer(t("gravar.pronto"))
        self.salvar.setText(t("gravar.salvar_mesmo" if parecido else "geral.salvar"))
        self._oferecer(self.salvar)
        self.nome.show()
        self.nome.setFocus()

    def _oferecer(self, botao_final) -> None:
        self.gravar.setProperty("tipo", "")
        self.gravar.style().polish(self.gravar)
        botao_final.show()
        botao_final.setFocus()

    def _usar(self) -> None:
        gesto = self._pronto
        self.controle.alterar(lambda c: ponte.ajustar_gesto(c, c.perfis[0].id, gesto, ligado=True))
        self.accept()
        self.salvo.emit(gesto)

    def _dizer(self, texto: str) -> None:
        self.recado.setText(texto)
        self.recado.show()

    def _salvar(self) -> None:
        if self._modelo is None:
            return
        usados = {g.id for g in self.controle.config.gestos_proprios}
        gesto = next(i for i in iter(lambda: "proprio_" + secrets.token_hex(4), None) if i not in usados)
        nome = self.nome.text().strip() or t("gravar.sem_nome", n=len(usados) + 1)
        modelo = self._modelo

        def mudar(config):
            config.gestos_proprios.append(GestoProprio(gesto, nome, modelo))
            config.perfis[0].gestos[gesto] = ConfigGesto(True, Acao(), 500, 50, 1000)

        self.controle.alterar(mudar)
        self.accept()
        self.salvo.emit(gesto)
