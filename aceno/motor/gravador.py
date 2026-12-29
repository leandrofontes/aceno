from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

from core.hand_tracker import HandLandmarks

from ..contratos import Config, Modo
from .eventos import Tipo
from .perfis import GERAL, resolver_todos
from .reconhecedor import Reconhecedor

FORMATO = "aceno-gravacao"
VERSAO = 1
LIVRE = "livre"
ATRASO_ACEITO = 0.4
DUPLO_CLIQUE = 0.5
ROTEIRO: dict[str, tuple[str, float]] = {
    "mover": ("mão aberta, passeie pela tela", 4.0),
    "clique": ("mão aberta e UMA pinça rápida com o indicador", 2.0),
    "duplo_clique": ("mão aberta e DUAS pinças rápidas", 2.0),
    "arrastar": ("pinça segurada: espere um segundo, mova e solte", 4.0),
    "direito": ("mão aberta e uma pinça com o dedo médio", 2.0),
    "direito_inclinado": ("a mesma pinça com o dedo MÉDIO, com a mão inclinada para trás", 2.0),
    "deslizar_esquerda": ("dois dedos, pare um instante e deslize para a ESQUERDA", 2.5),
    "deslizar_direita": ("dois dedos, pare um instante e deslize para a DIREITA", 2.5),
    "rolar": ("dois dedos, suba e desça devagar", 4.0),
    "zoom": ("dois dedos nas DUAS mãos, afaste e aproxime", 4.0),
    "pausa": ("feche o punho", 2.0),
    "joia": ("polegar para cima, segure", 2.0),
    "tres_dedos": ("três dedos esticados, segure", 2.0),
    "rock": ("indicador e mínimo esticados, segure", 2.0),
    LIVRE: ("converse, coce o rosto, abra e feche a mão, entre e saia do quadro", 15.0),
}
PADRAO = [r for r in ROTEIRO if r not in ("joia", "tres_dedos", "rock", "direito_inclinado")]
_GESTO_DO_ROTULO = {"direito_inclinado": "direito"}


@dataclass(frozen=True)
class Passo:
    rotulo: str
    titulo: str
    instrucao: str
    vezes: int
    segundos: float


GUIADO: tuple[Passo, ...] = (
    Passo("clique", "Clique", "mão ABERTA; encoste polegar e INDICADOR e solte", 4, 1.5),
    Passo("duplo_clique", "Duplo clique", "a mesma pinça, DUAS vezes seguidas, rápido", 2, 1.8),
    Passo("arrastar", "Arrastar", "faça a pinça e SEGURE; conte até um, leve a mão para o lado e solte", 2, 3.5),
    Passo("direito", "Clique direito", "encoste polegar e dedo MÉDIO e solte, com a mão reta", 4, 1.6),
    Passo("direito_inclinado", "Clique direito, mão inclinada",
          "igual ao anterior, com a mão INCLINADA PARA TRÁS (palma um pouco para o teto)", 4, 1.6),
    Passo("deslizar_esquerda", "Deslizar à esquerda",
          "DOIS dedos esticados, pare um instante e leve a mão para a ESQUERDA", 3, 1.8),
    Passo("deslizar_direita", "Deslizar à direita",
          "DOIS dedos esticados, pare um instante e leve a mão para a DIREITA", 3, 1.8),
    Passo("rolar", "Rolar", "DOIS dedos esticados, suba e desça a mão devagar", 1, 3.5),
    Passo("zoom", "Zoom", "DOIS dedos em CADA mão, afaste e aproxime as mãos", 1, 3.5),
    Passo("pausa", "Pausa", "feche a mão", 1, 1.5),
    Passo(LIVRE, "Aja naturalmente",
          "fale, coce o rosto, mexa as mãos, pegue um copo. Não faça os gestos de propósito", 1, 15.0),
)
ESPERAR_MAO = 60
LER = 3.0
PREPARAR = 0.8


def duracao_guiado() -> float:
    return sum(LER + p.vezes * (PREPARAR + p.segundos) for p in GUIADO)


@dataclass
class Amostra:
    t: float
    rotulo: str
    repeticao: int
    maos: list[HandLandmarks]


def linha_quadro(amostra: Amostra) -> str:
    return json.dumps({
        "t": round(amostra.t, 4), "rotulo": amostra.rotulo, "rep": amostra.repeticao,
        "maos": [{
            "lado": m.handedness, "score": round(m.score, 3),
            "pontos": [[round(c, 5) for c in p] for p in m.landmarks],
        } for m in amostra.maos],
    }, separators=(",", ":"))


def linha_cabecalho(proporcao: float) -> str:
    return json.dumps({"formato": FORMATO, "versao": VERSAO, "proporcao": round(proporcao, 5)})


def _amostra(dados: Any) -> Amostra:
    maos = []
    for m in dados["maos"]:
        pontos = tuple((float(x), float(y), float(z)) for x, y, z in m["pontos"])
        if len(pontos) != 21 or not all(math.isfinite(c) for p in pontos for c in p):
            raise ValueError("mão incompleta")
        maos.append(HandLandmarks(pontos, str(m["lado"]), float(m["score"])))
    return Amostra(float(dados["t"]), str(dados["rotulo"]), int(dados["rep"]), maos)


def ler_gravacao(caminho: Path) -> tuple[float, list[Amostra]]:
    amostras: list[Amostra] = []
    with open(caminho, encoding="utf-8") as arquivo:
        try:
            cabecalho = json.loads(arquivo.readline())
            if cabecalho["formato"] != FORMATO or cabecalho["versao"] != VERSAO:
                raise ValueError
            proporcao = float(cabecalho["proporcao"])
        except (ValueError, KeyError, TypeError):
            raise ValueError("não é uma gravação do Aceno") from None
        for numero, linha in enumerate(arquivo, 2):
            if not linha.strip():
                continue
            try:
                amostras.append(_amostra(json.loads(linha)))
            except (ValueError, KeyError, TypeError) as erro:
                raise ValueError(f"linha {numero} inválida") from erro
    return proporcao, amostras


@dataclass
class Resultado:
    repeticoes: int = 0
    acertos: int = 0
    acidentais: dict[str, int] = field(default_factory=dict)
    segundos: float = 0.0
    sem_mao: int = 0


@dataclass(frozen=True)
class _Acao:
    t: float
    gesto: str
    rotulo: str
    repeticao: int


def _reproduzir(
    proporcao: float, amostras: Sequence[Amostra], config: Config, perfil: str,
) -> tuple[list[_Acao], dict[tuple[str, int], dict[str, float]]]:
    gestos = resolver_todos(config, perfil)
    for rotulo in {a.rotulo for a in amostras}:
        if rotulo in gestos:
            gestos[rotulo] = replace(gestos[rotulo], ligado=True)
    reconhecedor = Reconhecedor(config.ajustes, gestos, config.gestos_proprios, proporcao)
    acoes: list[_Acao] = []
    visto: dict[tuple[str, int], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    ultima = ("", 0, -math.inf)
    antes: Optional[tuple[float, float]] = None
    for amostra in amostras:
        if amostra.rotulo:
            ultima = (amostra.rotulo, amostra.repeticao, amostra.t)
        dono = ultima if amostra.t - ultima[2] <= ATRASO_ACEITO else ("", 0, 0.0)
        eventos, quadro = reconhecedor.processar(amostra.maos, amostra.t)
        chave = (dono[0], dono[1])
        if quadro.modo is Modo.PAUSA:
            visto[chave]["pausa"] = 1.0
        for ev in eventos:
            if ev.tipo is Tipo.MOVER:
                if antes is not None:
                    visto[chave]["andou"] += math.dist(antes, (ev.x, ev.y))
                antes = (ev.x, ev.y)
            elif ev.tipo in (Tipo.CLIQUE, Tipo.DIREITO, Tipo.DISPARO, Tipo.CONTINUO_INICIO):
                acoes.append(_Acao(amostra.t, ev.gesto, *chave))
            elif ev.tipo is Tipo.ARRASTO_INICIO:
                acoes.append(_Acao(amostra.t, "arrastar", *chave))
    return acoes, visto


def _acertou(rotulo: str, acoes: list[_Acao], visto: dict[str, float]) -> bool:
    rotulo = _GESTO_DO_ROTULO.get(rotulo, rotulo)
    feitas = [a.gesto for a in acoes]
    if rotulo == LIVRE:
        return not feitas
    if rotulo == "mover":
        return visto.get("andou", 0.0) > 0.05
    if rotulo == "pausa":
        return bool(visto.get("pausa"))
    if rotulo == "duplo_clique":
        cliques = [a.t for a in acoes if a.gesto == "clique"]
        return len(cliques) == 2 and cliques[1] - cliques[0] <= DUPLO_CLIQUE
    if rotulo == "clique" or rotulo.startswith("deslizar"):
        return feitas.count(rotulo) == 1
    return rotulo in feitas


_PERMITIDOS = {
    "arrastar": {"arrastar", "clique"},
    "duplo_clique": {"clique"},
    LIVRE: set(),
}


def avaliar(
    proporcao: float, amostras: Sequence[Amostra], config: Config, perfil: str = GERAL,
) -> dict[str, Resultado]:
    acoes, visto = _reproduzir(proporcao, amostras, config, perfil)
    saida: dict[str, Resultado] = {}
    tempos: dict[tuple[str, int], list[float]] = {}
    com_mao: dict[tuple[str, int], int] = defaultdict(int)
    for amostra in amostras:
        if amostra.rotulo:
            chave = (amostra.rotulo, amostra.repeticao)
            tempos.setdefault(chave, []).append(amostra.t)
            com_mao[chave] += bool(amostra.maos)
    for (rotulo, rep), ts in tempos.items():
        r = saida.setdefault(rotulo, Resultado())
        daqui = [a for a in acoes if (a.rotulo, a.repeticao) == (rotulo, rep)]
        r.repeticoes += 1
        r.segundos += ts[-1] - ts[0]
        r.acertos += _acertou(rotulo, daqui, visto.get((rotulo, rep), {}))
        r.sem_mao += rotulo != LIVRE and com_mao[rotulo, rep] < len(ts) / 2
        permitidos = _PERMITIDOS.get(rotulo, {_GESTO_DO_ROTULO.get(rotulo, rotulo)})
        for acao in daqui:
            if acao.gesto not in permitidos:
                r.acidentais[acao.gesto] = r.acidentais.get(acao.gesto, 0) + 1
    soltas = [a for a in acoes if not a.rotulo]
    if soltas:
        r = saida.setdefault("(entre gestos)", Resultado())
        for acao in soltas:
            r.acidentais[acao.gesto] = r.acidentais.get(acao.gesto, 0) + 1
    return saida


def relatorio(resultados: dict[str, Resultado]) -> str:
    linhas = [f"{'gesto':<20}{'acertos':>12}   disparos acidentais"]
    for rotulo, r in resultados.items():
        acertos = f"{r.acertos}/{r.repeticoes}" if r.repeticoes else "-"
        extras = ", ".join(f"{g} x{n}" for g, n in sorted(r.acidentais.items())) or "nenhum"
        linhas.append(f"{rotulo:<20}{acertos:>12}   {extras}")
    feitos = [r for rotulo, r in resultados.items() if rotulo != LIVRE]
    total = sum(r.repeticoes for r in feitos)
    certos = sum(r.acertos for r in feitos)
    acidentais = sum(sum(r.acidentais.values()) for r in resultados.values())
    if total:
        linhas.append(f"\nAcertos: {certos} de {total} ({100 * certos / total:.0f}%)")
    linhas.append(f"Disparos acidentais: {acidentais}")
    return "\n".join(linhas)


_NOMES = {p.rotulo: p.titulo for p in GUIADO} | {
    "mover": "Mover", "joia": "Joia", "tres_dedos": "Três dedos", "quatro_dedos": "Quatro dedos", "rock": "Rock",
    "(entre gestos)": "Entre um gesto e outro"}


def resumo(proporcao: float, amostras: Sequence[Amostra], config: Config, perfil: str = GERAL) -> str:
    resultados = avaliar(proporcao, amostras, config, perfil)
    linhas = ["", "RESULTADO", ""]
    for rotulo, r in resultados.items():
        if rotulo == LIVRE or not r.repeticoes:
            continue
        nota = "" if r.acertos == r.repeticoes else "   <- falhou"
        if r.sem_mao:
            nota += f" (a câmera não viu a mão em {r.sem_mao})"
        linhas.append(f"  {_NOMES.get(rotulo, rotulo) + ' ':.<34} {r.acertos} de {r.repeticoes}{nota}")
    if LIVRE in resultados:
        n = sum(resultados[LIVRE].acidentais.values())
        linhas += ["", f"Agindo naturalmente: {'nada disparou' if not n else f'{n} disparo(s) sem querer'}"]
    trocas = [f"  {_NOMES.get(gesto, gesto)}, {n}x, durante \"{_NOMES.get(rotulo, rotulo)}\""
              for rotulo, r in resultados.items() for gesto, n in sorted(r.acidentais.items())]
    linhas += ["Disparos fora de hora:", *(trocas or ["  nenhum"])]
    if len(amostras) > 1 and amostras[-1].t > amostras[0].t:
        linhas += ["", f"Câmera: {(len(amostras) - 1) / (amostras[-1].t - amostras[0].t):.0f} quadros por segundo"]
    return "\n".join(linhas)


def _quadros(camera: Any, rastreador: Any, fim: float) -> Iterator[tuple[float, list[HandLandmarks]]]:
    import cv2

    sequencia = 0
    while time.perf_counter() < fim:
        imagem, sequencia = camera.read_new(sequencia, timeout=0.1, mirror=True)
        if imagem is not None:
            agora = time.perf_counter()
            yield agora, rastreador.process(cv2.cvtColor(imagem, cv2.COLOR_BGR2RGB))


@contextmanager
def _estudio(caminho: Path, indice: int) -> Iterator[Any]:
    from .motor import _nova_camera, _novo_rastreador

    rastreador = _novo_rastreador(2)
    camera = _nova_camera(indice)
    try:
        camera.open()
        imagem, _ = camera.read_new(0, timeout=5.0)
        if imagem is None:
            raise RuntimeError("a câmera abriu mas não entrega imagem")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with open(caminho, "x", encoding="utf-8") as arquivo:
            arquivo.write(linha_cabecalho(imagem.shape[1] / imagem.shape[0]) + "\n")
            inicio = time.perf_counter()

            def trecho(rotulo: str, rep: int, duracao: float) -> int:
                com_mao = 0
                for t, maos in _quadros(camera, rastreador, time.perf_counter() + duracao):
                    com_mao += bool(maos)
                    arquivo.write(linha_quadro(Amostra(t - inicio, rotulo, rep, maos)) + "\n")
                return com_mao

            yield trecho
    finally:
        camera.close()
        rastreador.close()


def _repetir(trecho: Any, rotulo: str, vezes: int, preparar: float, segundos: float) -> None:
    for rep in range(vezes):
        print(f"   {rep + 1} de {vezes}: prepare...", end=" ", flush=True)
        trecho("", 0, preparar)
        print("JÁ!", end=" ", flush=True)
        com_mao = trecho(rotulo, rep, segundos)
        print("ok" if com_mao or rotulo == LIVRE else "(não vi a sua mão)", flush=True)


def gravar(caminho: Path, indice: int, rotulos: Sequence[str], repeticoes: int) -> None:
    with _estudio(caminho, indice) as trecho:
        for rotulo in rotulos:
            instrucao, duracao = ROTEIRO[rotulo]
            vezes = 1 if rotulo == LIVRE else repeticoes
            print(f"\n== {rotulo}: {instrucao} ({vezes}x)", flush=True)
            trecho("", 0, 3.0)
            _repetir(trecho, rotulo, vezes, 1.2, duracao)


def gravar_guiado(caminho: Path, indice: int) -> None:
    print("Vamos testar como o Aceno entende a SUA mão. Leva 2 minutos.\n"
          "Nada é clicado no computador e nenhuma imagem é gravada, só a posição dos dedos.\n\n"
          "Você vai fazer, nesta ordem:")
    for numero, passo in enumerate(GUIADO, 1):
        print(f"  {numero:>2}. {passo.titulo}: {passo.instrucao}")
    print("\nA cada JÁ!, faça o gesto uma vez e volte para a mão aberta.\nAbrindo a câmera...", flush=True)
    with _estudio(caminho, indice) as trecho:
        print("Quando estiver pronto, mostre a mão aberta para a câmera.", flush=True)
        for _ in range(ESPERAR_MAO):
            if trecho("", 0, 1.0) >= 5:
                break
        else:
            raise RuntimeError("não vi nenhuma mão; confira a luz e se a câmera está virada para você")
        for numero, passo in enumerate(GUIADO, 1):
            vezes = "" if passo.vezes == 1 else f"  ({passo.vezes} vezes)"
            print(f"\n[{numero} de {len(GUIADO)}] {passo.titulo.upper()}{vezes}\n"
                  f"   {passo.instrucao}", flush=True)
            trecho("", 0, LER)
            _repetir(trecho, passo.rotulo, passo.vezes, PREPARAR, passo.segundos)
    print("\nPronto, pode descansar a mão.", flush=True)


def _arquivo_novo() -> Path:
    from .armazenamento import caminho_padrao

    return caminho_padrao().parent / "gravacoes" / time.strftime("%Y-%m-%d_%H-%M-%S.jsonl")


def principal(argumentos: Optional[Sequence[str]] = None) -> int:
    from core.camera import CameraOpenError

    from .armazenamento import carregar

    parser = argparse.ArgumentParser(prog="python -m aceno.motor.gravador", description="Grava os pontos da mão e avalia o reconhecimento.",
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("comando", choices=("guiado", "gravar", "avaliar"))
    parser.add_argument("arquivo", type=Path, nargs="?",
                        help="no guiado é opcional: vai para %%APPDATA%%/Aceno/gravacoes")
    parser.add_argument("--camera", type=int, help="índice da câmera (padrão: a configurada)")
    parser.add_argument("--gestos", nargs="+", choices=list(ROTEIRO), default=PADRAO, metavar="GESTO",
                        help=f"quais gravar: {', '.join(ROTEIRO)}")
    parser.add_argument("--repeticoes", type=int, default=5)
    parser.add_argument("--perfil", default=GERAL, help="perfil usado na avaliação")
    opcoes = parser.parse_args(argumentos)
    if opcoes.arquivo is None:
        if opcoes.comando != "guiado":
            parser.error("diga o nome do arquivo")
        opcoes.arquivo = _arquivo_novo()
    if opcoes.comando != "avaliar" and opcoes.arquivo.exists():
        print(f"{opcoes.arquivo} já existe; escolha outro nome.", file=sys.stderr)
        return 2
    for saida in (sys.stdout, sys.stderr):
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    config = carregar()
    indice = config.ajustes.camera if opcoes.camera is None else opcoes.camera
    try:
        if opcoes.comando == "guiado":
            gravar_guiado(opcoes.arquivo, indice)
            print(resumo(*ler_gravacao(opcoes.arquivo), config, opcoes.perfil))
            print(f"\nGravação guardada em {opcoes.arquivo}")
        elif opcoes.comando == "gravar":
            gravar(opcoes.arquivo, indice, opcoes.gestos, max(1, opcoes.repeticoes))
            print(f"\nGravado em {opcoes.arquivo}. Agora: python -m aceno.motor.gravador avaliar "
                  f"\"{opcoes.arquivo}\"")
        else:
            proporcao, amostras = ler_gravacao(opcoes.arquivo)
            mostrar = resumo if any(a.rotulo == "direito_inclinado" for a in amostras) else (
                lambda *partes: relatorio(avaliar(*partes)))
            print(mostrar(proporcao, amostras, config, opcoes.perfil))
    except KeyboardInterrupt:
        print("\nInterrompido; o que já foi gravado continua no arquivo.")
        return 1
    except CameraOpenError:
        print("Erro: não consegui abrir a câmera. Feche o Aceno e outros programas que a usam.",
              file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal())
