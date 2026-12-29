import sys
from pathlib import Path

CONGELADO = bool(getattr(sys, "frozen", False))
RAIZ = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


def recurso(*partes: str) -> Path:
    return RAIZ.joinpath("recursos", *partes)
