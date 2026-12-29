import ctypes
import os
import subprocess
import sys

import pytest

from aceno.motor import entrada


@pytest.mark.skipif(sys.platform != "win32", reason="só no Windows")
def test_teclado_e_roda_reais_nao_saem_do_teste():
    saida = entrada.SaidaWindows()
    saida.tecla(0x41, True)
    saida.roda(120)
    assert ctypes.windll.user32.SendInput.call_count == 2


def test_abrir_programa_no_teste_falha(tmp_path):
    arquivo = tmp_path / "x.txt"
    arquivo.write_text("x")
    with pytest.raises(AssertionError):
        entrada.abrir_com_sistema(str(arquivo))
    with pytest.raises(AssertionError):
        subprocess.Popen(["notepad.exe"])
    with pytest.raises(AssertionError):
        os.system("echo")


def test_webcam_no_teste_falha():
    cv2 = pytest.importorskip("cv2")
    with pytest.raises(AssertionError):
        cv2.VideoCapture(0)
