import json
import random

import pytest

from aceno.motor import gravador
from aceno.motor.armazenamento import config_padrao
from tests.motor.apoio import Ator

FILMES = {
    "mover": lambda: Ator().espera(0.6).ate(0.8, x=0.7).espera(0.3),
    "clique": lambda: Ator().espera(0.6).ate(0.12, "pinca").espera(0.1).ate(0.12, "aberta").espera(0.4),
    "duplo_clique": lambda: (Ator().espera(0.6).ate(0.09, "pinca").espera(0.05).ate(0.09, "aberta")
                             .espera(0.05).ate(0.09, "pinca").espera(0.05).ate(0.09, "aberta").espera(0.4)),
    "arrastar": lambda: (Ator().espera(0.6).ate(0.15, "pinca").espera(0.8).ate(0.5, dx=1.5)
                         .ate(0.15, "aberta").espera(0.3)),
    "direito": lambda: Ator().espera(0.6).ate(0.15, "pinca_medio").espera(0.15).ate(0.15, "aberta").espera(0.3),
    "deslizar_direita": lambda: Ator().espera(0.6).ate(0.2, "dois").espera(0.25).ate(0.28, dx=2).espera(0.3),
    "rolar": lambda: Ator().espera(0.6).ate(0.2, "dois").espera(0.25).ate(0.8, dy=-1.5).espera(0.2),
    "pausa": lambda: Ator().espera(0.6).ate(0.2, "punho").espera(0.5),
    "joia": lambda: Ator().espera(0.6).ate(0.2, "joia").espera(0.9),
    "livre": lambda: Ator().espera(0.6).ate(0.3, "punho").ate(0.3, "aberta").ate(0.4, x=0.3),
}


def _gravar(caminho, rotulos, fps=20, trocar=None):
    rng, t = random.Random(1), 0.0
    with open(caminho, "w", encoding="utf-8") as arquivo:
        arquivo.write(gravador.linha_cabecalho(16 / 9) + "\n")
        for rotulo in rotulos:
            for rep in range(2):
                for _ in range(fps // 2):
                    arquivo.write(gravador.linha_quadro(gravador.Amostra(t, "", 0, [])) + "\n")
                    t += 1 / fps
                ator = FILMES[(trocar or {}).get(rotulo, rotulo)]()
                for i in range(int(ator.duracao * fps)):
                    maos = [ator.em(i / fps, rng)]
                    arquivo.write(gravador.linha_quadro(gravador.Amostra(t, rotulo, rep, maos)) + "\n")
                    t += 1 / fps


@pytest.mark.parametrize("fps", [15, 20, 30, 60])
def test_gravacao_boa_acerta_tudo(tmp_path, fps):
    caminho = tmp_path / "g.jsonl"
    _gravar(caminho, FILMES, fps)
    resultados = gravador.avaliar(*gravador.ler_gravacao(caminho), config_padrao())
    assert set(resultados) == set(FILMES)
    for rotulo, r in resultados.items():
        assert (r.acertos, r.repeticoes, r.acidentais) == (2, 2, {}), rotulo


def test_gesto_trocado_conta_como_erro_e_acidental(tmp_path):
    caminho = tmp_path / "g.jsonl"
    _gravar(caminho, ["clique", "livre"], trocar={"clique": "direito", "livre": "rolar"})
    r = gravador.avaliar(*gravador.ler_gravacao(caminho), config_padrao())
    assert (r["clique"].acertos, r["clique"].acidentais) == (0, {"direito": 2})
    assert (r["livre"].acertos, r["livre"].acidentais) == (0, {"rolar": 2})
    texto = gravador.relatorio(r)
    assert "Acertos: 0 de 2" in texto and "Disparos acidentais: 4" in texto


def test_arquivo_guarda_so_pontos_tempo_e_rotulo(tmp_path):
    caminho = tmp_path / "g.jsonl"
    _gravar(caminho, ["clique"])
    linhas = caminho.read_text("utf-8").splitlines()
    dados = json.loads(linhas[-1])
    assert set(dados) == {"t", "rotulo", "rep", "maos"}
    assert set(dados["maos"][0]) == {"lado", "score", "pontos"}
    assert len(dados["maos"][0]["pontos"]) == 21


@pytest.mark.parametrize("texto", ["", "{}", "[]", '{"formato": "x"}'])
def test_arquivo_estranho_da_erro_claro(tmp_path, texto, capsys):
    caminho = tmp_path / "g.jsonl"
    caminho.write_text(texto, "utf-8")
    assert gravador.principal(["avaliar", str(caminho)]) == 1
    assert "não é uma gravação" in capsys.readouterr().err


def test_linha_de_comando(tmp_path, capsys, monkeypatch):
    caminho = tmp_path / "g.jsonl"
    _gravar(caminho, ["clique"])
    assert gravador.principal(["avaliar", str(caminho)]) == 0
    assert "2/2" in capsys.readouterr().out
    assert gravador.principal(["gravar", str(caminho)]) == 2


def test_gravar_com_camera_falsa(tmp_path, monkeypatch, capsys):
    import time

    from aceno.motor import motor as modulo
    from tests.motor.test_motor import Mundo

    mundo = Mundo(FILMES["clique"](), fps=60)
    mundo.inicio = time.perf_counter()
    monkeypatch.setattr(modulo, "_nova_camera", mundo.camera)
    monkeypatch.setattr(modulo, "_novo_rastreador", mundo.rastreador)
    monkeypatch.setitem(gravador.ROTEIRO, "clique", ("pinça", 0.1))
    caminho = tmp_path / "g.jsonl"
    assert gravador.principal(["gravar", str(caminho), "--gestos", "clique", "--repeticoes", "1"]) == 0
    _, amostras = gravador.ler_gravacao(caminho)
    assert {a.rotulo for a in amostras} == {"", "clique"}
    assert mundo.abertas == 0


def _inclinada(graus, rng):
    from tests.synthetic_hand import esqueleto, inclinar, posar

    cenas = [("aberta", "aberta", 0.6), ("aberta", "pinca_medio", 0.15), ("pinca_medio", "pinca_medio", 0.3),
             ("pinca_medio", "aberta", 0.15), ("aberta", "aberta", 0.3)]
    for de, para, segundos in cenas:
        for i in range(int(segundos * 30)):
            yield posar(inclinar(esqueleto(de, para, i / (segundos * 30)), graus), 0.5, 0.5, rng=rng)


def _amostras_direito(graus):
    rng, t, saida = random.Random(1), 0.0, []
    for rotulo, inclinacao in (("direito", 0), ("direito_inclinado", graus)):
        for rep in range(3):
            for mao in _inclinada(inclinacao, rng):
                t += 1 / 30
                saida.append(gravador.Amostra(t, rotulo, rep, [mao]))
            for _ in range(20):
                t += 1 / 30
                saida.append(gravador.Amostra(t, "", 0, []))
    return saida


def test_roteiro_guiado_cabe_em_dois_minutos_e_cobre_os_gestos():
    assert gravador.duracao_guiado() <= 120
    rotulos = [p.rotulo for p in gravador.GUIADO]
    assert {"clique", "arrastar", "direito", "direito_inclinado", "zoom", gravador.LIVRE} <= set(rotulos)
    assert set(rotulos) <= set(gravador.ROTEIRO)


def test_resumo_separa_o_clique_direito_com_a_mao_inclinada():
    texto = gravador.resumo(16 / 9, _amostras_direito(-25), config_padrao())
    reta, inclinada = (next(l for l in texto.splitlines() if l.strip().startswith(nome))
                       for nome in ("Clique direito .", "Clique direito, mão inclinada"))
    assert "3 de 3" in reta
    assert "0 de 3" in inclinada and "falhou" in inclinada
    assert "30 quadros por segundo" in texto


def test_resumo_diz_o_que_disparou_sem_querer(tmp_path):
    caminho = tmp_path / "g.jsonl"
    _gravar(caminho, ["clique", "livre"], trocar={"livre": "rolar"})
    texto = gravador.resumo(*gravador.ler_gravacao(caminho), config_padrao())
    assert "2 de 2" in texto and "2 disparo(s) sem querer" in texto
    assert 'Rolar, 2x, durante "Aja naturalmente"' in texto


def test_guiado_de_ponta_a_ponta_com_camera_falsa(tmp_path, monkeypatch, capsys):
    import time
    from dataclasses import replace

    from aceno.motor import motor as modulo
    from tests.motor.test_motor import Mundo

    mundo = Mundo(Ator().espera(60), fps=60)
    mundo.inicio = time.perf_counter()
    monkeypatch.setattr(modulo, "_nova_camera", mundo.camera)
    monkeypatch.setattr(modulo, "_novo_rastreador", mundo.rastreador)
    monkeypatch.setattr(gravador, "GUIADO", tuple(replace(p, segundos=0.08) for p in gravador.GUIADO))
    monkeypatch.setattr(gravador, "LER", 0.05)
    monkeypatch.setattr(gravador, "PREPARAR", 0.05)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert gravador.principal(["guiado"]) == 0
    texto = capsys.readouterr().out
    assert "[1 de 11] CLIQUE  (4 vezes)" in texto and "RESULTADO" in texto
    assert "nada disparou" in texto
    arquivo, = (tmp_path / "Aceno" / "gravacoes").iterdir()
    _, amostras = gravador.ler_gravacao(arquivo)
    assert {a.rotulo for a in amostras} == {"", *(p.rotulo for p in gravador.GUIADO)}
    assert mundo.abertas == 0


def test_guiado_sem_mao_ou_sem_camera_explica(tmp_path, monkeypatch, capsys):
    from aceno.motor import motor as modulo
    from tests.motor.test_motor import Mundo

    mundo = Mundo(fps=60)
    monkeypatch.setattr(modulo, "_nova_camera", mundo.camera)
    monkeypatch.setattr(modulo, "_novo_rastreador", mundo.rastreador)
    monkeypatch.setattr(gravador, "ESPERAR_MAO", 1)
    assert gravador.principal(["guiado", str(tmp_path / "a.jsonl")]) == 1
    assert "não vi nenhuma mão" in capsys.readouterr().err
    mundo.abre = False
    assert gravador.principal(["guiado", str(tmp_path / "b.jsonl")]) == 1
    assert "Feche o Aceno" in capsys.readouterr().err
