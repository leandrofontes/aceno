from __future__ import annotations

import json
import logging
import math
import ntpath
import os
import re
import secrets
import tempfile
import time
import unicodedata
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any, Callable, Optional, Sequence
from urllib.parse import urlsplit

from ..contratos import (
    VERSAO_CONFIG,
    Acao,
    Ajustes,
    Config,
    ConfigGesto,
    GestoProprio,
    Perfil,
    TipoAcao,
)
from .gestos_proprios import DIMENSOES
from .perfis import CONFIGURAVEIS, GERAL, de_fabrica, perfis_de_fabrica
from .teclas import ler_atalho, ler_par, ler_sequencia

logger = logging.getLogger(__name__)

FORMATO_PERFIL = "aceno-perfil"
MAX_CONFIG = 10_000_000
MAX_PERFIL = 3_000_000
MAX_NOME = 60
MAX_VALOR = 1000
MAX_ITENS = 100
MAX_GESTOS_PROPRIOS = 100
MAX_PERFIS = 100
ESPERA_OCUPADO = 2.0
MAX_VETORES = 20
POSICOES = ("superior_esquerdo", "superior_direito", "inferior_esquerdo", "inferior_direito")
_ID = re.compile(r"[a-z0-9_-]{1,40}")
_ID_PROPRIO = re.compile(r"proprio_[0-9a-f]{8}")
_CONTINUAS = frozenset({TipoAcao.ROLAGEM, TipoAcao.ZOOM, TipoAcao.VOLUME, TipoAcao.RODA, TipoAcao.TECLAS})
_por_guardar: set[Path] = set()


def caminho_padrao() -> Path:
    base = os.environ.get("APPDATA")
    return (Path(base) if base else Path.home() / ".config") / "Aceno" / "config.json"


def config_padrao() -> Config:
    return Config(perfis=perfis_de_fabrica())


def _booleano(v: Any) -> bool:
    if not isinstance(v, bool):
        raise ValueError("esperava verdadeiro ou falso")
    return v


def _inteiro(minimo: int, maximo: int) -> Callable[[Any], int]:
    def validar(v: Any) -> int:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v != int(v):
            raise ValueError("esperava um número inteiro")
        if not minimo <= v <= maximo:
            raise ValueError(f"fora de {minimo}..{maximo}")
        return int(v)
    return validar


def _opcao(*opcoes: str) -> Callable[[Any], str]:
    def validar(v: Any) -> str:
        if v not in opcoes:
            raise ValueError("opção desconhecida")
        return v
    return validar


def _numero(v: Any, limite: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > limite:
        raise ValueError("número inválido")
    return float(v)


def _texto(v: Any, maximo: int) -> str:
    if not isinstance(v, str) or len(v) > maximo or any(ord(c) < 32 for c in v):
        raise ValueError("texto inválido")
    return v


def _sem_controle(v: str) -> str:
    return "".join(" " if unicodedata.category(c) in ("Cc", "Cs", "Zl", "Zp") else c for c in v).strip()


def _nome(v: Any) -> str:
    if not isinstance(v, str) or len(v) > MAX_VALOR:
        raise ValueError("nome inválido")
    v = " ".join(_sem_controle(v).split())
    if not 1 <= len(v) <= MAX_NOME:
        raise ValueError("nome vazio ou longo demais")
    return v


def _area(v: Any) -> tuple[float, float, float, float]:
    if not isinstance(v, (list, tuple)) or len(v) != 4:
        raise ValueError("área inválida")
    e, t, d, b = (_numero(n, 1.0) for n in v)
    if min(e, t) < 0.0 or d - e < 0.1 or b - t < 0.1:
        raise ValueError("área inválida")
    return e, t, d, b


_AJUSTES: dict[str, Callable[[Any], Any]] = {
    "camera": _inteiro(0, 63),
    "mao_dominante": _opcao("direita", "esquerda"),
    "velocidade_cursor": _inteiro(0, 100),
    "suavidade": _inteiro(0, 100),
    "sensibilidade_pinca": _inteiro(0, 100),
    "area": _area,
    "posicao_indicador": _opcao(*POSICOES),
    **{nome: _booleano for nome in (
        "iniciar_ligado", "iniciar_com_windows", "mostrar_indicador", "mao_3d",
        "procurar_atualizacao", "tutorial_visto", "aviso_bandeja_visto", "inverter_rolagem")},
}
_CAMPOS_GESTO: dict[str, Callable[[Any], Any]] = {
    "ligado": _booleano,
    "confirmacao_ms": _inteiro(0, 1000),
    "sensibilidade": _inteiro(10, 100),
    "intervalo_ms": _inteiro(0, 3000),
}


def validar_destino(valor: str, *, importado: bool = False) -> str:
    valor = _texto(valor, MAX_VALOR).strip()
    partes = urlsplit(valor)
    if partes.scheme.lower() in ("http", "https"):
        if not partes.hostname or any(c.isspace() for c in valor) or '"' in valor:
            raise ValueError("endereço inválido")
        return valor
    letra, resto = ntpath.splitdrive(valor.replace("/", "\\"))
    local = re.fullmatch(r"[A-Za-z]:", letra) is not None
    dispositivo = letra.startswith("\\\\.")
    if not letra or dispositivo or resto[:1] != "\\" or (importado and not local) or ":" in resto:
        raise ValueError("caminho inválido")
    return valor


def _acao(dados: Any, gesto_id: str, importado: bool) -> Acao:
    if not isinstance(dados, dict):
        raise ValueError("ação inválida")
    tipo = TipoAcao(dados.get("tipo"))
    gesto = CONFIGURAVEIS.get(gesto_id)
    continuo = gesto is not None and gesto.continuo
    if tipo is not TipoAcao.NENHUMA and (tipo in _CONTINUAS) != continuo:
        raise ValueError("ação não combina com o gesto")
    valor = _texto(dados.get("valor", ""), MAX_VALOR)
    if tipo is TipoAcao.ATALHO:
        ler_atalho(valor)
    elif tipo is TipoAcao.SEQUENCIA:
        ler_sequencia(valor)
    elif tipo is TipoAcao.TECLAS:
        ler_par(valor)
    elif tipo is TipoAcao.ABRIR:
        valor = validar_destino(valor, importado=importado)
    else:
        valor = ""
    return Acao(tipo, valor)


class _Leitor:
    def __init__(self, estrito: bool) -> None:
        self.estrito = estrito

    def tentar(self, onde: str, funcao: Callable[[], Any], padrao: Any = None) -> Any:
        try:
            return funcao()
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as erro:
            if self.estrito:
                raise ValueError(f"{onde}: {erro}") from erro
            logger.warning("Configuração ignorada em %s: %s", onde, erro)
            return padrao

    def lista(self, dados: Any, onde: str, maximo: Optional[int] = MAX_ITENS, itens: str = "itens") -> list:
        def validar() -> list:
            if not isinstance(dados, list):
                raise ValueError("esperava uma lista")
            if self.estrito and maximo is not None and len(dados) > maximo:
                raise ValueError(f"mais de {maximo} {itens}")
            return dados[:maximo]
        return self.tentar(onde, validar, [])

    def gesto(self, dados: Any, gesto_id: str) -> ConfigGesto:
        if not isinstance(dados, dict):
            raise ValueError("gesto inválido")
        cfg = ConfigGesto()
        for campo, validar in _CAMPOS_GESTO.items():
            valor = dados.get(campo)
            if valor is not None:
                setattr(cfg, campo, self.tentar(f"{gesto_id}.{campo}", lambda: validar(valor)))
        if dados.get("acao") is not None:
            cfg.acao = self.tentar(
                f"{gesto_id}.acao", lambda: _acao(dados["acao"], gesto_id, self.estrito))
        return cfg

    def perfil(self, dados: Any) -> Perfil:
        if not isinstance(dados, dict):
            raise ValueError("perfil inválido")
        id_ = dados.get("id")
        if not isinstance(id_, str) or not _ID.fullmatch(id_):
            raise ValueError("id inválido")
        perfil = Perfil(id_, self.tentar("nome", lambda: _nome(dados.get("nome")), id_))
        for exe in self.lista(dados.get("programas", []), "programas"):
            nome = self.tentar("programa", lambda: _programa(exe))
            if nome and nome not in perfil.programas:
                perfil.programas.append(nome)
        gestos = dados.get("gestos", {})
        if not isinstance(gestos, dict):
            raise ValueError("gestos inválidos")
        if self.estrito and len(gestos) > MAX_GESTOS_PROPRIOS + len(CONFIGURAVEIS):
            raise ValueError(f"mais de {MAX_GESTOS_PROPRIOS} gestos próprios")
        for gesto_id, cfg in gestos.items():
            if gesto_id not in CONFIGURAVEIS and not _ID_PROPRIO.fullmatch(gesto_id):
                self.tentar("gestos", lambda: _recusar(f"gesto desconhecido {gesto_id[:40]!r}"))
                continue
            lido = self.tentar(gesto_id, lambda: self.gesto(cfg, gesto_id))
            if lido is not None:
                perfil.gestos[gesto_id] = lido
        return perfil


def _recusar(motivo: str) -> None:
    raise ValueError(motivo)


def _programa(v: Any) -> str:
    v = _texto(v, 260).strip().lower()
    if not v or any(c in v for c in '\\/:*?"<>|'):
        raise ValueError("nome de programa inválido")
    return v


def _proprio(dados: Any, leitor: _Leitor) -> GestoProprio:
    if not isinstance(dados, dict):
        raise ValueError("gesto próprio inválido")
    id_, modelo = dados.get("id"), dados.get("modelo")
    if not isinstance(id_, str) or not _ID_PROPRIO.fullmatch(id_):
        raise ValueError("id inválido")
    if not isinstance(modelo, list) or not 1 <= len(modelo) <= MAX_VETORES:
        raise ValueError("modelo inválido")
    vetores = []
    for v in modelo:
        if not isinstance(v, list) or len(v) != DIMENSOES:
            raise ValueError("modelo inválido")
        vetores.append([_numero(n, 20.0) for n in v])
    nome = leitor.tentar("nome", lambda: _nome(dados.get("nome")), id_)
    return GestoProprio(id_, nome, vetores)


def _montar(dados: Any) -> Config:
    if not isinstance(dados, dict):
        raise ValueError("a configuração não é um objeto")
    leitor = _Leitor(estrito=False)
    config = config_padrao()

    ajustes = dados.get("ajustes")
    if isinstance(ajustes, dict):
        for campo in fields(Ajustes):
            if campo.name in ajustes:
                valor = leitor.tentar(
                    campo.name, lambda: _AJUSTES[campo.name](ajustes[campo.name]),
                    getattr(config.ajustes, campo.name))
                setattr(config.ajustes, campo.name, valor)

    for item in leitor.lista(dados.get("gestos_proprios", []), "gestos_proprios", MAX_GESTOS_PROPRIOS):
        proprio = leitor.tentar("gesto próprio", lambda: _proprio(item, leitor))
        if proprio and all(p.id != proprio.id for p in config.gestos_proprios):
            config.gestos_proprios.append(proprio)

    if "perfis" in dados:
        lidos: dict[str, Perfil] = {}
        for item in leitor.lista(dados["perfis"], "perfis", None):
            perfil = leitor.tentar("perfil", lambda: leitor.perfil(item))
            if perfil:
                lidos.setdefault(perfil.id, perfil)
        geral = lidos.pop(GERAL, None) or perfis_de_fabrica()[0]
        config.perfis = [geral, *lidos.values()][:MAX_PERFIS]

    conhecidos = {*CONFIGURAVEIS, *(p.id for p in config.gestos_proprios)}
    for perfil in config.perfis:
        perfil.gestos = {g: cfg for g, cfg in perfil.gestos.items() if g in conhecidos}
    _completar(config.perfis[0], conhecidos)
    return config


def _completar(geral: Perfil, gestos: Sequence[str]) -> None:
    geral.programas = []
    for gesto in gestos:
        cfg = geral.gestos.setdefault(gesto, ConfigGesto())
        for campo, valor in vars(de_fabrica(gesto)).items():
            if getattr(cfg, campo) is None:
                setattr(cfg, campo, valor)


def _ler_json(caminho: Path, limite: int) -> Any:
    with open(caminho, "rb") as arquivo:
        bruto = arquivo.read(limite + 1)
    if len(bruto) > limite:
        raise ValueError("arquivo grande demais")
    try:
        return json.loads(bruto.decode("utf-8-sig"))
    except RecursionError as erro:
        raise ValueError("arquivo inválido") from erro


def _copia(caminho: Path) -> Path:
    return caminho.with_name(caminho.name + ".bak")


def _copiar(caminho: Path) -> None:
    with open(caminho, "rb") as arquivo:
        dados = arquivo.read()
    temporario = caminho.with_name(caminho.name + ".bak.tmp")
    try:
        with open(temporario, "wb") as arquivo:
            arquivo.write(dados)
        _trocar(temporario, _copia(caminho))
    finally:
        temporario.unlink(missing_ok=True)


def _ler_insistindo(caminho: Path) -> Any:
    fim = time.monotonic() + ESPERA_OCUPADO
    while True:
        try:
            return _ler_json(caminho, MAX_CONFIG)
        except FileNotFoundError:
            raise
        except OSError:
            if time.monotonic() >= fim:
                raise
            time.sleep(0.05)


def carregar(caminho: Optional[os.PathLike | str] = None) -> Config:
    caminho = Path(caminho) if caminho is not None else caminho_padrao()
    _por_guardar.discard(caminho)
    try:
        dados = _ler_insistindo(caminho)
        config = _montar(dados)
    except FileNotFoundError:
        return config_padrao()
    except OSError as erro:
        logger.warning("Configuração inacessível: %s", type(erro).__name__)
        _por_guardar.add(caminho)
        return config_padrao()
    except Exception as erro:
        logger.warning("Configuração ilegível, guardada como .bak: %s", type(erro).__name__)
        try:
            _trocar(caminho, _copia(caminho))
        except OSError:
            _por_guardar.add(caminho)
        return config_padrao()
    versao = dados.get("versao")
    if isinstance(versao, int) and versao > VERSAO_CONFIG:
        try:
            _copiar(caminho)
        except OSError:
            _por_guardar.add(caminho)
    return config


def _trocar(origem: os.PathLike | str, destino: Path) -> None:
    for tentativa in range(5):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if tentativa == 4:
                raise
            time.sleep(0.03)


def _gravar(dados: dict, caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(dados, ensure_ascii=False, indent=2, allow_nan=False)
    descritor, temporario = tempfile.mkstemp(dir=caminho.parent, prefix=caminho.name, suffix=".tmp")
    try:
        with os.fdopen(descritor, "w", encoding="utf-8") as arquivo:
            arquivo.write(texto)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        _trocar(temporario, caminho)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise


def _limpar_nome(item: dict) -> dict:
    nome = " ".join(_sem_controle(item["nome"]).split())[:MAX_NOME].strip()
    return {**item, "nome": nome or item["id"]}


def salvar(config: Config, caminho: Optional[os.PathLike | str] = None) -> None:
    caminho = Path(caminho) if caminho is not None else caminho_padrao()
    if caminho in _por_guardar:
        try:
            _copiar(caminho)
        except FileNotFoundError:
            pass
        _por_guardar.discard(caminho)
    dados = asdict(config)
    for lista in ("perfis", "gestos_proprios"):
        dados[lista] = [_limpar_nome(item) for item in dados[lista]]
    _gravar(dados, caminho)


def exportar_perfil(
    perfil: Perfil, proprios: Sequence[GestoProprio], caminho: os.PathLike | str,
) -> None:
    usados = [asdict(g) for g in proprios if g.id in perfil.gestos]
    _gravar({
        "formato": FORMATO_PERFIL, "versao": VERSAO_CONFIG,
        "perfil": _limpar_nome(asdict(perfil)), "gestos_proprios": [_limpar_nome(g) for g in usados],
    }, Path(caminho))


def importar_perfil(caminho: os.PathLike | str) -> tuple[Perfil, list[GestoProprio]]:
    try:
        dados = _ler_json(Path(caminho), MAX_PERFIL)
        if not isinstance(dados, dict) or dados.get("formato") != FORMATO_PERFIL:
            raise ValueError("não é um perfil do Aceno")
        if dados.get("versao") != VERSAO_CONFIG:
            raise ValueError("versão desconhecida")
        leitor = _Leitor(estrito=True)
        perfil = leitor.perfil(dados.get("perfil"))
        proprios = [_proprio(p, leitor) for p in leitor.lista(
            dados.get("gestos_proprios", []), "gestos_proprios", MAX_GESTOS_PROPRIOS, "gestos próprios")]
    except OSError as erro:
        raise ValueError("não foi possível ler o arquivo") from erro
    except (TypeError, KeyError, AttributeError, OverflowError) as erro:
        raise ValueError("arquivo inválido") from erro
    if len({p.id for p in proprios}) != len(proprios):
        raise ValueError("gestos próprios repetidos")
    proprios = [p for p in proprios if p.id in perfil.gestos]

    novos = {p.id: "proprio_" + secrets.token_hex(4) for p in proprios}
    for proprio in proprios:
        proprio.id = novos[proprio.id]
    gestos = {}
    for gesto, cfg in perfil.gestos.items():
        if gesto not in CONFIGURAVEIS and gesto not in novos:
            raise ValueError("falta um gesto próprio usado pelo perfil")
        gestos[novos.get(gesto, gesto)] = cfg
    perfil.gestos = gestos
    perfil.id = "perfil_" + secrets.token_hex(4)
    return perfil, proprios


_APELIDOS = {
    "ctrlleft": "ctrl", "ctrlright": "ctrl", "shiftleft": "shift", "shiftright": "shift",
    "winleft": "win", "winright": "win", "command": "win", "return": "enter", "escape": "esc",
    "prtsc": "printscreen", "prtscr": "printscreen", "prntscrn": "printscreen", "print": "printscreen",
}
_INOFENSIVOS = frozenset(frozenset(a.split("+")) for a in (
    "win+d", "win+tab", "win+up", "win+down", "win+left", "win+right", "win+m",
    "win+shift+s", "win+printscreen", "win+l"))
_ENTER = frozenset(map(frozenset, (("ctrl", "m"), ("ctrl", "j"))))
_COLAR = frozenset(map(frozenset, (("ctrl", "v"), ("shift", "insert"))))
_MENU_INICIAR = frozenset(("ctrl", "esc"))


def acoes_perigosas(perfil: Perfil) -> list[tuple[str, Acao]]:
    acoes = [(gesto, cfg.acao) for gesto, cfg in perfil.gestos.items() if cfg.acao is not None]
    abre = any(_abre_algo(a) for _, acao in acoes for a in _separar(acao))
    return [(gesto, acao) for gesto, acao in acoes
            if any(_comanda(a) or (abre and _digita(a)) for a in _separar(acao))]


def _separar(acao: Acao) -> list[Acao]:
    if acao.tipo is not TipoAcao.TECLAS:
        return [acao]
    return [Acao(TipoAcao.ATALHO, valor) for valor in acao.valor.split(", ")]


def _teclas(acao: Acao) -> frozenset[str]:
    try:
        return frozenset(_APELIDOS.get(t, t) for t in ler_atalho(acao.valor))
    except ValueError:
        return frozenset()


def _abre_algo(acao: Acao) -> bool:
    if acao.tipo in (TipoAcao.ABRIR, TipoAcao.SEQUENCIA):
        return True
    teclas = _teclas(acao) if acao.tipo is TipoAcao.ATALHO else frozenset()
    return ("win" in teclas and teclas not in _INOFENSIVOS) or _MENU_INICIAR <= teclas


def _comanda(acao: Acao) -> bool:
    if _abre_algo(acao):
        return True
    teclas = _teclas(acao) if acao.tipo is TipoAcao.ATALHO else frozenset()
    return "enter" in teclas or teclas in _ENTER


def _digita(acao: Acao) -> bool:
    if acao.tipo is not TipoAcao.ATALHO:
        return False
    teclas = _teclas(acao)
    soltas = teclas - {"shift"}
    return teclas in _COLAR or (
        len(soltas) == 1 and all(len(t) == 1 or t == "space" or re.fullmatch(r"num\d", t) for t in soltas))
