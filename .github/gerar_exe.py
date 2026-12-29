import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

DISPENSAVEIS = ("opencv_videoio_ffmpeg", "opengl32sw", "dxcompiler", "PySide6/translations", "PySide6/plugins/tls",
                "PySide6/plugins/networkinformation", "qdirect2d", "qminimal", "qoffscreen", "qtiff", "qwebp",
                "qpdf", "qtga", "qwbmp", "qicns", "Qt6Pdf", "Qt6Quick", "Qt6Qml", "Qt6VirtualKeyboard",
                "libcrypto-3-x64", "libssl-3-x64", "cv2/data/")

MEDIAPIPE = "0.10.31"

SPEC = """
a = Analysis([{entrada!r}], pathex=[{raiz!r}],
             datas=[({recursos!r}, "recursos"), ({modelo!r}, "core/models"), ({licenca!r}, ".")],
             binaries=[({mediapipe!r}, "mediapipe/tasks/c")],
             hiddenimports=["core.hologram_overlay", "core.hologram_gl_backend"],
             excludes=["tkinter", "unittest", "pydoc", "matplotlib", "PIL", "fontTools", "pytest", "IPython"])
def util(item):
    nome = item[0].replace("\\\\", "/")
    return not any(parte in nome for parte in {dispensaveis!r})
a.binaries = [b for b in a.binaries if util(b)]
a.datas = [d for d in a.datas if util(d)]
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="Aceno", console=False, icon={icone!r}, upx=False)
"""


def main() -> None:
    import mediapipe

    if mediapipe.__version__ != MEDIAPIPE:
        sys.exit(f"MediaPipe {mediapipe.__version__} instalado; o Aceno usa só a {MEDIAPIPE}.")

    montagem = RAIZ / "build"
    montagem.mkdir(exist_ok=True)
    spec = montagem / "Aceno.spec"
    spec.write_text(SPEC.format(
        entrada=str(RAIZ / "main.py"), raiz=str(RAIZ), recursos=str(RAIZ / "recursos"),
        modelo=str(RAIZ / "core" / "models" / "hand_landmarker.task"), licenca=str(RAIZ / "LICENSE"),
        mediapipe=str(Path(mediapipe.__file__).parent / "tasks" / "c" / "libmediapipe.dll"),
        dispensaveis=DISPENSAVEIS, icone=str(RAIZ / "recursos" / "icones" / "aceno.ico")), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--workpath",
                    str(montagem), "--distpath", str(RAIZ / "dist"), str(spec)], check=True)
    programa = RAIZ / "dist" / "Aceno.exe"
    relatorio = montagem / "conferir.txt"
    relatorio.unlink(missing_ok=True)
    if subprocess.run([str(programa), "--conferir", str(relatorio)], timeout=120).returncode:
        sys.exit(relatorio.read_text(encoding="utf-8") if relatorio.exists() else "O .exe não abriu.")
    print(f"Pronto: {programa} ({programa.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
