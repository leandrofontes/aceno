import re
from pathlib import Path

import pytest

from aceno import textos
from aceno.contratos import GESTOS, Acao, Modo, Situacao, TipoAcao
from aceno.interface import icones

RAIZ = Path(__file__).resolve().parents[2]
FONTES = [*(RAIZ / "aceno" / "interface").rglob("*.py"), RAIZ / "main.py"]


def test_toda_chave_usada_existe():
    faltam = [(f.name, chave) for f in FONTES for chave in re.findall(r'\bt\("([^"{}]+)"', f.read_text("utf-8"))
              if not textos.tem(chave)]
    assert faltam == []


def test_estados_modos_e_gestos_tem_texto():
    for s in Situacao:
        assert textos.tem(f"situacao.{s.value}") and textos.tem(f"camera.{s.value}")
        assert s is Situacao.ATIVO or textos.tem(f"inicio.titulo.{s.value}") and textos.tem(f"inicio.dica.{s.value}")
    for m in Modo:
        assert textos.tem(f"modo.{m.value}") and textos.tem(f"inicio.titulo.{m.value}")
        assert textos.tem(f"modo.dica.{m.value}")
    for g in GESTOS:
        assert textos.tem(f"gesto.{g.id}") and textos.tem(f"gesto.{g.id}.dica")
        assert g.configuravel or textos.tem(f"gestos.fixo.{g.id}")


def test_nenhum_texto_tem_emoji_nem_espaco_sobrando():
    for chave, texto in textos._PT.items():
        assert texto == texto.strip() and "  " not in texto, chave
        assert not re.search("[\U0001F000-\U0001FFFF\u2600-\u27BF]", texto), chave


def test_acoes_prontas_tem_icone_e_teclas_que_o_motor_conhece():
    from aceno.motor.teclas import ler_atalho
    for _grupo, icone, nome, acao in (textos.ACAO_NENHUMA, *textos.ACOES_CONTINUAS, *textos.ACOES_PRONTAS):
        assert not icones.simbolo(icone, "#ffffff").isNull(), nome
        if acao.tipo is TipoAcao.ATALHO:
            assert ler_atalho(acao.valor), nome


@pytest.mark.parametrize("acao, nome", [
    (Acao(), "Nenhuma"),
    (Acao(TipoAcao.ATALHO, "alt+left"), "Voltar página"),
    (Acao(TipoAcao.ATALHO, "shift+ctrl+tab"), "Aba anterior"),
    (Acao(TipoAcao.ATALHO, "ctrl+shift+t"), "Ctrl + Shift + T"),
    (Acao(TipoAcao.ATALHO, "ctrl++"), "Ctrl + +"),
    (Acao(TipoAcao.SEQUENCIA, "ctrl+c, alt+tab"), "Ctrl + C, Alt + Tab"),
    (Acao(TipoAcao.ABRIR, "https://www.youtube.com/watch?v=1"), "Abrir youtube.com"),
    (Acao(TipoAcao.ABRIR, r"C:\Jogos\Xadrez.exe"), "Abrir Xadrez"),
    (Acao(TipoAcao.VOLUME), "Volume"),
])
def test_nome_da_acao(acao, nome):
    assert textos.nome_acao(acao) == nome


def test_nome_de_programa():
    assert textos.nome_programa("CHROME.exe") == "Google Chrome"
    assert textos.nome_programa("xadrez.exe") == "Xadrez"
