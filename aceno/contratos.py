from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Protocol

Ponto = tuple[float, float, float]
VERSAO_CONFIG = 1


class Modo(str, Enum):
    SEM_MAO = "sem_mao"
    MOUSE = "mouse"
    TELA = "tela"
    PAUSA = "pausa"


class Situacao(str, Enum):
    PARADO = "parado"
    INICIANDO = "iniciando"
    ATIVO = "ativo"
    PAUSADO = "pausado"
    SEM_CAMERA = "sem_camera"
    ERRO = "erro"


@dataclass(frozen=True)
class Gesto:
    id: str
    dedos: str
    configuravel: bool = True
    continuo: bool = False
    duas_maos: bool = False
    ligado: bool = True


GESTOS: tuple[Gesto, ...] = (
    Gesto("mover", "piman", configuravel=False),
    Gesto("clique", "man", configuravel=False),
    Gesto("direito", "ian", configuravel=False),
    Gesto("deslizar_esquerda", "im"),
    Gesto("deslizar_direita", "im"),
    Gesto("rolar", "im", continuo=True),
    Gesto("zoom", "im", continuo=True, duas_maos=True),
    Gesto("pausa", "", configuravel=False),
    Gesto("joia", "p", ligado=False),
    Gesto("tres_dedos", "ima", ligado=False),
    Gesto("quatro_dedos", "iman", ligado=False),
    Gesto("rock", "in", ligado=False),
)


class TipoAcao(str, Enum):
    NENHUMA = "nenhuma"
    ATALHO = "atalho"
    SEQUENCIA = "sequencia"
    ABRIR = "abrir"
    ROLAGEM = "rolagem"
    ZOOM = "zoom"
    VOLUME = "volume"
    RODA = "roda"
    TECLAS = "teclas"


@dataclass(frozen=True)
class Acao:
    tipo: TipoAcao = TipoAcao.NENHUMA
    valor: str = ""


@dataclass
class ConfigGesto:
    ligado: Optional[bool] = None
    acao: Optional[Acao] = None
    confirmacao_ms: Optional[int] = None
    sensibilidade: Optional[int] = None
    intervalo_ms: Optional[int] = None


@dataclass
class GestoProprio:
    id: str
    nome: str
    modelo: list[list[float]]


@dataclass
class Perfil:
    id: str
    nome: str
    programas: list[str] = field(default_factory=list)
    gestos: dict[str, ConfigGesto] = field(default_factory=dict)


@dataclass
class Ajustes:
    camera: int = 0
    mao_dominante: str = "direita"
    velocidade_cursor: int = 50
    suavidade: int = 50
    sensibilidade_pinca: int = 50
    area: tuple[float, float, float, float] = (0.08, 0.04, 0.92, 0.86)
    iniciar_ligado: bool = True
    iniciar_com_windows: bool = False
    mostrar_indicador: bool = True
    posicao_indicador: str = "inferior_direito"
    mao_3d: bool = False
    procurar_atualizacao: bool = True
    tutorial_visto: bool = False
    aviso_bandeja_visto: bool = False
    inverter_rolagem: bool = False


@dataclass
class Config:
    versao: int = VERSAO_CONFIG
    ajustes: Ajustes = field(default_factory=Ajustes)
    perfis: list[Perfil] = field(default_factory=list)
    gestos_proprios: list[GestoProprio] = field(default_factory=list)


@dataclass(frozen=True)
class MaoLida:
    pontos: tuple[Ponto, ...]
    lado: str
    dedos: tuple[float, float, float, float, float]
    dominante: bool
    ancora: Optional[tuple[float, float]] = None


@dataclass(frozen=True)
class Disparo:
    numero: int
    gesto: str
    acao: Acao
    instante: float
    simulado: bool = False


@dataclass(frozen=True)
class Estado:
    situacao: Situacao = Situacao.PARADO
    mensagem: str = ""
    modo: Modo = Modo.SEM_MAO
    perfil: str = "geral"
    programa: str = ""
    maos: tuple[MaoLida, ...] = ()
    proporcao: float = 16 / 9
    gesto: str = ""
    progresso: float = 0.0
    arrastando: bool = False
    fps: float = 0.0
    pouca_luz: bool = False
    ultimo_disparo: Optional[Disparo] = None
    ultima_falha: Optional[Disparo] = None
    cursor: Optional[tuple[int, int]] = None


class MotorAceno(Protocol):
    def iniciar(self) -> None: ...
    def parar(self) -> None: ...
    def pausar(self, sim: bool) -> None: ...
    def simular(self, sim: bool) -> None:
        pass
    def fixar_perfil(self, perfil_id: Optional[str]) -> None:
        pass
    def aplicar(self, config: Config) -> None:
        pass
    def estado(self) -> Estado:
        pass
