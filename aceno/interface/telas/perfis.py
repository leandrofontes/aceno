from __future__ import annotations

import logging
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFileDialog, QGridLayout, QLineEdit, QSizePolicy,
                               QWidget)

from ...contratos import GESTOS, Perfil
from ...textos import explicar_acao, nome_acao, nome_gesto, nome_programa, t
from .. import ponte, programas
from ..componentes import Rolagem, botao, botao_icone, coluna, divisoria, limpar, linha, rotulo
from ..folha import Folha, confirmar
from ..pintura_mao import TOM_CLARO, TOM_ESCOLHIDO, miniatura
from ..tema import APAGADO, CIANO_LINHA, COBRE, TEXTO, cor, fonte
from ..trabalho import em_segundo_plano
from .base import Tela


COLUNA = 146


class CartaoDePerfil(QAbstractButton):
    ALTURA = 132

    def __init__(self, perfil: Perfil, geral: bool, config, em_uso: bool):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(self.ALTURA)
        self.setMinimumWidth(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.definir(perfil, geral, config, em_uso)

    def definir(self, perfil: Perfil, geral: bool, config, em_uso: bool) -> None:
        self.perfil, self.geral, self.em_uso = perfil, geral, em_uso
        self._modelos = {g.id: g.modelo for g in config.gestos_proprios}
        ids = [g.id for g in GESTOS if g.configuravel] + list(self._modelos)
        if geral:
            self.gestos = [g for g in ids if ponte.resolver(config, perfil.id, g).ligado]
            n = len(self.gestos)
            self.resumo = t("perfis.gestos.geral", n=n)
            self.linha_programas = t("perfis.todos")
        else:
            self.gestos = [g for g in ids if ponte.personalizados(config, perfil.id, g)]
            n = len(self.gestos)
            self.resumo = t(f"perfis.gestos.{n}" if n < 2 else "perfis.gestos.n", n=n)
            self.linha_programas = ", ".join(dict.fromkeys(nome_programa(p) for p in perfil.programas)) or t("geral.nenhum")
        self._acoes = {g: self._acao(config, g) for g in self.gestos}
        self.setAccessibleName(perfil.nome)
        self.setAccessibleDescription(f"{self.linha_programas}. {self.resumo}")
        self.update()

    def _acao(self, config, gesto: str) -> str:
        opcoes = ponte.resolver(config, self.perfil.id, gesto)
        return nome_acao(opcoes.acao) if opcoes.ligado else t("gestos.desligado")

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        escolhido = self.isChecked()
        area = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(cor(CIANO_LINHA, 0.9) if escolhido else cor("#aad2e6", 0.26 if self.underMouse() else 0.14), 1.2))
        p.setBrush(cor(CIANO_LINHA, 0.12) if escolhido else cor("#a0c8dc", 0.085 if self.underMouse() else 0.05))
        p.drawRoundedRect(area, 14, 14)
        if self.property("foco"):
            p.setPen(QPen(cor("#ffffff", 0.9), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(area.adjusted(2, 2, -2, -2), 12, 12)
        x, largura = 18, self.width() - 36
        p.setFont(fonte(18, 500, titulo=True))
        p.setPen(cor(TEXTO))
        nome = p.fontMetrics().elidedText(self.perfil.nome, Qt.ElideRight, round(largura - (108 if self.em_uso else 0)))
        p.drawText(QRectF(x, 13, largura, 26), Qt.AlignVCenter, nome)
        p.setFont(fonte(13))
        if self.em_uso:
            texto = t("perfis.em_uso")
            tamanho = p.fontMetrics().horizontalAdvance(texto)
            p.setPen(cor(COBRE))
            p.drawText(QRectF(x, 13, largura, 26), Qt.AlignVCenter | Qt.AlignRight, texto)
            p.setPen(Qt.NoPen)
            p.setBrush(cor(COBRE))
            p.drawEllipse(QRectF(x + largura - tamanho - 13, 23, 6, 6))
        p.setPen(cor(APAGADO))
        p.drawText(QRectF(x, 39, largura, 20), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.linha_programas, Qt.ElideRight, round(largura)))
        if not self.gestos:
            p.drawText(QRectF(x, 84, largura, 22), Qt.AlignVCenter, self.resumo)
            return
        cabem = max(1, int(largura // COLUNA))
        cabem = cabem if len(self.gestos) <= cabem else max(1, int((largura - 26) // COLUNA))
        tom = TOM_ESCOLHIDO if escolhido else TOM_CLARO
        for i, gesto in enumerate(self.gestos[:cabem]):
            esquerda = x + i * COLUNA
            p.drawPixmap(round(esquerda) - 4, 73, miniatura(gesto, 44, tom, self._modelos.get(gesto)))
            p.setPen(cor(TEXTO))
            espaco = COLUNA - 50
            texto = p.fontMetrics().elidedText(self._acoes[gesto], Qt.ElideRight, espaco)
            p.drawText(QRectF(esquerda + 42, 84, espaco, 22), Qt.AlignVCenter, texto)
        if len(self.gestos) > cabem:
            p.setPen(cor(APAGADO))
            p.drawText(QRectF(x, 84, largura, 22), Qt.AlignVCenter | Qt.AlignRight, f"+{len(self.gestos) - cabem}")

    def enterEvent(self, _evento):
        self.update()

    def leaveEvent(self, _evento):
        self.update()


class EscolherPrograma(Folha):
    def __init__(self, pai, ao_escolher, ja: list[str], listar=programas.abertos):
        super().__init__(pai, t("programas.titulo"), 520)
        self._ao_escolher, self._ja = ao_escolher, set(ja)
        self.setMinimumHeight(420)
        self.conteudo.addWidget(rotulo(t("programas.abertos"), "rotulo"))
        dentro = QWidget()
        self.lista = coluna(2, (0, 0, 8, 0))
        dentro.setLayout(self.lista)
        self.lista.addWidget(rotulo(t("programas.procurando"), "pequeno"))
        self.lista.addStretch(1)
        self.conteudo.addWidget(Rolagem(dentro), 1)
        self.rodape(botao(t("programas.escolher"), self._procurar, "", "janela"),
                    botao(t("geral.cancelar"), self.reject))
        self._tarefa = em_segundo_plano(listar, self._preencher, lambda _: self._preencher([]), self)

    def _preencher(self, achados) -> None:
        limpar(self.lista)
        achados = [(exe, titulo) for exe, titulo in achados if exe not in self._ja]
        if not achados:
            self.lista.addWidget(rotulo(t("programas.nenhum"), "pequeno"))
        for exe, titulo in achados:
            b = botao("", lambda e=exe: self._usar(e), "item", "janela")
            b.setMinimumHeight(52)
            b.setText(b.fontMetrics().elidedText(f"{nome_programa(exe)}  –  {titulo}", Qt.ElideRight, self.width() - 130))
            b.setAccessibleName(f"{nome_programa(exe)}, {titulo}")
            b.setToolTip(exe)
            self.lista.addWidget(b)
        self.lista.addStretch(1)

    def _usar(self, exe: str) -> None:
        self.accept()
        self._ao_escolher(exe)

    def _procurar(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(self, t("programas.escolher"), "", t("programas.filtro"))
        if caminho:
            self._usar(os.path.basename(caminho).lower())


class Perfis(Tela):
    def __init__(self, controle, janela):
        super().__init__(controle, janela)
        self.escolhido = "geral"
        self._em_uso = ""
        topo = linha(self.cabecalho(t("perfis.titulo"), t("perfis.dica")), espaco=10)
        topo.setStretch(0, 1)
        self.importar = botao(t("perfis.importar"), self._importar, "", "importar")
        self.novo = botao(t("perfis.novo"), self._novo, "", "mais")
        topo.addWidget(self.importar)
        topo.addWidget(self.novo)
        self.centro.addLayout(topo)
        self.centro.addSpacing(6)
        dentro = QWidget()
        fora = coluna(0, (0, 0, 8, 0))
        dentro.setLayout(fora)
        self._grade = QGridLayout()
        self._grade.setSpacing(12)
        fora.addLayout(self._grade)
        fora.addStretch(1)
        self.centro.addWidget(Rolagem(dentro), 1)
        self._grupo = QButtonGroup(self)
        self._cartoes: list[CartaoDePerfil] = []
        self._assinatura = None

        conteudo = QWidget()
        c = coluna(12)
        conteudo.setLayout(c)
        self.titulo_nome = rotulo(t("perfis.nome"), "rotulo")
        c.addWidget(self.titulo_nome)
        self.nome = QLineEdit()
        self.nome.setMaxLength(60)
        self.nome.setAccessibleName(t("perfis.nome"))
        self.nome.editingFinished.connect(self._renomear)
        c.addWidget(self.nome)
        self.explica = rotulo(t("perfis.geral.explica"), "apagado", quebra=True)
        c.addWidget(self.explica)
        self.editar = botao(t("perfis.editar_gestos"), lambda: janela.abrir_gestos(self.escolhido), "", "mao")
        c.addWidget(self.editar)
        self.bloco = QWidget()
        b = coluna(6)
        self.bloco.setLayout(b)
        b.addWidget(divisoria())
        b.addSpacing(6)
        b.addWidget(rotulo(t("perfis.programas"), "rotulo"))
        self._programas = coluna(2)
        b.addLayout(self._programas)
        self.adicionar = botao(t("perfis.adicionar"), self._adicionar, "", "mais")
        b.addSpacing(4)
        b.addWidget(self.adicionar)
        c.addWidget(self.bloco)
        c.addStretch(1)
        rodape = coluna(10)
        self.exportar = botao(t("perfis.exportar"), self._exportar, "", "exportar")
        self.apagar = botao(t("perfis.apagar"), self._apagar, "perigo", "lixeira", "#e79a8b")
        rodape.addWidget(self.exportar)
        rodape.addWidget(self.apagar)
        self.lateral(conteudo, rodape)

    def atualizar(self) -> None:
        config = self.controle.config
        if self.escolhido not in (p.id for p in config.perfis):
            self.escolhido = config.perfis[0].id
        assinatura = repr((config.perfis, [(g.id, g.nome) for g in config.gestos_proprios], self._em_uso))
        if assinatura != self._assinatura:
            self._assinatura = assinatura
            if [c.perfil.id for c in self._cartoes] != [p.id for p in config.perfis]:
                self._refazer_cartoes(config)
            for i, (cartao, perfil) in enumerate(zip(self._cartoes, config.perfis)):
                cartao.definir(perfil, i == 0, config, perfil.id == self._em_uso)
        for cartao in self._cartoes:
            cartao.setChecked(cartao.perfil.id == self.escolhido)
        self._mostrar_detalhes()

    def _refazer_cartoes(self, config) -> None:
        for cartao in self._cartoes:
            self._grupo.removeButton(cartao)
        limpar(self._grade)
        self._cartoes = []
        for i, perfil in enumerate(config.perfis):
            cartao = CartaoDePerfil(perfil, i == 0, config, perfil.id == self._em_uso)
            cartao.clicked.connect(lambda _=False, p=perfil.id: self.escolher(p))
            self._grupo.addButton(cartao)
            self._cartoes.append(cartao)
        self._distribuir()

    def _distribuir(self) -> None:
        colunas = 2 if self.width() - self.LARGURA_LATERAL > 560 else 1
        for cartao in self._cartoes:
            self._grade.removeWidget(cartao)
        self._grade.setColumnStretch(1, colunas - 1)
        self._grade.setColumnStretch(0, 1)
        for i, cartao in enumerate(self._cartoes):
            self._grade.addWidget(cartao, i // colunas, i % colunas)

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._distribuir()

    def escolher(self, perfil: str) -> None:
        self.escolhido = perfil
        self.atualizar()

    def receber(self, estado) -> None:
        uso = estado.perfil if estado.programa else ""
        if uso != self._em_uso:
            self._em_uso = uso
            self.atualizar()

    def _mostrar_detalhes(self) -> None:
        perfil = ponte.perfil_por_id(self.controle.config, self.escolhido)
        geral = perfil is self.controle.config.perfis[0]
        if not self.nome.hasFocus() or self.nome.property("perfil") != perfil.id:
            self.nome.setText(perfil.nome)
        self.nome.setProperty("perfil", perfil.id)
        self.nome.setEnabled(not geral)
        self.explica.setVisible(geral)
        self.bloco.setVisible(not geral)
        self.apagar.setVisible(not geral)
        limpar(self._programas)
        if not perfil.programas:
            self._programas.addWidget(rotulo(t("perfis.sem_programas"), "pequeno", quebra=True))
        for exe in perfil.programas:
            nome = nome_programa(exe)
            r = rotulo(nome)
            r.setToolTip(exe)
            self._programas.addLayout(linha(r, None, botao_icone(
                "fechar", t("perfis.tirar", programa=nome), lambda e=exe: self._tirar(e))))

    def _renomear(self) -> None:
        nome, pid = self.nome.text().strip(), self.nome.property("perfil")
        perfil = ponte.perfil_por_id(self.controle.config, pid)
        if perfil.id != pid or perfil is self.controle.config.perfis[0]:
            return
        if not nome:
            self.nome.setText(perfil.nome)
        elif nome != perfil.nome:
            self.controle.alterar(lambda c: setattr(ponte.perfil_por_id(c, pid), "nome", nome))

    def _novo(self) -> None:
        if not self._cabe():
            return
        config = self.controle.config
        perfil = ponte.novo_perfil(config, t("perfis.novo_nome", n=len(config.perfis)))
        self.escolhido = perfil.id
        self.controle.alterar(lambda c: c.perfis.append(perfil))
        self.nome.setFocus()
        self.nome.selectAll()

    def _apagar(self) -> None:
        perfil = ponte.perfil_por_id(self.controle.config, self.escolhido)

        def apagar():
            def mudar(config):
                config.perfis = [p for p in config.perfis if p.id != perfil.id]
            self.controle.alterar(mudar)

        confirmar(self, t("perfis.apagar"), t("perfis.apagar.texto", nome=perfil.nome), t("geral.apagar"), apagar,
                  perigo=True)

    def _adicionar(self) -> None:
        perfil = ponte.perfil_por_id(self.controle.config, self.escolhido)
        EscolherPrograma(self, self.associar, perfil.programas).abrir()

    def associar(self, exe: str) -> None:
        exe = exe.lower()
        alvo = self.escolhido
        antigo = next((p for p in self.controle.config.perfis if exe in p.programas and p.id != alvo), None)

        def mudar(config):
            for perfil in config.perfis:
                if perfil.id == alvo and exe not in perfil.programas:
                    perfil.programas.append(exe)
                elif perfil.id != alvo and exe in perfil.programas:
                    perfil.programas.remove(exe)

        self.controle.alterar(mudar)
        if antigo:
            self.janela.avisar(t("perfis.programa_em_outro", programa=nome_programa(exe), perfil=antigo.nome))

    def _tirar(self, exe: str) -> None:
        self.controle.alterar(lambda c: ponte.perfil_por_id(c, self.escolhido).programas.remove(exe))

    def _exportar(self) -> None:
        perfil = ponte.perfil_por_id(self.controle.config, self.escolhido)
        nome = "".join(c for c in perfil.nome if c.isalnum() or c in " -_").strip() or perfil.id
        caminho, _ = QFileDialog.getSaveFileName(self, t("perfis.exportar"), f"{nome}.json", t("perfis.filtro"))
        if caminho:
            self.exportar_para(caminho)

    def exportar_para(self, caminho: str) -> None:
        config = self.controle.config
        try:
            ponte.exportar_perfil(ponte.perfil_por_id(config, self.escolhido), config.gestos_proprios, caminho)
        except OSError:
            self.janela.avisar(t("perfis.falha_exportar"), erro=True)
        else:
            self.janela.avisar(t("perfis.exportado"))

    def _importar(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(self, t("perfis.importar"), "", t("perfis.filtro"))
        if caminho:
            self.importar_de(caminho)

    def importar_de(self, caminho: str):
        try:
            perfil, proprios = ponte.importar_perfil(caminho)
            perigosas = ponte.acoes_perigosas(perfil)
        except ValueError:
            self.janela.avisar(t("perfis.arquivo_invalido"), erro=True)
            return None
        if not self._cabe(proprios):
            return None
        if not perigosas:
            self._receber_importado(perfil, proprios)
            return None
        dentro = QWidget()
        c = coluna(4, (0, 0, 8, 0))
        dentro.setLayout(c)
        for gesto, acao in perigosas:
            c.addWidget(rotulo(nome_gesto(gesto, proprios), "rotulo"))
            c.addWidget(rotulo(explicar_acao(acao), quebra=True))
            c.addWidget(rotulo(acao.valor, "pequeno", quebra=True))
            c.addSpacing(8)
        c.addStretch(1)
        rolagem = Rolagem(dentro)
        rolagem.setMinimumHeight(min(200, 84 * len(perigosas) + 10))
        return confirmar(self, t("perfis.confirmar_importar", nome=perfil.nome), t("perfis.perigosas"),
                         t("perfis.importar"), lambda: self._receber_importado(perfil, proprios), extra=rolagem)

    def _cabe(self, proprios=()) -> bool:
        config = self.controle.config
        if len(config.perfis) >= ponte.MAX_PERFIS:
            self.janela.avisar(t("perfis.limite", limite=ponte.MAX_PERFIS), erro=True)
        elif len(config.gestos_proprios) + len(proprios) > ponte.MAX_GESTOS_PROPRIOS:
            self.janela.avisar(t("perfis.limite_gestos", limite=ponte.MAX_GESTOS_PROPRIOS), erro=True)
        else:
            return True
        return False

    def _receber_importado(self, perfil: Perfil, proprios) -> None:
        if not self._cabe(proprios):
            return
        try:
            config = self._com_o_importado(perfil, proprios)
        except Exception:
            logging.getLogger(__name__).exception("importação interrompida")
            self.janela.avisar(t("perfis.falha_importar"), erro=True)
            return

        def mudar(atual):
            atual.perfis, atual.gestos_proprios = config.perfis, config.gestos_proprios
        self.escolhido = perfil.id
        self.controle.alterar(mudar)
        self.janela.avisar(t("perfis.importado", nome=perfil.nome))

    def _com_o_importado(self, perfil: Perfil, proprios):
        config = self.controle.copia()
        perfil.nome = ponte.nome_livre(self.controle.config, perfil.nome)
        ocupados = {exe for p in config.perfis for exe in p.programas}
        perfil.programas = [exe for exe in perfil.programas if exe not in ocupados]
        config.perfis.append(perfil)
        config.gestos_proprios.extend(proprios)
        for proprio in proprios:
            geral = ponte.resolver(config, config.perfis[0].id, proprio.id)
            geral.ligado = False
            config.perfis[0].gestos.setdefault(proprio.id, geral)
            if proprio.id in perfil.gestos:
                perfil.gestos[proprio.id].ligado = perfil.gestos[proprio.id].ligado is not False
        return config
