from __future__ import annotations

import math
from enum import Enum
from typing import Optional

from ..contratos import ConfigGesto
from .eventos import Evento, Tipo
from .geometria import Leitura, distancia
from .trilha import TamanhoSuave, TrilhaMao

POSTURA_FIRME = 0.09
FALHA_TOLERADA = 0.15
CALMA_INICIAL = 0.06
CALMA_AO_CHEGAR = 0.30
RAIO_AO_CHEGAR = 0.06
TREMOR = 0.010
VOLTA_DA_MAO = 0.40
CALMA_APOS_DESLIZAR = 0.20
CALMA_APOS_ROLAR = 0.50
RAIO_CALMA = 0.12
RAIO_CALMA_LONGA = 0.18
JANELA_DESLIZAR = 0.40
JANELA_ROLAR = 0.60
TRAVA_HORIZONTAL = 0.35
TRAVA_VERTICAL = 0.30
DOMINA_HORIZONTAL = 1.3
DOMINA_VERTICAL = 1.6
QUEDA = 8.0
CONFERIR_QUEDA = 0.09
PASSO_ROLAGEM = 0.03
INICIO_ZOOM = 0.25
PASSO_ZOOM = 0.03
SALTO_ZOOM = 1.2


def distancia_deslizar(sensibilidade: int) -> float:
    if sensibilidade <= 50:
        return 0.8 + 0.45 * (50 - sensibilidade) / 40
    return 0.8 - 0.35 * (sensibilidade - 50) / 50


def _firmeza(cfg: ConfigGesto) -> float:
    return max(POSTURA_FIRME, (cfg.confirmacao_ms or 0) / 1000.0)


class _Fase(Enum):
    ESPERA = "espera"
    PRONTO = "pronto"
    HORIZONTAL = "horizontal"
    DISPAROU = "disparou"
    DESCENDO = "descendo"
    ROLANDO = "rolando"


class ModoTela:
    def __init__(self, gestos: dict[str, ConfigGesto]) -> None:
        self.gestos = gestos
        self._disparos: dict[str, float] = {}
        self._zerar()

    def _zerar(self) -> None:
        self._fase = _Fase.ESPERA
        self._desde: Optional[float] = None
        self._visto = 0.0
        self._chegando = False
        self._trilha = TrilhaMao()
        self._y_rolado = 0.0
        self._travou_em = 0.0
        self._ultimo_lado = 0
        self._volta: str = ""
        self._calma = CALMA_INICIAL
        self.gesto = ""

    @property
    def em_andamento(self) -> bool:
        return self._fase in (_Fase.ROLANDO, _Fase.HORIZONTAL)

    def encerrar(self) -> list[Evento]:
        fim = [Evento(Tipo.CONTINUO_FIM, "rolar")] if self._fase is _Fase.ROLANDO else []
        self._zerar()
        return fim

    def ausente(self, agora: float) -> list[Evento]:
        if self._desde is not None and agora - self._visto > FALHA_TOLERADA:
            return self.encerrar()
        return []

    def processar(self, leitura: Leitura, agora: float, chegando: bool = False) -> list[Evento]:
        saida = self.ausente(agora)
        self._chegando = self._chegando or chegando
        if self._desde is None:
            self._desde = agora
        self._visto = agora
        ponto = leitura.dois_dedos[0], leitura.nos_dos_dedos[1]
        self._trilha.seguir(agora, ponto, leitura.tamanho)

        if self._fase in (_Fase.DESCENDO, _Fase.ROLANDO) and self._caindo():
            if self._fase is _Fase.ROLANDO:
                saida.append(Evento(Tipo.CONTINUO_FIM, "rolar"))
            self._fase, self._calma, self.gesto = _Fase.DISPAROU, CALMA_APOS_DESLIZAR, ""
            return saida
        if self._fase is _Fase.DESCENDO and agora - self._travou_em >= CONFERIR_QUEDA - 1e-6:
            saida += self._comecar_a_rolar()
        if self._fase is _Fase.ROLANDO:
            return saida + self._rolar()
        if self._volta and self._parada(CALMA_INICIAL, RAIO_CALMA):
            saida += self._disparar(self._volta, agora)
        if self._fase is _Fase.ESPERA:
            self._armar(leitura, agora)
        elif self._fase in (_Fase.DISPAROU, _Fase.HORIZONTAL):
            if self._parada(self._calma, RAIO_CALMA_LONGA):
                self._recomecar()
        if self._fase is _Fase.PRONTO:
            saida += self._escolher_eixo(agora)
        if self._fase is _Fase.HORIZONTAL:
            saida += self._deslizar(agora)
        return saida

    def _parada(self, janela: float, raio: float) -> bool:
        return self._trilha.parada_por(janela, raio)

    def _recomecar(self) -> None:
        self._trilha.recomecar()
        self._fase = _Fase.PRONTO
        self._calma = CALMA_INICIAL
        self._volta = ""
        self.gesto = ""

    def _ligado(self, gesto: str) -> bool:
        return bool(self.gestos[gesto].ligado)

    def _armar(self, leitura: Leitura, agora: float) -> None:
        if not leitura.inteira:
            self._chegando = True
            return
        calma, raio = CALMA_INICIAL, RAIO_CALMA
        if self._chegando:
            calma, raio = CALMA_AO_CHEGAR, max(RAIO_AO_CHEGAR, TREMOR / leitura.tamanho)
        if agora - self._desde >= POSTURA_FIRME - 1e-6 and self._parada(calma, raio):
            self._chegando = False
            self._recomecar()

    def _confirmado(self, gesto: str, agora: float) -> bool:
        return agora - self._desde >= _firmeza(self.gestos[gesto]) - 1e-6

    def _escolher_eixo(self, agora: float) -> list[Evento]:
        dx, dy = self._trilha.deslocamento(JANELA_DESLIZAR)
        if abs(dx) >= TRAVA_HORIZONTAL and abs(dx) >= DOMINA_HORIZONTAL * abs(dy):
            gesto = "deslizar_direita" if dx > 0 else "deslizar_esquerda"
            self._fase = _Fase.HORIZONTAL if self._confirmado(gesto, agora) else _Fase.DISPAROU
            self._calma = CALMA_APOS_DESLIZAR
            return []
        dx, dy = self._trilha.deslocamento(JANELA_ROLAR)
        if (
            self._ligado("rolar")
            and abs(dy) >= TRAVA_VERTICAL
            and abs(dy) >= DOMINA_VERTICAL * abs(dx)
        ):
            if not self._confirmado("rolar", agora):
                self._fase, self._calma = _Fase.DISPAROU, CALMA_APOS_DESLIZAR
                return []
            self._y_rolado = self._trilha.y
            if dy < 0:
                return self._comecar_a_rolar()
            self._fase, self._travou_em = _Fase.DESCENDO, agora
        return []

    def _comecar_a_rolar(self) -> list[Evento]:
        self._fase = _Fase.ROLANDO
        self._calma = CALMA_APOS_ROLAR
        self.gesto = "rolar"
        return [Evento(Tipo.CONTINUO_INICIO, "rolar")]

    def _caindo(self) -> bool:
        return self._trilha.velocidade(0.06) >= QUEDA and self._trilha.deslocamento(0.1)[1] > 0

    def _deslizar(self, agora: float) -> list[Evento]:
        dx, _ = self._trilha.deslocamento(JANELA_DESLIZAR)
        gesto = "deslizar_direita" if dx > 0 else "deslizar_esquerda"
        if self._volta or abs(dx) < distancia_deslizar(self.gestos[gesto].sensibilidade or 50):
            return []
        lado = 1 if dx > 0 else -1
        if self._ultimo_lado == -lado:
            self._volta = gesto
            return []
        return self._disparar(gesto, agora)

    def _disparar(self, gesto: str, agora: float) -> list[Evento]:
        cfg = self.gestos[gesto]
        self._volta = ""
        self._ultimo_lado = 1 if gesto == "deslizar_direita" else -1
        self._fase = _Fase.DISPAROU
        espera = (cfg.intervalo_ms or 0) / 1000.0
        oposto = "deslizar_esquerda" if gesto == "deslizar_direita" else "deslizar_direita"
        if (
            not cfg.ligado
            or agora - self._disparos.get(gesto, -math.inf) < espera
            or agora - self._disparos.get(oposto, -math.inf) < VOLTA_DA_MAO
        ):
            return []
        self._disparos[gesto] = agora
        self.gesto = gesto
        return [Evento(Tipo.DISPARO, gesto)]

    def _rolar(self) -> list[Evento]:
        if self._parada(self._calma, RAIO_CALMA_LONGA / 2):
            self._recomecar()
            return [Evento(Tipo.CONTINUO_FIM, "rolar")]
        andou = self._trilha.y - self._y_rolado
        if abs(andou) < PASSO_ROLAGEM:
            return []
        self._y_rolado = self._trilha.y
        return [Evento(Tipo.CONTINUO, "rolar", valor=-andou)]


class ModoZoom:
    def __init__(self, cfg: ConfigGesto) -> None:
        self.cfg = cfg
        self._zerar()

    def _zerar(self) -> None:
        self._desde: Optional[float] = None
        self._visto = 0.0
        self._referencia: Optional[float] = None
        self._ultima = 0.0
        self._tamanho = TamanhoSuave()
        self.ativo = False

    @property
    def ocupado(self) -> bool:
        return self._desde is not None

    def encerrar(self) -> list[Evento]:
        fim = [Evento(Tipo.CONTINUO_FIM, "zoom")] if self.ativo else []
        self._zerar()
        return fim

    def ausente(self, agora: float) -> list[Evento]:
        if self._desde is not None and agora - self._visto > FALHA_TOLERADA:
            return self.encerrar()
        return []

    def processar(self, a: Leitura, b: Leitura, agora: float) -> list[Evento]:
        saida = self.ausente(agora)
        if not self.cfg.ligado:
            return saida
        if self._desde is None:
            self._desde = agora
        self._visto = agora
        tamanho = self._tamanho.atualizar((a.tamanho + b.tamanho) / 2, agora)
        medida = distancia(a.palma, b.palma) / tamanho
        if self._referencia is None or abs(medida - self._ultima) > SALTO_ZOOM:
            self._referencia = medida
        self._ultima = medida
        if agora - self._desde < _firmeza(self.cfg) - 1e-6:
            self._referencia = medida
            return saida
        andou = medida - self._referencia
        if not self.ativo:
            if abs(andou) >= INICIO_ZOOM:
                self.ativo = True
                self._referencia = medida
                saida.append(Evento(Tipo.CONTINUO_INICIO, "zoom"))
            return saida
        if abs(andou) >= PASSO_ZOOM:
            self._referencia = medida
            saida.append(Evento(Tipo.CONTINUO, "zoom", valor=andou))
        return saida
