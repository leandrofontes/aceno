from pathlib import Path

import mediapipe
import pytest


def test_mediapipe_instalado_nao_tem_envio_de_metricas():
    bibliotecas = list(Path(mediapipe.__file__).parent.rglob("libmediapipe.*"))
    if not bibliotecas:
        pytest.fail("biblioteca do MediaPipe não encontrada")
    for arquivo in bibliotecas:
        dados = arquivo.read_bytes().lower()
        for marca in (b"play.googleapis.com", b"clearcut", b"wininet.dll", b"winhttp.dll"):
            assert marca not in dados, f"{arquivo.name}: {marca.decode()}"
