from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .. import NOME, REPOSITORIO, VERSAO

ARQUIVO = f"{NOME}.exe"
LIMITE = 600 * 1024 * 1024
TENTATIVAS, ESPERA_S = 15, 0.4


class SemAtualizacao(Exception):
    pass


@dataclass(frozen=True)
class Versao:
    numero: str
    url: str
    tamanho: int
    sha256: str
    pagina: str


def _numeros(versao: str) -> tuple[int, ...]:
    return tuple(int(parte) for parte in versao.strip().lstrip("vV").split("."))


def mais_nova(candidata: str, atual: str) -> bool:
    return _numeros(candidata) > _numeros(atual)


class _SoHttps(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError("redirecionamento sem https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _abrir(url: str):
    if not url.lower().startswith("https://"):
        raise urllib.error.URLError("sem https")
    pedido = urllib.request.Request(url, headers={"User-Agent": NOME})
    return urllib.request.build_opener(_SoHttps).open(pedido, timeout=20)


def consultar(repositorio: str = REPOSITORIO, atual: str = VERSAO, abrir: Callable = _abrir) -> Versao | None:
    try:
        with abrir(f"https://api.github.com/repos/{repositorio}/releases/latest") as resposta:
            dados = json.load(resposta)
        numero = dados["tag_name"].lstrip("vV")
        if not mais_nova(numero, atual):
            return None
        anexo = next(a for a in dados["assets"] if a["name"] == ARQUIVO)
        algoritmo, _, resumo = (anexo.get("digest") or "").partition(":")
        tamanho = anexo["size"]
        base = f"https://github.com/{repositorio}/"
        if (algoritmo != "sha256" or not re.fullmatch(r"[0-9a-fA-F]{64}", resumo)
                or not isinstance(tamanho, int) or not 0 < tamanho <= LIMITE
                or not anexo["browser_download_url"].startswith(base) or not dados["html_url"].startswith(base)):
            raise ValueError
        return Versao(numero, anexo["browser_download_url"], tamanho, resumo.lower(), dados["html_url"])
    except urllib.error.HTTPError as erro:
        raise SemAtualizacao("atualizar.nenhuma" if erro.code == 404 else "atualizar.github") from None
    except OSError:
        raise SemAtualizacao("atualizar.sem_internet") from None
    except (KeyError, ValueError, StopIteration, TypeError, AttributeError):
        raise SemAtualizacao("atualizar.incompleta") from None


def baixar(versao: Versao, destino, progresso: Callable[[int], None] = lambda _: None, abrir: Callable = _abrir) -> None:
    destino = Path(destino)
    resumo, recebido, pronto = hashlib.sha256(), 0, False
    try:
        with abrir(versao.url) as resposta, open(destino, "wb") as saida:
            while bloco := resposta.read(256 * 1024):
                recebido += len(bloco)
                if recebido > versao.tamanho:
                    raise SemAtualizacao("atualizar.corrompida")
                saida.write(bloco)
                resumo.update(bloco)
                progresso(recebido * 100 // versao.tamanho)
        if recebido != versao.tamanho or resumo.hexdigest() != versao.sha256:
            raise SemAtualizacao("atualizar.corrompida")
        pronto = True
    except PermissionError:
        raise SemAtualizacao("atualizar.sem_permissao") from None
    except OSError:
        raise SemAtualizacao("atualizar.falhou") from None
    finally:
        if not pronto:
            destino.unlink(missing_ok=True)


def _antigo(programa: Path) -> Path:
    return programa.with_name(programa.name + ".antigo")


def instalar(novo, programa) -> None:
    programa, antigo = Path(programa), _antigo(Path(programa))
    antigo.unlink(missing_ok=True)
    os.replace(programa, antigo)
    try:
        os.replace(novo, programa)
    except OSError:
        for _ in range(TENTATIVAS):
            try:
                os.replace(antigo, programa)
                break
            except OSError:
                time.sleep(ESPERA_S)
        raise


def baixar_e_instalar(versao: Versao, progresso: Callable[[int], None], programa=None) -> Path:
    programa = Path(programa or sys.executable)
    novo = programa.with_name(programa.name + ".novo")
    baixar(versao, novo, progresso)
    try:
        instalar(novo, programa)
    except OSError:
        if not programa.exists():
            raise SemAtualizacao("atualizar.troca_incompleta") from None
        novo.unlink(missing_ok=True)
        raise SemAtualizacao("atualizar.sem_permissao") from None
    return programa


def limpar_sobras(programa=None) -> None:
    programa = Path(programa or sys.executable)
    if not programa.exists():
        return
    try:
        _antigo(programa).unlink(missing_ok=True)
    except OSError:
        pass


def abrir_programa(programa) -> None:
    ambiente = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    subprocess.Popen([str(programa)], env=ambiente, close_fds=True)
