import logging

import pytest

from aceno.motor import registro


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("USERNAME", "Fulano")
    yield tmp_path / "Aceno"
    registro.encerrar()


def _texto(pasta):
    return "".join(p.read_text("utf-8") for p in pasta.iterdir())


def test_grava_uma_vez_so_mesmo_chamado_de_novo(pasta):
    registro.configurar()
    registro.configurar()
    logging.getLogger("aceno.motor.x").warning("aviso")
    logging.getLogger("core.camera").info("Camera 0 aberta")
    logging.getLogger("outra.biblioteca").error("fora")
    texto = _texto(pasta)
    assert texto.count("aviso") == 1 and "Camera 0 aberta" in texto and "fora" not in texto


def test_dois_arquivos_de_500_kb(pasta):
    registro.configurar()
    for _ in range(3000):
        logging.getLogger("aceno").warning("x" * 500)
    arquivos = list(pasta.iterdir())
    assert len(arquivos) == 2 and all(a.stat().st_size <= 500_000 for a in arquivos)


def test_nao_guarda_caminho_nome_de_usuario_nem_texto_da_excecao(pasta):
    registro.configurar()
    log = logging.getLogger("aceno.motor.x")
    log.warning("inacessível: %s", PermissionError(13, "negado", "C:\\Users\\Fulano\\segredo.json"))
    log.warning("rede \\\\srv\\pasta\\a.exe e D:/x y/b.exe")
    log.warning("ola fulano")
    log.info("https://exemplo.com/ficha?id=7")
    try:
        raise FileNotFoundError("C:\\jogos\\proibido.exe título da janela")
    except FileNotFoundError:
        log.exception("falhou")
    texto = _texto(pasta)
    for proibido in ("segredo", "srv", "b.exe", "fulano", "Fulano", "proibido", "janela", "exemplo.com", "Users"):
        assert proibido not in texto, proibido
    assert "FileNotFoundError" in texto and "test_registro.py" in texto and "falhou" in texto


def test_clique_nao_vira_linha_no_log(pasta):
    registro.configurar()
    logging.getLogger("core.gesture_detector").info("CLICK")
    logging.getLogger("aceno").debug("pontos (0.1, 0.2)")
    assert _texto(pasta) == ""


def test_sem_permissao_na_pasta_o_programa_abre_do_mesmo_jeito(tmp_path, monkeypatch):
    arquivo = tmp_path / "x"
    arquivo.write_text("")
    monkeypatch.setenv("APPDATA", str(arquivo))
    registro.configurar()
    registro.encerrar()
