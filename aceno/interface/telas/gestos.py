from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QButtonGroup, QLineEdit, QSizePolicy, QWidget

from ...contratos import GESTOS, Acao, Disparo, Estado, Situacao
from ...textos import dica_gesto, icone_acao, nome_acao, nome_gesto, nome_programa, t
from .. import ponte
from ..componentes import (Escolha, LeituraDosDedos, LinhaDeslizante, LinhaInterruptor, botao, coluna, divisoria,
                           limpar, linha, painel, rotulo, trocar_icone)
from ..editor_acao import EditorDeAcao
from ..faixa_gestos import FaixaDeGestos
from ..folha import confirmar
from ..gravar_gesto import GravarGesto
from ..palco import Palco, dica_de_correcao
from ..posturas import EM_USO, do_modelo, extensao
from ..tema import CIANO
from .base import Tela
from .perfis import EscolherPrograma


def ms(valor: int) -> str:
    return t("geral.ms", valor=valor) if valor else t("geral.imediato")


def porcento(valor: int) -> str:
    return t("geral.porcento", valor=valor)


class SeletorDePerfil(QWidget):
    def __init__(self, ao_escolher):
        super().__init__()
        self._ao_escolher = ao_escolher
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        h = linha(espaco=0)
        self.setLayout(h)
        self._abas = painel("cartao")
        self._linha = linha(espaco=2)
        self._linha.setContentsMargins(3, 3, 3, 3)
        self._abas.setLayout(self._linha)
        self._lista = Escolha(nome=t("gestos.perfil"))
        self._lista.setMinimumWidth(150)
        self._lista.currentIndexChanged.connect(lambda _: ao_escolher(self._lista.currentData()))
        h.addWidget(self._abas)
        h.addWidget(self._lista)
        self._grupo = QButtonGroup(self)
        self._perfis: list[tuple[str, str]] = []
        self._largura_das_abas = 0

    def preencher(self, perfis, atual: str) -> None:
        novos = [(p.id, p.nome) for p in perfis]
        if novos != self._perfis:
            self._perfis = novos
            for b in self._grupo.buttons():
                self._grupo.removeButton(b)
            limpar(self._linha)
            for pid, nome in novos:
                b = botao(nome, lambda p=pid: self._ao_escolher(p), "aba")
                b.setCheckable(True)
                b.setProperty("perfil", pid)
                self._grupo.addButton(b)
                self._linha.addWidget(b)
            self._largura_das_abas = sum(b.sizeHint().width() + 2 for b in self._grupo.buttons()) + 8
        self._lista.preencher(novos, atual)
        for b in self._grupo.buttons():
            b.setChecked(b.property("perfil") == atual)

    def caber_em(self, largura: int) -> None:
        abas = self._largura_das_abas <= largura
        self._abas.setVisible(abas)
        self._lista.setVisible(not abas)


class Gestos(Tela):
    def __init__(self, controle, janela, relogio=time.perf_counter):
        super().__init__(controle, janela)
        self.gesto = "deslizar_direita"
        self.perfil = "geral"
        self.testando = False
        self._montando = False
        self._mostrar_disparo = QTimer(self, singleShot=True, interval=1300)

        topo = linha(self.cabecalho("", ""), espaco=16)
        topo.setStretch(0, 1)
        self.perfis = SeletorDePerfil(self.escolher_perfil)
        topo.addWidget(self.perfis)
        self.centro.addLayout(topo)
        self.palco = Palco(gesto=self.gesto, relogio=relogio)
        self.centro.addWidget(self.palco, 1)
        self.faixa = FaixaDeGestos()
        self.faixa.escolhido.connect(self.escolher_gesto)
        self.gravar = botao(t("gestos.gravar"), self._gravar, "", "mais")
        cima = linha(espaco=12)
        cima.addWidget(rotulo(t("gestos.todos"), "rotulo"), 1)
        cima.addWidget(self.gravar)
        self.centro.addLayout(cima)
        self.centro.addWidget(self.faixa)
        self.centro.addSpacing(2)

        self._montar_lateral()
        controle.disparou.connect(self._ao_disparar)
        controle.simulacao_mudou.connect(lambda _: self._mostrar_teste())

    def _montar_lateral(self) -> None:
        conteudo = QWidget()
        c = coluna(14)
        conteudo.setLayout(c)

        self.nome = QLineEdit()
        self.nome.setAccessibleName(t("gestos.renomear"))
        self.nome.setMaxLength(60)
        self.nome.editingFinished.connect(self._renomear)
        c.addWidget(self.nome)

        self.bloco = QWidget()
        b = coluna(12)
        self.bloco.setLayout(b)
        self.ligado = LinhaInterruptor(t("gestos.ligado"))
        self.ligado.mudou.connect(lambda v: self._mudar(ligado=v))
        b.addWidget(self.ligado)
        self.titulo_acao = rotulo("", "rotulo")
        b.addWidget(self.titulo_acao)
        self.acao = botao("", self._editar_acao, "escolha")
        self.acao.setAccessibleDescription(t("gestos.escolher_acao"))
        b.addWidget(self.acao)
        self.origem = rotulo("", "pequeno", quebra=True)
        b.addWidget(self.origem)
        self.voltar = botao(t("gestos.voltar_geral"), self._voltar, "ligacao", "desfazer")
        b.addWidget(self.voltar)
        self.confirmacao = LinhaDeslizante(t("gestos.confirmacao"), 0, 1000, 50, 0, ms)
        self.sensibilidade = LinhaDeslizante(t("gestos.sensibilidade"), 10, 100, 5, 50, porcento)
        self.intervalo = LinhaDeslizante(t("gestos.intervalo"), 0, 3000, 100, 0, ms)
        self.confirmacao.mudou.connect(lambda v: self._mudar(True, confirmacao_ms=v))
        self.sensibilidade.mudou.connect(lambda v: self._mudar(True, sensibilidade=v))
        self.intervalo.mudou.connect(lambda v: self._mudar(True, intervalo_ms=v))
        for controle in (self.confirmacao, self.sensibilidade, self.intervalo):
            b.addWidget(controle)
        b.addWidget(divisoria())
        b.addWidget(rotulo(t("gestos.por_programa"), "rotulo"))
        self._por_perfil = coluna(2)
        self._grupo_perfis = QButtonGroup(self)
        self._assinatura = None
        b.addLayout(self._por_perfil)
        self.outro = botao(t("gestos.outro_programa"), self._outro_programa, "ligacao", "mais")
        b.addWidget(self.outro)
        c.addWidget(self.bloco)

        self.fixo = QWidget()
        f = coluna(12)
        self.fixo.setLayout(f)
        f.addWidget(rotulo(t("gestos.fixo.titulo"), "rotulo"))
        self.texto_fixo = rotulo("", "apagado", quebra=True)
        f.addWidget(self.texto_fixo)
        self.velocidade = LinhaDeslizante(t("ajustes.velocidade"), 0, 100, 5, 50, porcento,
                                          (t("ajustes.devagar"), t("ajustes.rapido")))
        self.suavidade = LinhaDeslizante(t("ajustes.suavidade"), 0, 100, 5, 50, porcento,
                                         (t("ajustes.direto"), t("ajustes.suave")))
        self.pinca = LinhaDeslizante(t("ajustes.pinca"), 0, 100, 5, 50, porcento,
                                     (t("ajustes.pinca.firme"), t("ajustes.pinca.leve")))
        self.velocidade.mudou.connect(lambda v: self.controle.ajustar(True, velocidade_cursor=v))
        self.suavidade.mudou.connect(lambda v: self.controle.ajustar(True, suavidade=v))
        self.pinca.mudou.connect(lambda v: self.controle.ajustar(True, sensibilidade_pinca=v))
        for controle in (self.velocidade, self.suavidade, self.pinca):
            f.addWidget(controle)
        c.addWidget(self.fixo)

        c.addWidget(divisoria())
        c.addWidget(rotulo(t("gestos.leitura"), "rotulo"))
        self.leitura = LeituraDosDedos([t(f"dedo.{i}") for i in range(5)],
                                       (t("dedo.esticado"), t("dedo.dobrado"), t("dedo.pinca"), t("dedo.sem")))
        c.addWidget(self.leitura)
        self.apagar = botao(t("gestos.apagar"), self._apagar, "perigo", "lixeira", "#e79a8b")
        c.addWidget(self.apagar)
        c.addStretch(1)

        self.testar = botao(t("gestos.testar"), self.alternar_teste, "principal", "camera")
        rodape = coluna(10)
        rodape.addWidget(self.testar)
        self.lateral(conteudo, rodape)

    def escolher_gesto(self, gesto: str) -> None:
        self.gesto = gesto
        proprio = ponte.proprio_por_id(self.controle.config, gesto)
        self.palco.definir_gesto(gesto, do_modelo(proprio.modelo)[0] if proprio else None)
        self.atualizar()
        self.faixa.mostrar(gesto)

    def escolher_perfil(self, perfil: str) -> None:
        if perfil is None or perfil == self.perfil:
            return
        self.perfil = perfil
        if self.testando:
            self.controle.motor.fixar_perfil(perfil)
        self.atualizar()

    def _ids(self) -> list[str]:
        return [g.id for g in GESTOS] + [g.id for g in self.controle.config.gestos_proprios]

    def atualizar(self) -> None:
        config = self.controle.config
        self._montando = True
        if self.perfil not in (p.id for p in config.perfis):
            self.perfil = config.perfis[0].id
        ids = self._ids()
        if self.gesto not in ids:
            self.gesto = "deslizar_direita"
            self.palco.definir_gesto(self.gesto)
        self.perfis.preencher(config.perfis, self.perfil)
        self.faixa.preencher(ids, config.gestos_proprios)
        self.faixa.marcar(self.gesto, {
            g: g in ponte.FIXOS or bool(ponte.resolver(config, self.perfil, g).ligado) for g in ids})

        proprio = ponte.proprio_por_id(config, self.gesto)
        self.titulo.setText(nome_gesto(self.gesto, config.gestos_proprios))
        self.nome.setVisible(bool(proprio))
        self.apagar.setVisible(bool(proprio))
        if proprio and not self.nome.hasFocus():
            self.nome.setText(proprio.nome)
        fixo = self.gesto in ponte.FIXOS
        self.bloco.setVisible(not fixo)
        self.fixo.setVisible(fixo)
        if fixo:
            self._atualizar_fixo(config.ajustes)
        else:
            self._atualizar_opcoes(config)
        self._mostrar_teste()
        self._ajustar_espaco()
        self._montando = False

    def _atualizar_fixo(self, ajustes) -> None:
        self.texto_fixo.setText(t(f"gestos.fixo.{self.gesto}"))
        self.velocidade.setVisible(self.gesto == "mover")
        self.suavidade.setVisible(self.gesto == "mover")
        self.pinca.setVisible(self.gesto in ("clique", "direito"))
        self.velocidade.definir(ajustes.velocidade_cursor)
        self.suavidade.definir(ajustes.suavidade)
        self.pinca.definir(ajustes.sensibilidade_pinca)

    def _atualizar_opcoes(self, config) -> None:
        opcoes = ponte.resolver(config, self.perfil, self.gesto)
        perfil = ponte.perfil_por_id(config, self.perfil)
        self.ligado.definir(bool(opcoes.ligado))
        self.titulo_acao.setText(t("gestos.acao", perfil=perfil.nome))
        nome = nome_acao(opcoes.acao)
        self.acao.setText(self.acao.fontMetrics().elidedText(nome, Qt.ElideRight, 190))
        self.acao.setToolTip(nome)
        self.acao.setAccessibleName(f"{self.titulo_acao.text()}: {nome}")
        trocar_icone(self.acao, icone_acao(opcoes.acao), CIANO)
        proprios = ponte.personalizados(config, self.perfil, self.gesto)
        geral = self.perfil == config.perfis[0].id
        chave = "geral" if geral else "proprio" if proprios else "igual"
        self.origem.setText(t(f"gestos.origem.{chave}"))
        self.origem.setProperty("papel", "cobre" if proprios else "pequeno")
        self.origem.style().polish(self.origem)
        self.voltar.setVisible(bool(proprios))
        self.confirmacao.definir(opcoes.confirmacao_ms)
        self.sensibilidade.definir(opcoes.sensibilidade)
        self.intervalo.definir(opcoes.intervalo_ms)
        self._listar_por_perfil(config)
        continuo = ponte.continuo(self.gesto)
        self.confirmacao.setVisible(not continuo)
        self.intervalo.setVisible(not continuo)
        for controle in (self.confirmacao, self.sensibilidade, self.intervalo):
            controle.setEnabled(bool(opcoes.ligado))

    def _listar_por_perfil(self, config) -> None:
        linhas = []
        for perfil in config.perfis:
            opcoes = ponte.resolver(config, perfil.id, self.gesto)
            acao = nome_acao(opcoes.acao) if opcoes.ligado else t("gestos.desligado")
            linhas.append((perfil.id, perfil.nome, acao))
        if linhas != self._assinatura:
            self._assinatura = linhas
            for b in self._grupo_perfis.buttons():
                self._grupo_perfis.removeButton(b)
            limpar(self._por_perfil)
            anterior = self.intervalo.controle
            for pid, nome, acao in linhas:
                b = botao("", lambda p=pid: self.escolher_perfil(p), "item")
                b.setCheckable(True)
                b.setProperty("perfil", pid)
                b.setMinimumHeight(54)
                b.setText("\n".join(b.fontMetrics().elidedText(x, Qt.ElideRight, 205) for x in (nome, acao)))
                b.setToolTip(f"{nome}: {acao}")
                b.setAccessibleName(f"{nome}: {acao}")
                self._grupo_perfis.addButton(b)
                self._por_perfil.addWidget(b)
                self.setTabOrder(anterior, b)
                anterior = b
            self.setTabOrder(anterior, self.outro)
        for b in self._grupo_perfis.buttons():
            b.setChecked(b.property("perfil") == self.perfil)

    def _mudar(self, adiar: bool = False, **campos) -> None:
        if not self._montando:
            self.controle.alterar(lambda c: ponte.ajustar_gesto(c, self.perfil, self.gesto, **campos), adiar)

    def _voltar(self) -> None:
        self.controle.alterar(lambda c: ponte.voltar_ao_geral(c, self.perfil, self.gesto))
        self.acao.setFocus()

    def _editar_acao(self) -> None:
        config = self.controle.config
        atual = ponte.resolver(config, self.perfil, self.gesto).acao
        editor = EditorDeAcao(self, nome_gesto(self.gesto, config.gestos_proprios), atual, ponte.continuo(self.gesto),
                             self.gesto)
        editor.escolhida.connect(lambda acao: self._mudar(acao=acao))
        editor.abrir()

    def _outro_programa(self) -> None:
        EscolherPrograma(self, self.usar_programa, []).abrir()

    def usar_programa(self, exe: str) -> None:
        config = self.controle.config
        exe = exe.lower()
        perfil = ponte.perfil_do_programa(config, exe)
        if perfil == config.perfis[0].id:
            if len(config.perfis) >= ponte.MAX_PERFIS:
                self.janela.avisar(t("perfis.limite", limite=ponte.MAX_PERFIS), erro=True)
                return
            novo = ponte.novo_perfil(config, nome_programa(exe), [exe])
            self.controle.alterar(lambda c: c.perfis.append(novo))
            perfil = novo.id
        self.escolher_perfil(perfil)
        self._editar_acao()

    def _renomear(self) -> None:
        nome = self.nome.text().strip()
        proprio = ponte.proprio_por_id(self.controle.config, self.gesto)
        if proprio and nome and nome != proprio.nome:
            def mudar(config):
                ponte.proprio_por_id(config, self.gesto).nome = nome
            self.controle.alterar(mudar)

    def _apagar(self) -> None:
        gesto = self.gesto
        nome = nome_gesto(gesto, self.controle.config.gestos_proprios)

        def apagar():
            def mudar(config):
                config.gestos_proprios = [g for g in config.gestos_proprios if g.id != gesto]
                for perfil in config.perfis:
                    perfil.gestos.pop(gesto, None)
            self.gesto = "deslizar_direita"
            self.palco.definir_gesto(self.gesto)
            self.controle.alterar(mudar)

        confirmar(self, t("gestos.apagar"), t("gestos.apagar.texto", nome=nome), t("geral.apagar"), apagar, perigo=True)

    def _gravar(self) -> None:
        if not ponte.cabe_mais_um_gesto(self.controle.config):
            self.janela.avisar(t("gravar.limite", limite=ponte.MAX_GESTOS_PROPRIOS), erro=True)
            return
        self._encerrar_teste()
        folha = GravarGesto(self, self.controle)
        folha.salvo.connect(self._gesto_gravado)
        folha.abrir()

    def _gesto_gravado(self, gesto: str) -> None:
        self.perfil = self.controle.config.perfis[0].id
        self.escolher_gesto(gesto)
        nome = nome_gesto(gesto, self.controle.config.gestos_proprios)
        if gesto not in ponte.EXTRAS:
            self.janela.avisar(t("gravar.salvo", nome=nome))
        self.acao.setFocus()
        self._editar_acao()

    def alternar_teste(self) -> None:
        if self.testando:
            self._encerrar_teste()
        else:
            self.testando = True
            self.controle.entrar_simulacao(self, self.perfil)
        self._mostrar_teste()

    def _encerrar_teste(self) -> None:
        if self.testando:
            self.testando = False
            self.controle.sair_simulacao(self)
            self._mostrar_teste()

    def _mostrar_teste(self) -> None:
        self.testar.setText(t("gestos.parar_teste" if self.testando else "gestos.testar"))
        trocar_icone(self.testar, "fechar" if self.testando else "camera", "#07141b")
        self.dica.setText(t("gestos.testando") if self.testando else dica_gesto(self.gesto))
        self.dica.setProperty("papel", "cobre" if self.testando else "apagado")
        self.dica.style().polish(self.dica)

    def _ao_disparar(self, disparo: Disparo) -> None:
        if not self.isVisible():
            return
        nome = nome_gesto(disparo.gesto, self.controle.config.gestos_proprios)
        acao = nome if disparo.gesto in ponte.FIXOS or disparo.acao == Acao() else nome_acao(disparo.acao)
        self.palco.definir_legenda(t("gestos.reconhecido", acao=acao))
        self._mostrar_disparo.start()

    def receber(self, estado: Estado) -> None:
        self.palco.definir_estado(estado)
        viva = estado.situacao is Situacao.ATIVO and estado.maos
        proprio = ponte.proprio_por_id(self.controle.config, self.gesto)
        ideal = do_modelo(proprio.modelo)[1] if proprio else extensao(self.gesto)
        if viva:
            mao = next((m for m in estado.maos if m.dominante), estado.maos[0])
            pinca = EM_USO[estado.gesto] if estado.gesto in ("clique", "direito") else ()
            self.leitura.definir(mao.dedos, ideal, pinca)
        else:
            mao = None
            self.leitura.definir(None, ideal)
        if not self._mostrar_disparo.isActive():
            self.palco.definir_legenda(self._legenda(estado, mao))

    def _legenda(self, estado: Estado, mao) -> str:
        if mao is None:
            return t("gestos.mostrando") if not ponte.proprio_por_id(self.controle.config, self.gesto) \
                else t("modo.dica.sem_mao")
        proprios = self.controle.config.gestos_proprios
        if estado.gesto == self.gesto and self.gesto != "mover":
            return t("gestos.igual")
        if self.gesto == "zoom" and len(estado.maos) < 2:
            return t("gestos.duas_maos")
        if ponte.proprio_por_id(self.controle.config, self.gesto):
            return t("gestos.outro", gesto=nome_gesto(estado.gesto, proprios)) if estado.gesto else ""
        correcao = dica_de_correcao(mao, self.gesto)
        if correcao:
            tipo, dedo = correcao
            return t(f"gestos.corrigir.{tipo}", dedo=t(f"dedo.{dedo}").lower())
        return t("gestos.igual")

    def entrar(self) -> None:
        super().entrar()
        self.faixa.mostrar(self.gesto)

    def sair(self) -> None:
        self._encerrar_teste()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._ajustar_espaco()

    def _ajustar_espaco(self) -> None:
        self.faixa.definir_fileiras(2 if self.height() >= 760 else 1)
        self.perfis.caber_em(self.width() - self.LARGURA_LATERAL - 20 - 268)
