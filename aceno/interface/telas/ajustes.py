from __future__ import annotations

import os
import webbrowser

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QLabel, QWidget

from ... import APOIO, NOME, REPOSITORIO, VERSAO
from ...textos import slogan, t
from .. import atualizador, icones, inicializacao, ponte
from ..caminhos import CONGELADO
from ..componentes import (Escolha, LinhaDeslizante, LinhaInterruptor, Rolagem, botao, botao_icone, coluna, divisoria,
                           linha, painel, rotulo)
from ..folha import confirmar
from ..tema import COBRE
from ..trabalho import em_segundo_plano
from .base import Tela

POSICOES = ("superior_esquerdo", "superior_direito", "inferior_esquerdo", "inferior_direito")


def porcento(valor: int) -> str:
    return t("geral.porcento", valor=valor)


class Ajustes(Tela):
    nova_versao = Signal(object)
    reabrir = Signal(object)
    _baixou = Signal(int)

    def __init__(self, controle, janela, *, listar_cameras=ponte.listar_cameras, inicio_windows=inicializacao,
                 consultar=atualizador.consultar, abrir_pagina=webbrowser.open,
                 abrir_pasta=os.startfile):
        super().__init__(controle, janela)
        self._listar_cameras, self._inicio, self._consultar = listar_cameras, inicio_windows, consultar
        self._abrir_pagina, self._abrir_pasta = abrir_pagina, abrir_pasta
        self._tarefas: list = []
        self._versao = None
        self._cameras: list[tuple[int, str]] | None = None

        self.centro.addLayout(self.cabecalho(t("ajustes.titulo"), t("ajustes.dica")))
        self.centro.addSpacing(6)
        dentro = QWidget()
        self._grade = QGridLayout(dentro)
        self._grade.setContentsMargins(0, 0, 8, 12)
        self._grade.setSpacing(14)
        self._cartoes = [self._cartao_camera(), self._cartao_cursor(), self._cartao_tela(), self._cartao_inicio()]
        self.centro.addWidget(Rolagem(dentro), 1)
        self._colunas = 0
        self._distribuir(2)
        self._baixou.connect(self._mostrar_progresso, Qt.QueuedConnection)
        self._montar_lateral()

    @staticmethod
    def _cartao(titulo: str):
        moldura = painel("cartao")
        c = coluna(14, (18, 16, 18, 18))
        moldura.setLayout(c)
        c.addWidget(rotulo(titulo, "subtitulo"))
        return moldura, c

    def _cartao_camera(self):
        moldura, c = self._cartao(t("ajustes.camera"))
        c.addWidget(rotulo(t("ajustes.qual_camera"), "rotulo"))
        self.camera = Escolha(nome=t("ajustes.qual_camera"))
        self.camera.currentIndexChanged.connect(
            lambda _: self.camera.currentData() is not None and self.controle.ajustar(camera=self.camera.currentData()))
        h = linha(self.camera, botao_icone("atualizar", t("ajustes.procurar_cameras"), self.procurar_cameras), espaco=4)
        h.setStretch(0, 1)
        c.addLayout(h)
        c.addWidget(rotulo(t("ajustes.mao"), "rotulo"))
        self._mao = QButtonGroup(self)
        h = linha(espaco=8)
        for lado in ("esquerda", "direita"):
            b = botao(t(f"ajustes.{lado}"), lambda v=lado: self.controle.ajustar(mao_dominante=v), "tecla")
            b.setCheckable(True)
            b.setProperty("lado", lado)
            b.setAccessibleDescription(t("ajustes.mao"))
            self._mao.addButton(b)
            h.addWidget(b, 1)
        c.addLayout(h)
        c.addSpacing(4)
        c.addWidget(botao(t("ajustes.calibrar"), lambda: self.janela.ir_para("calibracao"), "", "calibracao"))
        c.addStretch(1)
        return moldura

    def _cartao_cursor(self):
        moldura, c = self._cartao(t("ajustes.cursor"))
        self.velocidade = LinhaDeslizante(t("ajustes.velocidade"), 0, 100, 5, 50, porcento,
                                          (t("ajustes.devagar"), t("ajustes.rapido")))
        self.suavidade = LinhaDeslizante(t("ajustes.suavidade"), 0, 100, 5, 50, porcento,
                                         (t("ajustes.direto"), t("ajustes.suave")))
        self.pinca = LinhaDeslizante(t("ajustes.pinca"), 0, 100, 5, 50, porcento,
                                     (t("ajustes.pinca.firme"), t("ajustes.pinca.leve")))
        self.velocidade.mudou.connect(lambda v: self.controle.ajustar(True, velocidade_cursor=v))
        self.suavidade.mudou.connect(lambda v: self.controle.ajustar(True, suavidade=v))
        self.pinca.mudou.connect(lambda v: self.controle.ajustar(True, sensibilidade_pinca=v))
        for w in (self.velocidade, self.suavidade, self.pinca):
            c.addWidget(w)
        self.inverter = LinhaInterruptor(t("ajustes.inverter"), t("ajustes.inverter.dica"))
        self.inverter.mudou.connect(lambda v: self.controle.ajustar(inverter_rolagem=v))
        c.addWidget(self.inverter)
        c.addStretch(1)
        return moldura

    def _cartao_tela(self):
        moldura, c = self._cartao(t("ajustes.tela"))
        self.indicador = LinhaInterruptor(t("ajustes.indicador"), t("ajustes.indicador.dica"))
        self.indicador.mudou.connect(lambda v: self.controle.ajustar(mostrar_indicador=v))
        c.addWidget(self.indicador)
        self.rotulo_posicao = rotulo(t("ajustes.posicao"), "rotulo")
        c.addWidget(self.rotulo_posicao)
        self.posicao = Escolha([(p, t(f"ajustes.{p}")) for p in POSICOES], nome=t("ajustes.posicao"))
        self.posicao.currentIndexChanged.connect(
            lambda _: self.controle.ajustar(posicao_indicador=self.posicao.currentData()))
        c.addWidget(self.posicao)
        self.mao_3d = LinhaInterruptor(t("ajustes.mao_3d"), t("ajustes.mao_3d.dica"))
        self.mao_3d.mudou.connect(lambda v: self.controle.ajustar(mao_3d=v))
        c.addWidget(self.mao_3d)
        c.addStretch(1)
        return moldura

    def _cartao_inicio(self):
        moldura, c = self._cartao(t("ajustes.windows"))
        self.ligar_ao_abrir = LinhaInterruptor(t("ajustes.iniciar_ligado"), t("ajustes.iniciar_ligado.dica"))
        self.ligar_ao_abrir.mudou.connect(lambda v: self.controle.ajustar(iniciar_ligado=v))
        c.addWidget(self.ligar_ao_abrir)
        self.com_windows = LinhaInterruptor(t("ajustes.com_windows"), t("ajustes.com_windows.dica"))
        self.com_windows.mudou.connect(self._mudar_inicio)
        c.addWidget(self.com_windows)
        c.addWidget(botao(t("ajustes.tutorial"), self.janela.abrir_tutorial, "", "mao"))
        c.addStretch(1)
        return moldura

    def _montar_lateral(self) -> None:
        conteudo = QWidget()
        c = coluna(10)
        conteudo.setLayout(c)
        logo = QLabel()
        logo.setPixmap(icones.do_programa().pixmap(QSize(52, 52)))
        textos = coluna(0)
        textos.addWidget(rotulo(NOME, "subtitulo"))
        textos.addWidget(rotulo(t("ajustes.versao", versao=VERSAO), "pequeno"))
        c.addLayout(linha(logo, textos, None, espaco=14))
        c.addWidget(rotulo(slogan(), "apagado"))
        self.situacao_versao = rotulo("", "pequeno", quebra=True)
        self.situacao_versao.hide()
        self.procurar = botao(t("atualizar.procurar"), self.procurar_versao, "", "atualizar")
        self.instalar = botao("", self._instalar, "principal", "importar")
        self.instalar.hide()
        c.addSpacing(4)
        c.addWidget(self.procurar)
        c.addWidget(self.instalar)
        c.addWidget(self.situacao_versao)
        self.avisar_versao = LinhaInterruptor(t("ajustes.atualizacao"), t("ajustes.atualizacao.dica"))
        self.avisar_versao.mudou.connect(lambda v: self.controle.ajustar(procurar_atualizacao=v))
        c.addWidget(self.avisar_versao)
        c.addWidget(divisoria())
        c.addWidget(rotulo(t("ajustes.privacidade"), "rotulo"))
        c.addWidget(rotulo(t("ajustes.privacidade.texto"), "pequeno", quebra=True))
        c.addWidget(divisoria())
        c.addWidget(botao(t("ajustes.codigo"), lambda: self._abrir_pagina(f"https://github.com/{REPOSITORIO}"),
                          "ligacao", "abrir"))
        c.addWidget(divisoria())
        c.addWidget(rotulo(t("ajustes.registro"), "rotulo"))
        c.addWidget(rotulo(t("ajustes.registro.texto"), "pequeno", quebra=True))
        self.registro = botao(t("ajustes.registro.abrir"), self._abrir_registro, "ligacao", "abrir")
        c.addWidget(self.registro)
        c.addWidget(divisoria())
        c.addWidget(rotulo(t("ajustes.apoio.texto"), "pequeno", quebra=True))
        c.addStretch(1)
        rodape = coluna(0)
        self.apoiar = botao(t("menu.apoiar"), lambda: self._abrir_pagina(APOIO), "", "apoio", COBRE)
        rodape.addWidget(self.apoiar)
        self.lateral(conteudo, rodape)

    def _distribuir(self, colunas: int) -> None:
        if colunas == self._colunas:
            return
        self._colunas = colunas
        for cartao in self._cartoes:
            self._grade.removeWidget(cartao)
        for linha_da_grade in range(5):
            self._grade.setRowStretch(linha_da_grade, 0)
        self._grade.setColumnStretch(0, 1)
        self._grade.setColumnStretch(1, colunas - 1)
        for i, cartao in enumerate(self._cartoes):
            self._grade.addWidget(cartao, i // colunas, i % colunas)
        self._grade.setRowStretch(4, 1)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._distribuir(2 if self.width() - self.LARGURA_LATERAL >= 640 else 1)

    def entrar(self) -> None:
        super().entrar()
        if self._cameras is None:
            self.procurar_cameras()

    def atualizar(self) -> None:
        a = self.controle.config.ajustes
        self._preencher_cameras()
        for b in self._mao.buttons():
            b.setChecked(b.property("lado") == a.mao_dominante)
        self.velocidade.definir(a.velocidade_cursor)
        self.suavidade.definir(a.suavidade)
        self.pinca.definir(a.sensibilidade_pinca)
        self.inverter.definir(a.inverter_rolagem)
        self.indicador.definir(a.mostrar_indicador)
        self.posicao.blockSignals(True)
        self.posicao.definir(a.posicao_indicador)
        self.posicao.blockSignals(False)
        self.posicao.setEnabled(a.mostrar_indicador)
        self.mao_3d.definir(a.mao_3d)
        self.ligar_ao_abrir.definir(a.iniciar_ligado)
        self.com_windows.definir(self._inicio.ligado())
        self.avisar_versao.definir(a.procurar_atualizacao)

    def procurar_cameras(self) -> None:
        self._cameras = None
        self._preencher_cameras()
        self._em_segundo_plano(self._listar_cameras, self._achou_cameras, lambda _: self._achou_cameras([]))

    def _achou_cameras(self, cameras) -> None:
        self._cameras = list(cameras)
        self._preencher_cameras()

    def _preencher_cameras(self) -> None:
        atual = self.controle.config.ajustes.camera
        if self._cameras is None:
            self.camera.preencher([(None, t("ajustes.procurando"))], None)
            self.camera.setEnabled(False)
            return
        opcoes = list(self._cameras)
        if atual not in (i for i, _ in opcoes):
            opcoes.append((atual, t("ajustes.camera_n", n=atual + 1)))
        self.camera.preencher(opcoes, atual)
        self.camera.setEnabled(True)

    def _abrir_registro(self) -> None:
        try:
            self._abrir_pasta(ponte.pasta_do_registro())
        except OSError:
            self.janela.avisar(t("ajustes.registro.falha"), erro=True)

    def _mudar_inicio(self, sim: bool) -> None:
        try:
            self._inicio.definir(sim)
        except OSError:
            self.janela.avisar(t("ajustes.com_windows.falha"), erro=True)
            self.com_windows.definir(self._inicio.ligado())
            return
        self.controle.ajustar(iniciar_com_windows=sim)

    def _em_segundo_plano(self, funcao, ao_concluir, ao_falhar) -> None:
        self._tarefas = [x for x in self._tarefas if x.fio.is_alive()]
        self._tarefas.append(em_segundo_plano(funcao, ao_concluir, ao_falhar, self))

    def procurar_versao(self, silencioso: bool = False) -> None:
        if not silencioso:
            self._dizer(t("atualizar.procurando"))
        self.procurar.setEnabled(False)

        def achou(versao):
            self.procurar.setEnabled(True)
            if versao:
                self._mostrar_versao(versao)
            elif not silencioso:
                self._dizer(t("atualizar.em_dia"))

        def falhou(erro):
            self.procurar.setEnabled(True)
            if not silencioso:
                self._dizer(self._motivo(erro, "atualizar.github"))

        self._em_segundo_plano(self._consultar, achou, falhou)

    def _mostrar_progresso(self, valor: int) -> None:
        self._dizer(t("atualizar.baixando", valor=valor))

    @staticmethod
    def _motivo(erro, padrao: str) -> str:
        return t(erro.args[0] if isinstance(erro, atualizador.SemAtualizacao) else padrao)

    def _dizer(self, texto: str) -> None:
        self.situacao_versao.setText(texto)
        self.situacao_versao.show()

    def _mostrar_versao(self, versao) -> None:
        self._versao = versao
        self._dizer(t("atualizar.nova", versao=versao.numero))
        self.instalar.setText(t("atualizar.instalar" if CONGELADO else "atualizar.pagina", versao=versao.numero))
        self.instalar.show()
        self.procurar.hide()
        self.nova_versao.emit(versao)

    def _instalar(self) -> None:
        versao = self._versao
        if not CONGELADO:
            self._abrir_pagina(versao.pagina)
            return
        tamanho = max(1, round(versao.tamanho / 1048576))
        confirmar(self, t("atualizar.pergunta", versao=versao.numero), t("atualizar.texto", tamanho=tamanho),
                  t("atualizar.instalar", versao=versao.numero), self._baixar)

    def _baixar(self) -> None:
        self.instalar.setEnabled(False)
        self._dizer(t("atualizar.baixando", valor=0))

        def pronto(programa):
            self._dizer(t("atualizar.reabrindo"))
            self.reabrir.emit(programa)

        def falhou(erro):
            self.instalar.setEnabled(True)
            self._dizer(self._motivo(erro, "atualizar.falhou"))

        self._em_segundo_plano(lambda: atualizador.baixar_e_instalar(self._versao, self._baixou.emit), pronto, falhou)
