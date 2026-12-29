from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from unittest.mock import MagicMock

import pytest

try:
    import pyautogui
except Exception:
    _fake_pyautogui = MagicMock(name="pyautogui")
    _fake_pyautogui.size.return_value = (1920, 1080)
    _fake_pyautogui.position.return_value = (960, 540)
    sys.modules.setdefault("pyautogui", _fake_pyautogui)


_ENTRADA_REAL = ("SendInput", "SetCursorPos", "mouse_event", "keybd_event")


def _proibido(nome: str):
    def recusar(*args, **kwargs):
        raise AssertionError(f"teste tentou usar {nome} de verdade")
    return recusar


@pytest.fixture(autouse=True)
def _no_real_mouse(monkeypatch: pytest.MonkeyPatch) -> None:
    import pyautogui as gui

    if isinstance(gui, MagicMock):
        return

    for name in (
        "moveTo", "move", "moveRel", "dragTo", "dragRel", "click", "doubleClick",
        "rightClick", "mouseDown", "mouseUp", "press", "hotkey", "keyDown", "keyUp",
        "write", "typewrite", "scroll", "hscroll",
    ):
        monkeypatch.setattr(gui, name, MagicMock(name=f"pyautogui.{name}"))


@pytest.fixture(autouse=True)
def _sem_efeitos_reais(monkeypatch: pytest.MonkeyPatch, tmp_path_factory) -> None:
    if sys.platform == "win32":
        import ctypes

        for nome in _ENTRADA_REAL:
            monkeypatch.setattr(ctypes.windll.user32, nome, MagicMock(name=nome), raising=False)
        monkeypatch.setattr(os, "startfile", _proibido("os.startfile"))
    monkeypatch.setattr(os, "system", _proibido("os.system"))
    monkeypatch.setattr(webbrowser, "open", _proibido("webbrowser.open"))

    popen = subprocess.Popen

    class _SoPython(popen):
        def __init__(self, args, *resto, **opcoes) -> None:
            programa = args if isinstance(args, str) else str(list(args)[0])
            if opcoes.get("shell") or os.path.realpath(programa) != os.path.realpath(sys.executable):
                raise AssertionError(f"teste tentou abrir {programa}")
            super().__init__(args, *resto, **opcoes)

    monkeypatch.setattr(subprocess, "Popen", _SoPython)

    try:
        import cv2
    except ImportError:
        pass
    else:
        captura = cv2.VideoCapture

        def so_arquivo(origem=None, *resto):
            if isinstance(origem, int):
                raise AssertionError("teste tentou ligar a webcam")
            return captura(origem, *resto)

        monkeypatch.setattr(cv2, "VideoCapture", so_arquivo)
    monkeypatch.setenv("APPDATA", str(tmp_path_factory.getbasetemp() / "appdata"))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--gpu",
        action="store_true",
        default=False,
        help="Roda testes marcados com @pytest.mark.gpu (precisam de display/driver real).",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if config.getoption("--gpu"):
        return
    skip_gpu = pytest.mark.skip(reason="precisa --gpu (display/driver real)")
    for item in items:
        if "gpu" in item.keywords:
            item.add_marker(skip_gpu)
