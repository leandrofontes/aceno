import hashlib
import io
import json
import urllib.error
import uuid
from pathlib import Path

import pytest

from aceno.interface import atualizador as at
from aceno.interface import inicializacao
from aceno.interface.instancia import Instancia

REPO = "fulano/aceno"


class Registro:
    HKEY_CURRENT_USER, REG_SZ, KEY_SET_VALUE = 1, 1, 2

    def __init__(self):
        self.valores = {}

    def OpenKey(self, raiz, chave, *_a):
        assert raiz == self.HKEY_CURRENT_USER and chave == inicializacao.CHAVE
        return self

    CreateKey = OpenKey

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def QueryValueEx(self, _chave, nome):
        if nome not in self.valores:
            raise FileNotFoundError
        return self.valores[nome], self.REG_SZ

    def SetValueEx(self, _chave, nome, _zero, _tipo, valor):
        self.valores[nome] = valor

    def DeleteValue(self, _chave, nome):
        if nome not in self.valores:
            raise FileNotFoundError
        del self.valores[nome]


def test_iniciar_com_o_windows(monkeypatch):
    monkeypatch.setattr(inicializacao, "RAIZ", Path("C:/pasta com espaço"))
    r = Registro()
    assert not inicializacao.ligado(r)
    inicializacao.definir(True, r)
    assert inicializacao.ligado(r)
    comando = r.valores["Aceno"]
    assert comando.endswith("--bandeja") and "main.py" in comando and '"' in comando
    r.valores["Aceno"] = '"C:\\pasta antiga\\Aceno.exe" --bandeja'
    assert not inicializacao.ligado(r), "a pasta mudou: a opção aparece desligada"
    inicializacao.definir(False, r)
    inicializacao.definir(False, r)
    assert r.valores == {}


def test_segunda_copia_chama_a_primeira(mundo):
    nome = f"Aceno-teste-{uuid.uuid4()}"
    primeira = Instancia(nome)
    chamadas = []
    primeira.ao_ser_chamada(lambda: chamadas.append(1))
    segunda = Instancia(nome)
    assert primeira.primeira and not segunda.primeira
    segunda.chamar_a_primeira()
    segunda.liberar()
    mundo.esperar(lambda: chamadas)
    primeira.liberar()
    terceira = Instancia(nome)
    assert terceira.primeira
    terceira.liberar()


CONTEUDO = b"programa novo" * 1000


def anuncio(**mudar):
    anexo = {"name": "Aceno.exe", "size": len(CONTEUDO), "digest": "sha256:" + hashlib.sha256(CONTEUDO).hexdigest(),
             "browser_download_url": f"https://github.com/{REPO}/releases/download/v9.1/Aceno.exe"}
    dados = {"tag_name": "v9.1", "html_url": f"https://github.com/{REPO}/releases/tag/v9.1", "assets": [anexo]}
    for chave, valor in mudar.items():
        (dados if chave in dados else anexo)[chave] = valor
    return lambda url: io.BytesIO(json.dumps(dados).encode())


def falha(erro):
    def abrir(_url):
        raise erro
    return abrir


def test_encontra_a_versao_nova():
    v = at.consultar(REPO, "0.1.0", anuncio())
    assert (v.numero, v.tamanho) == ("9.1", len(CONTEUDO)) and v.url.startswith("https://github.com/")
    assert at.consultar(REPO, "9.1", anuncio()) is None
    assert at.consultar(REPO, "10.0", anuncio()) is None


@pytest.mark.parametrize("abrir, motivo", [
    (falha(urllib.error.HTTPError("u", 404, "", {}, None)), "atualizar.nenhuma"),
    (falha(urllib.error.HTTPError("u", 403, "", {}, None)), "atualizar.github"),
    (falha(urllib.error.URLError("sem rede")), "atualizar.sem_internet"),
    (falha(TimeoutError()), "atualizar.sem_internet"),
    (lambda _u: io.BytesIO(b"<html>"), "atualizar.incompleta"),
    (anuncio(digest=None), "atualizar.incompleta"),
    (anuncio(digest="md5:abc"), "atualizar.incompleta"),
    (anuncio(size=0), "atualizar.incompleta"),
    (anuncio(size=10 ** 12), "atualizar.incompleta"),
    (anuncio(assets=[]), "atualizar.incompleta"),
    (anuncio(tag_name="beta"), "atualizar.incompleta"),
    (anuncio(browser_download_url="https://outro.com/Aceno.exe"), "atualizar.incompleta"),
    (anuncio(browser_download_url=f"http://github.com/{REPO}/Aceno.exe"), "atualizar.incompleta"),
])
def test_resposta_que_nao_serve(abrir, motivo):
    from aceno.textos import tem
    with pytest.raises(at.SemAtualizacao) as erro:
        at.consultar(REPO, "0.1.0", abrir)
    assert erro.value.args == (motivo,) and tem(motivo)


def test_so_https():
    with pytest.raises(urllib.error.URLError):
        at._abrir("http://github.com/x")
    pedido = urllib.request.Request("https://github.com/x")
    with pytest.raises(urllib.error.URLError):
        at._SoHttps().redirect_request(pedido, None, 302, "", {}, "http://github.com/x")


@pytest.fixture
def versao():
    return at.consultar(REPO, "0.1.0", anuncio())


def test_baixar_confere(versao, tmp_path):
    destino, passos = tmp_path / "novo", []
    at.baixar(versao, destino, passos.append, lambda _u: io.BytesIO(CONTEUDO))
    assert destino.read_bytes() == CONTEUDO and passos[-1] == 100


@pytest.mark.parametrize("recebido", [CONTEUDO[:-1], CONTEUDO + b"x", b"y" * len(CONTEUDO), b""])
def test_arquivo_adulterado_e_apagado(versao, tmp_path, recebido):
    destino = tmp_path / "novo"
    with pytest.raises(at.SemAtualizacao):
        at.baixar(versao, destino, abrir=lambda _u: io.BytesIO(recebido))
    assert not destino.exists()


def test_instalar_troca_o_programa_e_desfaz_se_falhar(tmp_path):
    programa, novo = tmp_path / "Aceno.exe", tmp_path / "Aceno.exe.novo"
    programa.write_bytes(b"velho")
    novo.write_bytes(b"novo")
    at.instalar(novo, programa)
    assert programa.read_bytes() == b"novo" and (tmp_path / "Aceno.exe.antigo").read_bytes() == b"velho"
    at.limpar_sobras(programa)
    assert not (tmp_path / "Aceno.exe.antigo").exists()
    with pytest.raises(OSError):
        at.instalar(tmp_path / "nao_existe", programa)
    assert programa.read_bytes() == b"novo"
