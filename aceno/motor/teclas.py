from __future__ import annotations

from pyautogui import KEYBOARD_KEYS

TECLAS = frozenset(KEYBOARD_KEYS) | {"win"}
MAX_TECLAS = 6
MAX_PASSOS = 20


def ler_atalho(texto: str) -> tuple[str, ...]:
    texto = texto.strip().lower()
    mais = texto == "+" or texto.endswith("++")
    corpo = texto[:-1].rstrip("+") if mais else texto
    teclas = [t.strip() for t in corpo.split("+")] if corpo else []
    if mais:
        teclas.append("+")
    if not teclas or len(teclas) > MAX_TECLAS or len(set(teclas)) != len(teclas):
        raise ValueError(f"atalho inválido: {texto[:40]!r}")
    for tecla in teclas:
        if tecla not in TECLAS:
            raise ValueError(f"tecla desconhecida: {tecla[:20]!r}")
    return tuple(teclas)


def ler_par(texto: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    passos = ler_sequencia(texto)
    if len(passos) != 2:
        raise ValueError("esperava dois atalhos")
    return passos


def ler_sequencia(texto: str) -> tuple[tuple[str, ...], ...]:
    passos = [p for p in texto.split(", ")]
    if len(passos) > MAX_PASSOS:
        raise ValueError("sequência longa demais")
    return tuple(ler_atalho(p) for p in passos)
