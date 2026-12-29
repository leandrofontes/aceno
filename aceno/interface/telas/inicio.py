from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from ...contratos import Disparo, Estado, Modo, Situacao
from ...textos import icone_acao, nome_acao, nome_gesto, nome_programa, t
from .. import icones, ponte
from ..componentes import botao, coluna, divisoria, limpar, linha, rotulo, trocar_icone
from ..palco import Palco
from ..pintura_mao import TOM_ESCOLHIDO, miniatura
from ..tema import CIANO, COBRE
from .base import Tela

_MAXIMO = 7


def quanto_tempo(segundos: float) -> str:
    if segundos < 3:
        return t("tempo.agora")
    if segundos < 60:
        return t("tempo.segundos", n=int(segundos))
    return t("tempo.minutos", n=int(segundos // 60))


class Inicio(Tela):
    def __init__(self, controle, janela, relogio=time.perf_counter):
        super().__init__(controle, janela)
        self._relogio = relogio
        self._historico: list[Disparo] = []
        self._tempos: list[tuple[QLabel, Disparo]] = []
        self._segundo = -1

        self.centro.addLayout(self.cabecalho("", ""))
        self.palco = Palco(relogio=relogio)
        self.centro.addWidget(self.palco, 1)
        self.principal = botao("", controle.alternar, "principal", "ligar")
        self.principal.setMinimumWidth(210)
        self.desligar = botao(t("inicio.desligar"), controle.desligar, "", "camera")
        self.centro.addLayout(linha(None, self.principal, self.desligar, None))
        self.centro.addSpacing(10)

        conteudo = QWidget()
        c = coluna(10)
        conteudo.setLayout(c)
        c.addWidget(rotulo(t("inicio.agora"), "subtitulo"))
        self._valores = {}
        for chave in ("camera", "programa", "perfil", "modo"):
            valor = rotulo("", "")
            valor.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self._valores[chave] = valor
            h = linha(rotulo(t(f"inicio.{chave}"), "apagado"), None, valor)
            c.addLayout(h)
        self.editar = botao(t("inicio.editar"), self._editar, "ligacao")
        c.addWidget(self.editar)
        c.addWidget(divisoria())
        c.addSpacing(4)
        c.addWidget(rotulo(t("inicio.ultimos"), "subtitulo"))
        self._lista = coluna(12)
        c.addLayout(self._lista)
        c.addStretch(1)
        self.lembrete = self._montar_lembrete()
        rodape = coluna(0)
        rodape.addWidget(self.lembrete)
        self.lateral(conteudo, rodape)

        controle.disparou.connect(self.registrar)
        self._refazer_lista()
        self.receber(controle.estado)

    @staticmethod
    def _montar_lembrete() -> QWidget:
        w = QWidget()
        c = coluna(10)
        w.setLayout(c)
        c.addWidget(divisoria())
        c.addWidget(rotulo(t("inicio.lembrete"), "subtitulo"))
        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(12)
        for i, gesto in enumerate(("mover", "clique", "rolar", "pausa")):
            figura = QLabel()
            figura.setPixmap(miniatura(gesto, 40, TOM_ESCOLHIDO))
            nome = rotulo(nome_gesto(gesto), quebra=True)
            grade.addLayout(linha(figura, nome, None, espaco=8), i // 2, i % 2)
        grade.setColumnStretch(0, 1)
        grade.setColumnStretch(1, 1)
        c.addLayout(grade)
        return w

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.lembrete.setVisible(self.height() >= 720)

    def registrar(self, disparo: Disparo) -> None:
        self._historico.insert(0, disparo)
        del self._historico[_MAXIMO:]
        self._refazer_lista()

    def _refazer_lista(self) -> None:
        limpar(self._lista)
        self._tempos.clear()
        if not self._historico:
            self._lista.addWidget(rotulo(t("inicio.vazio"), "pequeno", quebra=True))
            return
        proprios = self.controle.config.gestos_proprios
        for i, disparo in enumerate(self._historico):
            fixo = disparo.gesto in ponte.FIXOS
            nome = nome_gesto(disparo.gesto, proprios)
            figura = QLabel()
            simbolo = "clique" if fixo else icone_acao(disparo.acao)
            figura.setPixmap(icones.simbolo(simbolo, COBRE if i == 0 else CIANO).pixmap(QSize(20, 20)))
            textos = coluna(0)
            acao = rotulo(nome if fixo else nome_acao(disparo.acao))
            textos.addWidget(acao)
            tempo = rotulo("", "pequeno")
            detalhe = "" if fixo else nome
            if disparo.simulado:
                detalhe = f"{detalhe}, {t('inicio.simulado')}" if detalhe else t("inicio.simulado")
            if detalhe:
                textos.addWidget(rotulo(detalhe, "pequeno"))
            h = linha(figura, textos, None, tempo, espaco=12)
            self._lista.addLayout(h)
            self._tempos.append((tempo, disparo))
        self._marcar_tempos()

    def _marcar_tempos(self) -> None:
        agora = self._relogio()
        for rotulo_tempo, disparo in self._tempos:
            rotulo_tempo.setText(quanto_tempo(max(0.0, agora - disparo.instante)))

    def _editar(self) -> None:
        self.janela.abrir_gestos(self.controle.estado.perfil)

    def atualizar(self) -> None:
        self._refazer_lista()
        self.receber(self.controle.estado)

    def receber(self, estado: Estado) -> None:
        self.palco.definir_estado(estado)
        s = estado.situacao
        if s is Situacao.ATIVO:
            chave = "arrastando" if estado.arrastando else estado.modo.value
            titulo = t(f"inicio.titulo.{chave}")
            dica = t("inicio.dica.arrastando") if estado.arrastando else t(f"modo.dica.{estado.modo.value}")
        else:
            titulo, dica = t(f"inicio.titulo.{s.value}"), t(f"inicio.dica.{s.value}")
        if s is Situacao.ATIVO and estado.pouca_luz and estado.modo is Modo.SEM_MAO:
            dica = t("inicio.dica.pouca_luz")
        self.titulo.setText(titulo)
        self.dica.setText(dica)

        self._valores["camera"].setText(t("camera.pouca_luz" if s is Situacao.ATIVO and estado.pouca_luz else f"camera.{s.value}"))
        ativo = s is Situacao.ATIVO
        self._valores["programa"].setText(nome_programa(estado.programa) if ativo else t("geral.nenhum"))
        self._valores["perfil"].setText(ponte.perfil_por_id(self.controle.config, estado.perfil).nome)
        self._valores["modo"].setText(t(f"modo.{(estado.modo if ativo else Modo.SEM_MAO).value}"))

        if s is Situacao.ERRO:
            texto, icone = t("inicio.tentar"), "atualizar"
        elif not self.controle.ligado:
            texto, icone = t("menu.ligar"), "ligar"
        elif self.controle.pausado:
            texto, icone = t("menu.retomar"), "ligar"
        else:
            texto, icone = t("menu.pausar"), "pausar"
        if self.principal.text() != texto:
            self.principal.setText(texto)
            trocar_icone(self.principal, icone, "#07141b")
        self.desligar.setEnabled(self.controle.ligado)
        segundo = int(self._relogio())
        if segundo != self._segundo:
            self._segundo = segundo
            self._marcar_tempos()
