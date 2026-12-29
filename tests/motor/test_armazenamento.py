import json
import random

import pytest

from aceno.contratos import GESTOS, Acao, Ajustes, Config, ConfigGesto, GestoProprio, Perfil, TipoAcao
from aceno.motor import armazenamento as arm
from aceno.motor.perfis import perfil_do_programa, resolver


def _proprio(id_="proprio_00ff00ff"):
    return GestoProprio(id_, "Meu gesto", [[0.1] * 40, [0.2] * 40])


def _cheia():
    config = arm.config_padrao()
    config.ajustes.camera, config.ajustes.area = 1, (0.1, 0.2, 0.9, 0.8)
    config.gestos_proprios.append(_proprio())
    config.perfis[0].gestos["proprio_00ff00ff"] = ConfigGesto(
        True, Acao(TipoAcao.ABRIR, "https://exemplo.com"), 300, 40, 900)
    config.perfis[1].gestos["rolar"] = ConfigGesto(sensibilidade=80)
    return config


def test_geral_de_fabrica_tem_todos_os_campos():
    config = arm.config_padrao()
    assert config.perfis[0].id == "geral"
    assert len({p.id for p in config.perfis}) == len(config.perfis)
    for gesto in GESTOS:
        if gesto.configuravel:
            cfg = config.perfis[0].gestos[gesto.id]
            assert None not in vars(cfg).values()
            assert cfg.ligado is gesto.ligado


def test_ida_e_volta(tmp_path):
    caminho = tmp_path / "pasta nova" / "config.json"
    config = _cheia()
    arm.salvar(config, caminho)
    assert arm.carregar(caminho) == config
    assert [p.name for p in caminho.parent.iterdir()] == ["config.json"]


def test_caminho_padrao_no_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    arm.salvar(_cheia())
    assert (tmp_path / "Aceno" / "config.json").is_file()
    assert arm.carregar() == _cheia()


def test_sem_arquivo_volta_o_padrao(tmp_path):
    assert arm.carregar(tmp_path / "nada.json") == arm.config_padrao()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("conteudo", [b"", b"{", b"[]", b"null", b"\xff\xfe\x00", b"[" * 200_000, b"1"])
def test_arquivo_ilegivel_vira_bak(tmp_path, conteudo):
    caminho = tmp_path / "config.json"
    caminho.write_bytes(conteudo)
    assert arm.carregar(caminho) == arm.config_padrao()
    assert not caminho.exists()
    assert (tmp_path / "config.json.bak").read_bytes() == conteudo


def test_campo_ruim_ou_desconhecido_nao_apaga_o_resto(tmp_path):
    caminho = tmp_path / "config.json"
    arm.salvar(_cheia(), caminho)
    dados = json.loads(caminho.read_text("utf-8"))
    dados["novidade"] = {"x": 1}
    dados["ajustes"].update(suavidade="muito", velocidade_cursor=900, inventado=1, area=[1, 2])
    dados["perfis"][1]["gestos"]["rolar"]["sensibilidade"] = -4
    dados["perfis"][1]["gestos"]["inventado"] = {"ligado": True}
    dados["perfis"][1]["programas"].append(7)
    dados["perfis"].append({"id": 5})
    dados["perfis"].append("lixo")
    dados["perfis"][0]["gestos"]["joia"]["acao"] = {"tipo": "formatar", "valor": "c:"}
    dados["gestos_proprios"].append({"id": "proprio_00000000", "nome": "x", "modelo": [["a"]]})
    caminho.write_text(json.dumps(dados), "utf-8")
    lida, esperada = arm.carregar(caminho), _cheia()
    esperada.ajustes.area = arm.config_padrao().ajustes.area
    esperada.perfis[1].gestos["rolar"] = ConfigGesto()
    assert lida == esperada


def test_perfis_sem_geral_ou_repetidos(tmp_path):
    caminho = tmp_path / "config.json"
    caminho.write_text(json.dumps({"perfis": [
        {"id": "a", "nome": "A", "programas": ["X.EXE"], "gestos": {}},
        {"id": "a", "nome": "B"}, {"id": "geral", "nome": "Geral", "gestos": {"rolar": {"ligado": False}}},
    ]}), "utf-8")
    config = arm.carregar(caminho)
    assert [p.id for p in config.perfis] == ["geral", "a"]
    assert config.perfis[1].programas == ["x.exe"]
    assert config.perfis[0].gestos["rolar"].ligado is False
    assert None not in vars(config.perfis[0].gestos["rolar"]).values()


def test_config_de_versao_mais_nova_guarda_copia(tmp_path):
    caminho = tmp_path / "config.json"
    caminho.write_text('{"versao": 99, "futuro": 1}', "utf-8")
    assert arm.carregar(caminho).versao == 1
    assert "futuro" in (tmp_path / "config.json.bak").read_text("utf-8")


def test_gravacao_que_falha_preserva_o_arquivo(tmp_path, monkeypatch):
    caminho = tmp_path / "config.json"
    arm.salvar(_cheia(), caminho)
    antes = caminho.read_bytes()

    def falhar(*_):
        raise PermissionError
    monkeypatch.setattr(arm.os, "replace", falhar)
    with pytest.raises(PermissionError):
        arm.salvar(arm.config_padrao(), caminho)
    assert caminho.read_bytes() == antes
    assert len(list(tmp_path.iterdir())) == 1


def test_lixo_aleatorio_nunca_levanta(tmp_path):
    rng = random.Random(4)
    valores = [None, True, -1, 1e308, float("inf"), "x", "", [], {}, [1], {"tipo": []}, "geral", 10 ** 400]

    def estragar(no):
        if isinstance(no, dict):
            return {k: rng.choice(valores) if rng.random() < 0.15 else estragar(v) for k, v in no.items()}
        if isinstance(no, list):
            return [rng.choice(valores) if rng.random() < 0.1 else estragar(v) for v in no]
        return no

    caminho = tmp_path / "config.json"
    arm.salvar(_cheia(), caminho)
    base = json.loads(caminho.read_text("utf-8"))
    for _ in range(200):
        caminho.write_text(json.dumps(estragar(base)), "utf-8")
        config = arm.carregar(caminho)
        assert config.perfis[0].id == "geral"
        arm.salvar(config, caminho)
        assert arm.carregar(caminho) == config


def _exportado(tmp_path, mudar=lambda d: None):
    config = _cheia()
    perfil = Perfil("meu", "Meu perfil", ["x.exe"], {
        "rolar": ConfigGesto(acao=Acao(TipoAcao.VOLUME)),
        "joia": ConfigGesto(True, Acao(TipoAcao.ATALHO, "ctrl+t")),
        "proprio_00ff00ff": ConfigGesto(acao=Acao(TipoAcao.ABRIR, "C:\\a\\b.exe")),
    })
    caminho = tmp_path / "p.json"
    arm.exportar_perfil(perfil, [*config.gestos_proprios, _proprio("proprio_11111111")], caminho)
    dados = json.loads(caminho.read_text("utf-8"))
    mudar(dados)
    caminho.write_text(json.dumps(dados), "utf-8")
    return perfil, caminho


def test_exportar_e_importar_perfil(tmp_path):
    original, caminho = _exportado(tmp_path)
    perfil, proprios = arm.importar_perfil(caminho)
    assert len(proprios) == 1 and proprios[0].id != "proprio_00ff00ff"
    assert perfil.id not in ("meu", "geral")
    assert (perfil.nome, perfil.programas) == (original.nome, original.programas)
    assert perfil.gestos["joia"] == original.gestos["joia"]
    assert perfil.gestos[proprios[0].id] == original.gestos["proprio_00ff00ff"]
    assert [g for g, _ in arm.acoes_perigosas(perfil)] == [proprios[0].id]


def _acao(tipo, valor, gesto="joia"):
    return lambda d: d["perfil"]["gestos"][gesto].update(acao={"tipo": tipo, "valor": valor})


@pytest.mark.parametrize("mudar", [
    lambda d: d.update(formato="outro"), lambda d: d.update(versao=2), lambda d: d.update(perfil=None),
    lambda d: d["perfil"].update(nome=""), lambda d: d["perfil"].update(nome="x" * 500),
    lambda d: d["perfil"].update(id="../x"), lambda d: d["perfil"].update(programas=["..\\x.exe"]),
    lambda d: d["perfil"].update(programas="x.exe"), lambda d: d["perfil"].update(gestos=[]),
    lambda d: d["perfil"]["gestos"].update(clique={"ligado": True}),
    lambda d: d["perfil"]["gestos"]["joia"].update(confirmacao_ms=99999),
    lambda d: d["perfil"]["gestos"]["joia"].update(sensibilidade=True),
    lambda d: d["perfil"]["gestos"]["joia"].update(ligado=1),
    lambda d: d.update(gestos_proprios=[]),
    lambda d: d["gestos_proprios"][0].update(modelo=[[1] * 39]),
    lambda d: d["gestos_proprios"][0].update(modelo=[[1e9] * 40]),
    lambda d: d.update(gestos_proprios=d["gestos_proprios"] * 2),
    _acao("atalho", "ctrl+inexistente"), _acao("atalho", ""), _acao("rolagem", ""),
    _acao("abrir", "cmd /c del"), _acao("abrir", "\\\\servidor\\x.exe"), _acao("abrir", "file://c/x"),
    _acao("abrir", "//servidor/x.exe"), _acao("abrir", "http://"), _acao("atalho", "a", "rolar"),
    _acao("inventada", ""),
    *(_acao("abrir", v) for v in (
        "/\\srv\\s\\a.exe", "\\/srv/s/a.exe", "\\\\?\\UNC\\srv\\s\\a.exe", "//?/UNC/srv/s/a.exe",
        "\\\\.\\UNC\\srv\\s\\a.exe", "\\\\.\\pipe\\a", "\\\\?\\C:\\a.exe", "/\\?/UNC/srv/s/a.exe",
        "\\??\\UNC\\srv\\s\\a.exe", " \\\\srv\\s\\a.exe", "\\\\\\srv\\s\\a.exe", "\\\\srv@SSL\\s\\a.exe",
        "file://srv/s/a.exe", "file:\\\\srv\\s\\a.exe", "C:a.exe")),
])
def test_importar_recusa_qualquer_coisa_errada(tmp_path, mudar):
    _, caminho = _exportado(tmp_path, mudar)
    with pytest.raises(ValueError):
        arm.importar_perfil(caminho)


def test_importar_recusa_arquivo_grande_ilegivel_ou_ausente(tmp_path):
    caminho = tmp_path / "p.json"
    for conteudo in (b" " * 600_000, b"{", b"\x00\xff", b"[" * 100_000):
        caminho.write_bytes(conteudo)
        with pytest.raises(ValueError):
            arm.importar_perfil(caminho)
    with pytest.raises(ValueError):
        arm.importar_perfil(tmp_path / "nada.json")
    with pytest.raises(ValueError):
        arm.importar_perfil(tmp_path)


def _perigosas(*acoes):
    gestos = {f"g{i}": ConfigGesto(acao=Acao(TipoAcao(t), v)) for i, (t, v) in enumerate(acoes)}
    return [a.valor for _, a in arm.acoes_perigosas(Perfil("a", "A", [], gestos))]


@pytest.mark.parametrize("acao", [
    ("sequencia", "win+r, c, m, d, enter"), ("sequencia", "ctrl+k, ctrl+s"), ("sequencia", "a"),
    ("sequencia", "ctrl+esc, c, m, d, ctrl+m"), ("abrir", "C:\\a.exe"),
    ("atalho", "win"), ("atalho", "win+r"), ("atalho", "winleft+x"), ("atalho", "WinRight+R"),
    ("atalho", "command+r"), ("atalho", "enter"), ("atalho", "return"), ("atalho", "ctrl+shift+enter"),
    ("atalho", "ctrl+m"), ("atalho", "ctrlleft+j"), ("atalho", "ctrl+esc"), ("atalho", "ctrlright+escape"),
])
def test_acao_capaz_de_dar_um_comando_pede_confirmacao(acao):
    assert _perigosas(acao) == [acao[1]]


def test_atalhos_prontos_inofensivos_nao_pedem():
    from aceno.textos import ACOES_PRONTAS

    prontos = {a.valor for *_, a in ACOES_PRONTAS if a.tipo is TipoAcao.ATALHO}
    assert {v for v in prontos if _perigosas(("atalho", v))} == {"enter"}
    assert _perigosas(("atalho", "tab+win"), ("atalho", "winleft+d"), ("atalho", "c"), ("rolagem", "")) == []


def test_comando_repartido_entre_gestos_aparece_inteiro():
    partes = [("atalho", "win+r"), ("atalho", "c"), ("atalho", "shift+m"), ("atalho", "ctrl+v"),
              ("atalho", "enter"), ("atalho", "win+d"), ("atalho", "f5")]
    assert _perigosas(*partes) == ["win+r", "c", "shift+m", "ctrl+v", "enter"]


def test_resolver_junta_perfil_geral_e_fabrica():
    config = Config(perfis=[
        Perfil("geral", "Geral", [], {"rolar": ConfigGesto(True, Acao(TipoAcao.ROLAGEM), 0, 30, 0)}),
        Perfil("a", "A", ["x.exe"], {"rolar": ConfigGesto(acao=Acao(TipoAcao.VOLUME))}),
    ])
    cfg = resolver(config, "a", "rolar")
    assert (cfg.acao.tipo, cfg.sensibilidade, cfg.ligado) == (TipoAcao.VOLUME, 30, True)
    assert resolver(config, "sumiu", "rolar").acao.tipo is TipoAcao.ROLAGEM
    for gesto in ("joia", "proprio_12345678"):
        assert None not in vars(resolver(config, "a", gesto)).values()
    assert config.perfis[1].gestos["rolar"].sensibilidade is None


def test_perfil_do_programa():
    config = arm.config_padrao()
    assert perfil_do_programa(config, "Chrome.EXE") == "navegador"
    assert perfil_do_programa(config, "C:\\P\\msedge.exe") == "navegador"
    assert perfil_do_programa(config, "photos.exe") == "fotos"
    assert perfil_do_programa(config, "outro.exe") == perfil_do_programa(config, "") == "geral"


def test_todo_ajuste_do_contrato_vai_e_volta(tmp_path):
    caminho = tmp_path / "c.json"
    config = arm.config_padrao()
    for campo, valor in vars(Ajustes()).items():
        if isinstance(valor, bool):
            setattr(config.ajustes, campo, not valor)
    arm.salvar(config, caminho)
    assert arm.carregar(caminho).ajustes == config.ajustes
    assert set(arm._AJUSTES) == set(vars(Ajustes()))


@pytest.fixture
def ocupado(tmp_path, monkeypatch):
    import builtins

    caminho = tmp_path / "config.json"
    arm.salvar(_cheia(), caminho)
    estado = {"preso": True, "tentativas": 0}
    abrir = builtins.open

    def recusar(arquivo, *resto, **opcoes):
        if str(arquivo) == str(caminho) and estado["preso"]:
            estado["tentativas"] += 1
            if estado["tentativas"] >= estado.get("solta_em", 1e9):
                estado["preso"] = False
            raise PermissionError(13, "ocupado")
        return abrir(arquivo, *resto, **opcoes)

    monkeypatch.setattr(builtins, "open", recusar)
    monkeypatch.setattr(arm, "ESPERA_OCUPADO", 0.3)
    return caminho, estado


def test_arquivo_ocupado_por_um_instante_e_lido(ocupado):
    caminho, estado = ocupado
    estado["solta_em"] = 3
    assert arm.carregar(caminho) == _cheia()
    assert not caminho.with_name("config.json.bak").exists()


def test_arquivo_que_nao_deu_para_ler_vira_bak_antes_de_ser_regravado(ocupado):
    caminho, estado = ocupado
    original = caminho.read_bytes() if not estado["preso"] else None
    assert arm.carregar(caminho) == arm.config_padrao()
    with pytest.raises(OSError):
        arm.salvar(arm.config_padrao(), caminho)
    estado["preso"] = False
    original = caminho.read_bytes()
    arm.salvar(arm.config_padrao(), caminho)
    copia = caminho.with_name("config.json.bak")
    assert copia.read_bytes() == original
    arm.salvar(_cheia(), caminho)
    assert copia.read_bytes() == original
    assert arm.carregar(caminho) == _cheia()


def _com_proprios(n):
    config = _cheia()
    config.gestos_proprios = [_proprio(f"proprio_{i:08x}") for i in range(n)]
    config.perfis[0].gestos = {
        **{p.id: ConfigGesto(True, Acao(TipoAcao.ATALHO, "f5"), 300, 40, 900) for p in config.gestos_proprios},
        **config.perfis[0].gestos}
    config.perfis[0].gestos.pop("proprio_00ff00ff")
    config.perfis[0].gestos["deslizar_esquerda"].acao = Acao(TipoAcao.ATALHO, "f5")
    return config


@pytest.mark.parametrize("n", [100, 130])
def test_excesso_de_gestos_proprios_corta_so_o_excesso(tmp_path, n):
    assert arm.MAX_GESTOS_PROPRIOS == 100
    config = _com_proprios(n)
    arm.salvar(config, tmp_path / "c.json")
    lida = arm.carregar(tmp_path / "c.json")
    assert lida.gestos_proprios == config.gestos_proprios[:100]
    assert lida.perfis[0].gestos["deslizar_esquerda"].acao.valor == "f5"
    assert lida.perfis[0].gestos["proprio_00000063"].confirmacao_ms == 300
    assert len(lida.perfis) == len(config.perfis)


def test_excesso_de_perfis_mantem_o_geral(tmp_path):
    config = arm.config_padrao()
    config.perfis += [Perfil(f"p{i}", f"P{i}") for i in range(150)]
    config.perfis.append(config.perfis.pop(0))
    config.perfis[-1].gestos["joia"].ligado = True
    arm.salvar(config, tmp_path / "c.json")
    lida = arm.carregar(tmp_path / "c.json")
    assert len(lida.perfis) == arm.MAX_PERFIS
    assert lida.perfis[0].id == "geral" and lida.perfis[0].gestos["joia"].ligado is True


def test_importar_perfil_cheio_aceita_o_limite_e_recusa_o_excesso(tmp_path):
    for n, aceita in ((100, True), (101, False)):
        config, caminho = _com_proprios(n), tmp_path / f"{n}.json"
        for p in config.gestos_proprios:
            p.modelo = [[-1.23456] * 40] * 4
        arm.exportar_perfil(config.perfis[0], config.gestos_proprios, caminho)
        if aceita:
            assert len(arm.importar_perfil(caminho)[1]) == n
        else:
            with pytest.raises(ValueError, match="mais de 100 gestos próprios"):
                arm.importar_perfil(caminho)


def test_importar_descarta_gesto_proprio_que_o_perfil_nao_usa(tmp_path):
    _, caminho = _exportado(tmp_path, lambda d: d["gestos_proprios"].append(
        {**d["gestos_proprios"][0], "id": "proprio_22222222", "nome": "Sobra"}))
    perfil, proprios = arm.importar_perfil(caminho)
    assert [p.nome for p in proprios] == ["Meu gesto"]
    assert proprios[0].id in perfil.gestos


@pytest.mark.parametrize("nome, limpo", [
    ("Minha\tmão", "Minha mão"), ("a\r\nb", "a b"), ("a\x7fb\u2028c", "a b c"), ("\ud800x", "x"),
    ("\t", "proprio_00ff00ff"), ("n" * 90, "n" * 60),
])
def test_caractere_de_controle_no_nome_vira_espaco(tmp_path, nome, limpo):
    config = _cheia()
    config.gestos_proprios[0].nome = nome
    config.perfis[1].nome = "Meu\tperfil"
    caminho = tmp_path / "c.json"
    arm.salvar(config, caminho)
    assert "\\t" not in caminho.read_text("utf-8")
    assert config.gestos_proprios[0].nome == nome
    lida = arm.carregar(caminho)
    assert [p.nome for p in lida.gestos_proprios] == [limpo]
    assert lida.perfis[1].nome == "Meu perfil"
    if len(nome) > 60:
        return
    dados = json.loads(caminho.read_text("utf-8"))
    dados["gestos_proprios"][0]["nome"] = nome
    caminho.write_text(json.dumps(dados), "utf-8")
    assert [p.nome for p in arm.carregar(caminho).gestos_proprios] == [limpo]


def test_teclas_do_gesto_continuo_vao_e_voltam(tmp_path):
    caminho = tmp_path / "config.json"
    config = arm.config_padrao()
    acao = Acao(TipoAcao.TECLAS, "ctrl+add, ctrl+-")
    config.perfis[0].gestos["zoom"].acao = acao
    arm.salvar(config, caminho)
    assert arm.carregar(caminho).perfis[0].gestos["zoom"].acao == acao
    for ruim in ("a", "a, b, c", "a, inexistente", ""):
        config.perfis[0].gestos["zoom"].acao = Acao(TipoAcao.TECLAS, ruim)
        arm.salvar(config, caminho)
        assert arm.carregar(caminho).perfis[0].gestos["zoom"].acao.tipo is TipoAcao.ZOOM


def test_teclas_perigosas_num_gesto_continuo_pedem_confirmacao():
    def perigosas(valor):
        return arm.acoes_perigosas(Perfil("a", "A", [], {"zoom": ConfigGesto(acao=Acao(TipoAcao.TECLAS, valor))}))
    assert perigosas("win+r, a") and perigosas("a, enter")
    assert not perigosas("pageup, pagedown")
