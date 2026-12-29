import sys


def principal(argumentos: list[str]) -> int:
    from PySide6.QtWidgets import QApplication

    app = QApplication(argumentos)
    from aceno import NOME, VERSAO
    app.setApplicationName(NOME)
    app.setApplicationVersion(VERSAO)
    _identificar_na_barra_de_tarefas()

    from aceno.interface.instancia import Instancia
    demo = "--demo" in argumentos
    instancia = Instancia(f"{NOME}-demo") if demo else Instancia()
    if not instancia.primeira:
        instancia.chamar_a_primeira()
        instancia.liberar()
        return 0

    from aceno.interface import tema
    from aceno.interface.aplicativo import Aplicativo
    if not demo:
        from aceno.motor import registro
        registro.configurar()
    tema.aplicar(app)
    programa = Aplicativo(app, demo=demo, na_bandeja="--bandeja" in argumentos,
                          liberar_instancia=instancia.liberar)
    instancia.ao_ser_chamada(programa.abrir)
    try:
        return app.exec()
    finally:
        programa.encerrar()
        instancia.liberar()


def _conferir() -> int:
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    import ssl

    import cv2
    import numpy as np

    from aceno.interface import aplicativo, tema
    from aceno.interface.caminhos import recurso
    from aceno.motor import motor
    from core import hologram_overlay
    from core.hand_tracker import HandTracker

    tema.aplicar(app)
    rastreador = HandTracker(max_num_hands=2)
    vazio = rastreador.process(np.zeros((540, 960, 3), np.uint8))
    rastreador.close()
    return 0 if vazio == [] and recurso("icones", "aceno.ico").is_file() else 1


def _identificar_na_barra_de_tarefas() -> None:
    import ctypes
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Aceno.Aceno")
    except (AttributeError, OSError):
        pass


if __name__ == "__main__":
    if "--conferir" in sys.argv:
        try:
            sys.exit(_conferir())
        except Exception:
            import traceback
            with open(sys.argv[-1], "w", encoding="utf-8") as relatorio:
                traceback.print_exc(file=relatorio)
            sys.exit(1)
    sys.exit(principal(sys.argv))
