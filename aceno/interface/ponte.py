from __future__ import annotations

import copy
import secrets

from ..contratos import GESTOS, Config, ConfigGesto, GestoProprio, MaoLida, Perfil

from ..motor.armazenamento import (MAX_GESTOS_PROPRIOS, MAX_PERFIS, acoes_perigosas, caminho_padrao, carregar, config_padrao, exportar_perfil, importar_perfil,
                                   salvar, validar_destino)
from ..motor.calibracao import calcular_area
from ..motor.cameras import listar as listar_cameras
from ..motor.geometria import corrigir, polegar_na_palma
from ..motor.gestos_proprios import conflito, criar_modelo
from ..motor.posturas import EXTRAS, POLEGAR_RECOLHIDO
from ..motor.perfis import perfil_do_programa, programa_hospedado, resolver

GESTO_POR_ID = {g.id: g for g in GESTOS}
FIXOS = frozenset(g.id for g in GESTOS if not g.configuravel)


def pasta_do_registro():
    return caminho_padrao().parent


def cabe_mais_um_gesto(config: Config) -> bool:
    return len(config.gestos_proprios) < MAX_GESTOS_PROPRIOS


def criar_motor(config: Config):
    from ..motor.motor import Motor
    return Motor(config)


def perfil_por_id(config: Config, perfil_id: str):
    return next((p for p in config.perfis if p.id == perfil_id), config.perfis[0])


def nome_livre(config: Config, base: str) -> str:
    usados = {p.nome.lower() for p in config.perfis}
    nome, n = base, 2
    while nome.lower() in usados:
        nome, n = f"{base} {n}", n + 1
    return nome


def novo_perfil(config: Config, nome: str, programas=()) -> Perfil:
    return Perfil("perfil_" + secrets.token_hex(4), nome_livre(config, nome), list(programas))


def proprio_por_id(config: Config, gesto_id: str) -> GestoProprio | None:
    return next((g for g in config.gestos_proprios if g.id == gesto_id), None)


def continuo(gesto_id: str) -> bool:
    gesto = GESTO_POR_ID.get(gesto_id)
    return bool(gesto and gesto.continuo)


def personalizados(config: Config, perfil_id: str, gesto_id: str) -> set[str]:
    if perfil_id == config.perfis[0].id:
        return set()
    opcoes = perfil_por_id(config, perfil_id).gestos.get(gesto_id)
    return {c for c, v in vars(opcoes).items() if v is not None} if opcoes else set()


def ajustar_gesto(config: Config, perfil_id: str, gesto_id: str, **campos) -> None:
    opcoes = perfil_por_id(config, perfil_id).gestos.setdefault(gesto_id, ConfigGesto())
    for campo, valor in campos.items():
        setattr(opcoes, campo, copy.copy(valor))


def voltar_ao_geral(config: Config, perfil_id: str, gesto_id: str) -> None:
    if perfil_id != config.perfis[0].id:
        perfil_por_id(config, perfil_id).gestos.pop(gesto_id, None)


def polegar_recolhido(mao: MaoLida) -> bool:
    return polegar_na_palma(corrigir(mao.pontos, 16 / 9)) >= POLEGAR_RECOLHIDO


__all__ = ["EXTRAS", "MAX_GESTOS_PROPRIOS", "MAX_PERFIS", "acoes_perigosas", "cabe_mais_um_gesto", "pasta_do_registro", "calcular_area", "carregar", "config_padrao", "conflito", "criar_modelo",
           "exportar_perfil", "importar_perfil", "listar_cameras", "nome_livre", "novo_perfil", "perfil_do_programa", "programa_hospedado", "resolver", "salvar", "validar_destino",
           "GESTO_POR_ID", "FIXOS", "criar_motor", "perfil_por_id", "proprio_por_id",
           "continuo", "personalizados", "ajustar_gesto", "voltar_ao_geral"]
