from __future__ import annotations

import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QFileDialog, QGridLayout, QLineEdit, QStackedWidget, QWidget

from ..contratos import Acao, TipoAcao
from ..textos import (ACAO_NENHUMA, ACOES_CONTINUAS, ACOES_PRONTAS, acao_pronta, nome_atalho, t)
from . import ponte
from .captura_atalho import CampoDeAtalho
from .componentes import Rolagem, botao, botao_icone, coluna, limpar, linha, painel, rotulo
from .folha import Folha

GRUPOS = ("basico", "navegar", "midia", "janelas", "tela", "edicao")
MAX_PASSOS = 20


def destino_valido(texto: str) -> str:
    texto = texto.strip().strip('"')
    if not texto:
        raise ValueError
    if os.path.exists(texto):
        return ponte.validar_destino(os.path.abspath(texto))
    if "://" not in texto and "\\" not in texto and " " not in texto and "." in texto and texto[1:2] != ":":
        texto = "https://" + texto
    if not texto.lower().startswith(("http://", "https://")):
        raise ValueError
    return ponte.validar_destino(texto)


class EditorDeAcao(Folha):
    escolhida = Signal(object)

    def __init__(self, pai, gesto: str, atual: Acao, continuo: bool, gesto_id: str = "rolar"):
        super().__init__(pai, t("acao.titulo", gesto=gesto), 620)
        self.setMinimumHeight(560)
        self._gesto_id = gesto_id
        self._acao = atual
        self._passos: list[str] = []
        self.paginas = QStackedWidget()
        self._abas = QButtonGroup(self)
        nomes = ["prontas", "teclas"] if continuo else ["prontas", "atalho", "abrir", "sequencia"]
        self._nomes = nomes
        moldura = painel("cartao")
        moldura.setAccessibleName(t("acao.abas"))
        h = linha(espaco=2)
        h.setContentsMargins(3, 3, 3, 3)
        moldura.setLayout(h)
        for i, nome in enumerate(nomes):
            b = botao(t(f"acao.aba.{nome}"), lambda n=i: self.ir_para(n), "aba")
            b.setCheckable(True)
            self._abas.addButton(b, i)
            h.addWidget(b, 1)
        self.conteudo.addWidget(moldura)
        for nome in nomes:
            self.paginas.addWidget(self._prontas(continuo) if nome == "prontas" else getattr(self, f"_pagina_{nome}")())
        self.conteudo.addWidget(self.paginas, 1)
        self.usar = botao(t("acao.usar"), self._usar, "principal")
        self.rodape(botao(t("geral.cancelar"), self.reject), self.usar)
        self._comecar(atual, continuo)

    def _prontas(self, continuo: bool) -> QWidget:
        dentro = QWidget()
        c = coluna(6, (0, 0, 8, 0))
        dentro.setLayout(c)
        self._grupo = QButtonGroup(self)
        self._opcoes: list[Acao] = []
        lista = (*ACOES_CONTINUAS, ACAO_NENHUMA) if continuo else (ACAO_NENHUMA, *ACOES_PRONTAS)
        for grupo in GRUPOS:
            itens = [a for a in lista if a[0] == grupo]
            if not itens:
                continue
            if not continuo:
                c.addSpacing(6)
                c.addWidget(rotulo(t(f"grupo.{grupo}"), "pequeno"))
            grade = QGridLayout()
            grade.setSpacing(4)
            for i, (_g, icone, nome, acao) in enumerate(itens):
                b = botao(nome, tipo="item", icone=icone)
                b.setCheckable(True)
                b.setChecked(acao == self._acao or acao_pronta(self._acao) is not None and acao_pronta(self._acao)[3] == acao)
                b.clicked.connect(lambda _=False, a=acao: self._definir(a))
                self._grupo.addButton(b)
                self._opcoes.append(acao)
                grade.addWidget(b, i // 2, i % 2)
            grade.setColumnStretch(0, 1)
            grade.setColumnStretch(1, 1)
            c.addLayout(grade)
        if continuo:
            c.addSpacing(8)
            c.addWidget(rotulo(t("acao.continuo.dica"), "pequeno", quebra=True))
        c.addStretch(1)
        self.rolagem = Rolagem(dentro)
        return self.rolagem

    def _pagina_atalho(self) -> QWidget:
        w = QWidget()
        c = coluna(14, (0, 6, 0, 0))
        w.setLayout(c)
        c.addWidget(rotulo(t("acao.atalho.dica"), "apagado", quebra=True))
        self.atalho = CampoDeAtalho(self._acao.valor if self._acao.tipo is TipoAcao.ATALHO else "")
        self.atalho.mudou.connect(lambda v: self._definir(Acao(TipoAcao.ATALHO, v) if v else None))
        c.addWidget(self.atalho)
        c.addStretch(1)
        return w

    def _pagina_teclas(self) -> QWidget:
        dentro = QWidget()
        c = coluna(10, (0, 6, 8, 0))
        dentro.setLayout(c)
        c.addWidget(rotulo(t("acao.teclas.dica"), "apagado", quebra=True))
        valores = self._acao.valor.split(", ") if self._acao.tipo is TipoAcao.TECLAS else ["", ""]
        self.sentidos: list[CampoDeAtalho] = []
        for sentido, valor in zip(("mais", "menos"), valores):
            titulo = t(f"acao.teclas.{self._gesto_id}.{sentido}")
            c.addSpacing(4)
            c.addWidget(rotulo(titulo, "rotulo"))
            campo = CampoDeAtalho(valor)
            campo.gravar.setAccessibleName(f"{t('acao.atalho.gravar')}: {titulo}")
            campo.mudou.connect(lambda _: self._definir(self._par()))
            self.sentidos.append(campo)
            c.addWidget(campo)
        c.addStretch(1)
        return Rolagem(dentro)

    def _par(self) -> Acao | None:
        valores = [campo.valor for campo in self.sentidos]
        return Acao(TipoAcao.TECLAS, ", ".join(valores)) if all(valores) else None

    def _pagina_abrir(self) -> QWidget:
        w = QWidget()
        c = coluna(12, (0, 6, 0, 0))
        w.setLayout(c)
        c.addWidget(rotulo(t("acao.abrir.dica"), "apagado", quebra=True))
        self.destino = QLineEdit(self._acao.valor if self._acao.tipo is TipoAcao.ABRIR else "")
        self.destino.setAccessibleName(t("acao.abrir.campo"))
        self.destino.setPlaceholderText(t("acao.abrir.exemplo"))
        self.destino.textChanged.connect(lambda _: self._mudou_destino())
        c.addWidget(self.destino)
        self.erro = rotulo("", "erro", quebra=True)
        c.addWidget(self.erro)
        c.addLayout(linha(botao(t("acao.abrir.procurar"), self._procurar, "", "janela"), None))
        c.addStretch(1)
        return w

    def _pagina_sequencia(self) -> QWidget:
        w = QWidget()
        c = coluna(12, (0, 6, 0, 0))
        w.setLayout(c)
        c.addWidget(rotulo(t("acao.sequencia.dica"), "apagado", quebra=True))
        self.novo_passo = CampoDeAtalho()
        c.addWidget(self.novo_passo)
        self.adicionar = botao(t("acao.sequencia.adicionar"), self._adicionar, "", "mais")
        self.adicionar.setEnabled(False)
        self.novo_passo.mudou.connect(lambda v: self.adicionar.setEnabled(bool(v) and len(self._passos) < MAX_PASSOS))
        c.addLayout(linha(self.adicionar, None))
        dentro = QWidget()
        self._lista = coluna(4, (0, 0, 8, 0))
        dentro.setLayout(self._lista)
        passos = Rolagem(dentro)
        passos.setMinimumHeight(48)
        c.addWidget(passos, 1)
        return w

    def _comecar(self, atual: Acao, continuo: bool) -> None:
        if continuo:
            pagina = 1 if atual.tipo is TipoAcao.TECLAS else 0
        elif acao_pronta(atual):
            pagina = 0
        else:
            pagina = {TipoAcao.ATALHO: 1, TipoAcao.ABRIR: 2, TipoAcao.SEQUENCIA: 3}.get(atual.tipo, 0)
        if atual.tipo is TipoAcao.SEQUENCIA and not continuo:
            self._passos = atual.valor.split(", ")
        if not continuo:
            self._listar_passos()
        self.ir_para(pagina)

    def ir_para(self, pagina: int) -> None:
        self.paginas.setCurrentIndex(pagina)
        if self._abas.button(pagina):
            self._abas.button(pagina).setChecked(True)
        if pagina == 0:
            marcado = self._grupo.checkedButton()
            self._definir(self._opcoes[self._grupo.buttons().index(marcado)] if marcado else None)
            if marcado:
                self.rolagem.ensureWidgetVisible(marcado, 0, 80)
        elif self._nomes[pagina] == "teclas":
            self._definir(self._par())
        elif pagina == 1:
            self._definir(Acao(TipoAcao.ATALHO, self.atalho.valor) if self.atalho.valor else None)
        elif pagina == 2:
            self._mudou_destino()
        else:
            self._definir(self._sequencia())

    def _definir(self, acao: Acao | None) -> None:
        self._acao = acao
        self.usar.setEnabled(acao is not None)

    def _usar(self) -> None:
        if self.paginas.currentIndex() == 2:
            try:
                self._acao = Acao(TipoAcao.ABRIR, destino_valido(self.destino.text()))
            except ValueError:
                self.erro.setText(t("acao.abrir.invalido"))
                self.destino.setFocus()
                return
        if self._acao is not None:
            self.escolhida.emit(self._acao)
            self.accept()

    def _mudou_destino(self) -> None:
        self.erro.setText("")
        texto = self.destino.text().strip()
        self._definir(Acao(TipoAcao.ABRIR, texto) if texto else None)

    def _procurar(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(self, t("acao.abrir.janela"))
        if caminho:
            self.destino.setText(os.path.normpath(caminho))

    def _sequencia(self) -> Acao | None:
        return Acao(TipoAcao.SEQUENCIA, ", ".join(self._passos)) if self._passos else None

    def _adicionar(self) -> None:
        if self.novo_passo.valor:
            self._passos.append(self.novo_passo.valor)
            self.novo_passo.definir("")
            self.adicionar.setEnabled(False)
            self._mudou_sequencia()

    def _mover(self, i: int, passo: int) -> None:
        j = i + passo
        if 0 <= j < len(self._passos):
            self._passos[i], self._passos[j] = self._passos[j], self._passos[i]
            self._mudou_sequencia()

    def _tirar(self, i: int) -> None:
        del self._passos[i]
        self._mudou_sequencia()

    def _mudou_sequencia(self) -> None:
        self._listar_passos()
        self._definir(self._sequencia())

    def _listar_passos(self) -> None:
        limpar(self._lista)
        if not self._passos:
            self._lista.addWidget(rotulo(t("acao.sequencia.vazia"), "pequeno", quebra=True))
        for i, passo in enumerate(self._passos):
            numero = rotulo(str(i + 1), "valor")
            numero.setFixedWidth(24)
            subir = botao_icone("seta_cima", t("acao.sequencia.subir"), lambda n=i: self._mover(n, -1))
            descer = botao_icone("seta_baixo", t("acao.sequencia.descer"), lambda n=i: self._mover(n, 1))
            subir.setEnabled(i > 0)
            descer.setEnabled(i < len(self._passos) - 1)
            tirar = botao_icone("fechar", t("acao.sequencia.tirar"), lambda n=i: self._tirar(n))
            self._lista.addLayout(linha(numero, rotulo(nome_atalho(passo)), None, subir, descer, tirar, espaco=4))
        self._lista.addStretch(1)
