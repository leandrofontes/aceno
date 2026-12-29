from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QWidget

from ..textos import nome_atalho, t
from .componentes import botao, coluna, linha, rotulo

MODIFICADORES = ("ctrl", "alt", "shift", "win")
_ESPECIAIS = {
    Qt.Key_Left: "left", Qt.Key_Right: "right", Qt.Key_Up: "up", Qt.Key_Down: "down", Qt.Key_Return: "enter",
    Qt.Key_Enter: "enter", Qt.Key_Escape: "esc", Qt.Key_Space: "space", Qt.Key_Tab: "tab", Qt.Key_Backtab: "tab",
    Qt.Key_Backspace: "backspace", Qt.Key_Delete: "delete", Qt.Key_Insert: "insert", Qt.Key_Home: "home",
    Qt.Key_End: "end", Qt.Key_PageUp: "pageup", Qt.Key_PageDown: "pagedown", Qt.Key_Print: "printscreen",
    Qt.Key_Menu: "apps", Qt.Key_MediaPlay: "playpause", Qt.Key_MediaTogglePlayPause: "playpause",
    Qt.Key_MediaNext: "nexttrack", Qt.Key_MediaPrevious: "prevtrack", Qt.Key_VolumeUp: "volumeup",
    Qt.Key_VolumeDown: "volumedown", Qt.Key_VolumeMute: "volumemute", Qt.Key_Back: "browserback",
    Qt.Key_Forward: "browserforward", Qt.Key_Plus: "add", Qt.Key_Pause: "pause",
}
_SO_MODIFICADOR = {Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr, Qt.Key_CapsLock, Qt.Key_NumLock}
_PELO_CODIGO = {0xBC: ",", 0xBE: ".", 0xBD: "-", 0xBB: "="}


def nome_da_tecla(evento) -> str:
    tecla = Qt.Key(evento.key()) if evento.key() in Qt.Key._value2member_map_ else None
    if tecla in _SO_MODIFICADOR:
        return ""
    if tecla in _ESPECIAIS:
        return _ESPECIAIS[tecla]
    if tecla is not None and Qt.Key_F1 <= tecla <= Qt.Key_F24:
        return f"f{tecla - Qt.Key_F1 + 1}"
    codigo = evento.nativeVirtualKey()
    if 0x30 <= codigo <= 0x39 or 0x41 <= codigo <= 0x5A:
        return chr(codigo).lower()
    if codigo in _PELO_CODIGO:
        return _PELO_CODIGO[codigo]
    if tecla is not None and 0x21 <= int(tecla) <= 0x7E:
        return chr(int(tecla)).lower()
    return ""


class _Visor(QFrame):
    capturada = Signal(str, tuple)
    desistiu = Signal()
    gravando = False

    def __init__(self):
        super().__init__()
        self.setProperty("vidro", "cartao")
        self.setFixedHeight(58)
        self.texto = rotulo("", "subtitulo")
        self.texto.setAlignment(Qt.AlignCenter)
        c = coluna(0, (12, 6, 12, 6))
        c.addWidget(self.texto)
        self.setLayout(c)

    def comecar(self) -> None:
        self.gravando = True
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()

    def parar(self) -> None:
        self.gravando = False
        self.setFocusPolicy(Qt.NoFocus)

    def event(self, evento):
        if self.gravando and evento.type() in (QEvent.KeyPress, QEvent.ShortcutOverride):
            evento.accept()
            if evento.type() == QEvent.KeyPress:
                self._tecla(evento)
            return True
        return super().event(evento)

    def _tecla(self, evento) -> None:
        nome = nome_da_tecla(evento)
        if not nome:
            return
        m = evento.modifiers()
        juntas = tuple(n for n, q in (("ctrl", Qt.ControlModifier), ("alt", Qt.AltModifier),
                                      ("shift", Qt.ShiftModifier), ("win", Qt.MetaModifier)) if m & q)
        self.parar()
        self.capturada.emit(nome, juntas)

    def focusOutEvent(self, evento):
        if self.gravando:
            self.parar()
            self.desistiu.emit()
        super().focusOutEvent(evento)


class CampoDeAtalho(QWidget):
    mudou = Signal(str)

    def __init__(self, valor: str = ""):
        super().__init__()
        self._tecla = ""
        self.visor = _Visor()
        self.visor.setAccessibleName(t("acao.atalho.campo"))
        self.visor.capturada.connect(self._capturou)
        self.visor.desistiu.connect(self._mostrar)
        self.gravar = botao(t("acao.atalho.gravar"), self._comecar, "", "gravar")
        self._chaves = {}
        teclas = linha(espaco=8)
        for nome in MODIFICADORES:
            b = botao(nome_atalho(nome), tipo="tecla")
            b.setCheckable(True)
            b.clicked.connect(self._avisar)
            self._chaves[nome] = b
            teclas.addWidget(b, 1)
        c = coluna(10)
        self.setLayout(c)
        h = linha(self.visor, self.gravar)
        h.setStretch(0, 1)
        c.addLayout(h)
        c.addLayout(teclas)
        self._limite = QTimer(self, singleShot=True, interval=8000)
        self._limite.timeout.connect(self._esgotou)
        self.definir(valor)

    @property
    def valor(self) -> str:
        if not self._tecla:
            sos = [m for m in MODIFICADORES if self._chaves[m].isChecked()]
            return "win" if sos == ["win"] else ""
        return "+".join([m for m in MODIFICADORES if self._chaves[m].isChecked()] + [self._tecla])

    def definir(self, valor: str) -> None:
        partes = [p for p in (valor[:-1] + "add" if valor.endswith("++") else valor).split("+") if p]
        for nome, b in self._chaves.items():
            b.setChecked(nome in partes)
        self._tecla = next((p for p in partes if p not in MODIFICADORES), "")
        self._mostrar()

    def _comecar(self) -> None:
        self.visor.comecar()
        self.visor.texto.setText(t("acao.atalho.gravando"))
        self._limite.start()

    def _esgotou(self) -> None:
        if self.visor.gravando:
            self.visor.parar()
            self._mostrar()
            self.gravar.setFocus()

    def _capturou(self, tecla: str, juntas: tuple) -> None:
        self._tecla = tecla
        for nome in juntas:
            self._chaves[nome].setChecked(True)
        if juntas:
            for nome, b in self._chaves.items():
                b.setChecked(nome in juntas)
        self.gravar.setFocus()
        self._avisar()

    def _avisar(self) -> None:
        self._mostrar()
        self.mudou.emit(self.valor)

    def _mostrar(self) -> None:
        valor = self.valor
        soltos = "+".join(m for m in MODIFICADORES if self._chaves[m].isChecked())
        texto = nome_atalho(valor or soltos)
        self.visor.texto.setText(texto or t("acao.atalho.vazio"))
        self.visor.texto.setEnabled(bool(texto))
