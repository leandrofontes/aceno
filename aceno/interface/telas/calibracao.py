from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStackedWidget, QWidget

from ...contratos import Ajustes, Estado, Situacao
from ...textos import t
from .. import ponte
from ..componentes import LinhaDeslizante, botao, coluna, divisoria, linha, rotulo
from ..mapa_alcance import MapaDeAlcance
from ..palco import Palco
from ..posturas import ancora
from ..tema import APAGADO, CIANO, COBRE, fonte
from .base import Tela

PARADO_S = 2.2
PINCAS = 3
_MINIMO = (0.30, 0.24)


class ContadorDePincas:
    def __init__(self):
        self.total = 0
        self._fechada = False
        self._numero: int | None = None

    def receber(self, estado: Estado) -> bool:
        disparo = estado.ultimo_disparo
        numero = disparo.numero if disparo else 0
        novo = self._numero is not None and numero > self._numero and disparo.gesto == "clique"
        self._numero = numero
        fechada = estado.gesto == "clique" and estado.progresso >= 0.99
        contou = novo or (fechada and not self._fechada and not self._recente(disparo))
        self._fechada = fechada
        if contou:
            self.total += 1
        return contou

    @staticmethod
    def _recente(disparo) -> bool:
        return bool(disparo) and disparo.gesto == "clique" and time.perf_counter() - disparo.instante < 0.8


class Calibracao(Tela):
    def __init__(self, controle, janela, relogio=time.perf_counter):
        super().__init__(controle, janela)
        self._relogio = relogio
        self.fase = "intro"
        self._pontos: list = []
        self._com_ancora = False
        self._cresceu_em = 0.0
        self._limites: list[float] | None = None
        self._area: tuple | None = None
        self._pinca = 50
        self.contador = ContadorDePincas()

        self.centro.addLayout(self.cabecalho(t("calibracao.titulo"), t("calibracao.dica")))
        self.visuais = QStackedWidget()
        self.mapa = MapaDeAlcance()
        self.palco = Palco(gesto="clique", relogio=relogio)
        self.visuais.addWidget(self.mapa)
        self.visuais.addWidget(self.palco)
        self.centro.addWidget(self.visuais, 1)
        self.centro.addSpacing(8)

        conteudo = QWidget()
        c = coluna(12)
        conteudo.setLayout(c)
        self._passos = []
        for i in range(1, 4):
            numero, nome = rotulo(str(i)), rotulo(t(f"calibracao.passo.{i}"))
            numero.setFont(fonte(16, 500, titulo=True))
            numero.setFixedWidth(22)
            numero.setAlignment(Qt.AlignCenter)
            c.addLayout(linha(numero, nome, None))
            self._passos.append((numero, nome))
        c.addWidget(divisoria())
        self.subtitulo = rotulo("", "subtitulo", quebra=True)
        self.texto = rotulo("", "apagado", quebra=True)
        self.recado = rotulo("", "cobre", quebra=True)
        c.addWidget(self.subtitulo)
        c.addWidget(self.texto)
        c.addWidget(self.recado)
        self.pinca = LinhaDeslizante(t("ajustes.pinca"), 0, 100, 5, 50, lambda v: t("geral.porcento", valor=v),
                                     (t("ajustes.pinca.firme"), t("ajustes.pinca.leve")))
        self.pinca.mudou.connect(self._experimentar_pinca)
        c.addWidget(self.pinca)
        c.addStretch(1)

        self.padrao = botao(t("calibracao.padrao"), self._voltar_ao_padrao, "leve", "desfazer")
        self.principal = botao("", self._avancar, "principal")
        self.refazer = botao(t("calibracao.area.refazer"), self._recomecar_area, "", "atualizar")
        self.cancelar = botao(t("geral.cancelar"), self.cancelar_tudo)
        rodape = coluna(10)
        for b in (self.principal, self.refazer, self.cancelar, self.padrao):
            rodape.addWidget(b)
        self.lateral(conteudo, rodape)
        self._mostrar()

    def _ir(self, fase: str) -> None:
        self.fase = fase
        self._mostrar()

    def _mostrar(self) -> None:
        indice = {"intro": 0, "area": 1, "pinca": 2, "fim": 3}[self.fase]
        for i, (numero, nome) in enumerate(self._passos, 1):
            tom = COBRE if i < indice or self.fase == "fim" else CIANO if i == indice else APAGADO
            numero.setStyleSheet(f"color: {tom};")
            nome.setStyleSheet(f"color: {'#ffffff' if i == indice else APAGADO}; "
                               f"font-weight: {500 if i == indice else 400};")
        self.subtitulo.setText(t(f"calibracao.{self.fase}.titulo"))
        self.texto.setText(t(f"calibracao.{self.fase}.texto"))
        self.recado.setText("")
        self.visuais.setCurrentWidget(self.palco if self.fase == "pinca" else self.mapa)
        self.pinca.setVisible(self.fase == "pinca")
        self.refazer.setVisible(self.fase == "area")
        self.cancelar.setVisible(self.fase != "intro")
        ajustes = self.controle.config.ajustes
        self.padrao.setVisible(self.fase == "intro" and tuple(ajustes.area) != tuple(Ajustes().area))
        self.principal.setText(t({"intro": "calibracao.comecar", "area": "calibracao.area.pronto",
                                  "pinca": "calibracao.pinca.pular", "fim": "calibracao.salvar"}[self.fase]))
        if self.fase == "intro":
            self.mapa.recomecar()
            self.mapa.area = tuple(ajustes.area)
            self.mapa.legenda = t("calibracao.atual")
        elif self.fase == "fim":
            self.mapa.recomecar()
            self.mapa.area = self._area
            self.mapa.legenda = ""
        self.mapa.update()

    def _avancar(self) -> None:
        if self.fase == "intro":
            self._pinca = self.controle.config.ajustes.sensibilidade_pinca
            self.pinca.definir(self._pinca)
            self.controle.entrar_simulacao(self)
            self._recomecar_area()
            self._ir("area")
        elif self.fase == "area":
            self._fechar_area()
        elif self.fase == "pinca":
            self._ir("fim")
        else:
            self._salvar()

    def _recomecar_area(self) -> None:
        self._pontos.clear()
        self._com_ancora = False
        self._limites = None
        self.mapa.recomecar()
        self.mapa.area = None
        self.mapa.legenda = t("modo.dica.sem_mao")

    def _fechar_area(self) -> None:
        try:
            self._area = ponte.calcular_area(self._pontos)
        except ValueError:
            self.recado.setText(t("calibracao.area.pequeno"))
            return
        self.contador = ContadorDePincas()
        self._ir("pinca")
        self._contar()

    def _experimentar_pinca(self, valor: int) -> None:
        self._pinca = valor
        config = self.controle.copia()
        config.ajustes.sensibilidade_pinca = valor
        self.controle.motor.aplicar(config)

    def _salvar(self) -> None:
        self.controle.ajustar(area=self._area, sensibilidade_pinca=self._pinca)
        self._terminar()
        self.janela.avisar(t("calibracao.salva"))

    def cancelar_tudo(self) -> None:
        if self.fase == "intro":
            return
        self.controle.motor.aplicar(self.controle.config)
        self._terminar()

    def _terminar(self) -> None:
        self.controle.sair_simulacao(self)
        self._ir("intro")

    def _voltar_ao_padrao(self) -> None:
        self.controle.ajustar(area=Ajustes().area)
        self._mostrar()

    def receber(self, estado: Estado) -> None:
        mao = None
        if estado.situacao is Situacao.ATIVO and estado.maos:
            mao = next((m for m in estado.maos if m.dominante), estado.maos[0])
        if self.fase == "area":
            if mao and mao.ancora and not self._com_ancora:
                self._recomecar_area()
                self._com_ancora = True
            if mao and self._com_ancora and not mao.ancora:
                self.mapa.legenda = t("calibracao.area.abra")
                return
            self.mapa.definir_mao(mao, estado.proporcao)
            self._acompanhar(mao, estado)
        elif self.fase == "pinca":
            self.palco.definir_estado(estado)
            if self.contador.receber(estado):
                self._contar()
        else:
            self.mapa.mostrar_exemplo(self._relogio())

    def _acompanhar(self, mao, estado: Estado) -> None:
        if mao is None:
            chave = "modo.dica.sem_mao" if estado.situacao is Situacao.ATIVO else f"situacao.{estado.situacao.value}"
            self.mapa.legenda = t(chave, perfil="") if estado.situacao is not Situacao.ATIVO else t(chave)
            return
        self.mapa.legenda = ""
        agora = self._relogio()
        x, y = ancora(mao)
        self._pontos.append((x, y))
        del self._pontos[:-3000]
        if self._limites is None:
            self._limites = [x, y, x, y]
            self._cresceu_em = agora
        e, c, d, b = self._limites
        if x < e - 0.012 or y < c - 0.012 or x > d + 0.012 or y > b + 0.012:
            self._cresceu_em = agora
            self._limites = [min(e, x), min(c, y), max(d, x), max(b, y)]
        e, c, d, b = self._limites
        meio_x, meio_y = _MINIMO[0] / 2, _MINIMO[1] / 2
        cx, cy = (e + d) / 2, (c + b) / 2
        largo, alto = d - e >= _MINIMO[0], b - c >= _MINIMO[1]
        self.mapa.passeio = (e, c, d, b)
        self.mapa.lados = (largo and cx - e >= meio_x, alto and cy - c >= meio_y,
                           largo and d - cx >= meio_x, alto and b - cy >= meio_y)
        parado = agora - self._cresceu_em
        self.mapa.progresso = min(1.0, max(0.0, parado - 0.6) / PARADO_S) if all(self.mapa.lados) else 0.0
        if self.mapa.progresso >= 1.0:
            self._fechar_area()

    def _contar(self) -> None:
        n = min(PINCAS, self.contador.total)
        self.recado.setText(t("calibracao.pinca.contagem", n=n))
        self.palco.definir_legenda(t("calibracao.pinca.contagem", n=n))
        if n:
            self.palco.piscar()
        if n >= PINCAS:
            self._ir("fim")

    def entrar(self) -> None:
        self._mostrar()

    def atualizar(self) -> None:
        if self.fase == "intro":
            self._mostrar()

    def sair(self) -> None:
        self.cancelar_tudo()
