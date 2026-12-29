import os

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QImage, QPainter, QPalette, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget

from .caminhos import recurso

FUNDO = "#070c11"
FUNDO_MEIO = "#0c161e"
FUNDO_LUZ = "#17303c"
CAMPO = "#111c25"
TEXTO = "#e6eef2"
APAGADO = "#a9bac4"
FRACO = "#7d919d"
CIANO = "#8fd6ea"
CIANO_LINHA = "#7fd0e8"
CIANO_ESCURO = "#5fb4cd"
COBRE = "#d9a77c"
PERIGO = "#e79a8b"
INATIVO = "#5b7684"
BORDA = "rgba(170,210,230,{})"

TEXTO_FONTE = "Inter"
TITULO_FONTE = "Outfit"


def cor(hexa: str, alfa: float = 1.0) -> QColor:
    c = QColor(hexa)
    c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


def misturar(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF(), b.getRgbF())))


def fonte(tamanho: int, peso: int = 400, titulo: bool = False) -> QFont:
    f = QFont(TITULO_FONTE if titulo else TEXTO_FONTE)
    f.setPixelSize(tamanho)
    f.setWeight(QFont.Weight(peso))
    f.setHintingPreference(QFont.PreferNoHinting)
    return f


def _carregar_fontes() -> None:
    global TEXTO_FONTE, TITULO_FONTE
    if QFontDatabase.addApplicationFont(str(recurso("fontes", "Inter.ttf"))) < 0:
        TEXTO_FONTE = "Segoe UI Variable Text"
    if QFontDatabase.addApplicationFont(str(recurso("fontes", "Outfit.ttf"))) < 0:
        TITULO_FONTE = "Segoe UI Variable Display"


class _FocoDoTeclado(QObject):
    def eventFilter(self, alvo, evento):
        tipo = evento.type()
        if tipo in (QEvent.FocusIn, QEvent.FocusOut) and isinstance(alvo, QWidget):
            ligado = tipo == QEvent.FocusIn and evento.reason() in (
                Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
            if bool(alvo.property("foco")) != ligado:
                alvo.setProperty("foco", ligado)
                alvo.style().unpolish(alvo)
                alvo.style().polish(alvo)
                alvo.update()
        return False


def aplicar(app: QApplication) -> None:
    _carregar_fontes()
    app.setStyle("Fusion")
    app.setFont(fonte(14))
    p = QPalette()
    for papel, valor in ((QPalette.Window, FUNDO_MEIO), (QPalette.Base, CAMPO), (QPalette.Button, CAMPO),
                         (QPalette.WindowText, TEXTO), (QPalette.Text, TEXTO), (QPalette.ButtonText, TEXTO),
                         (QPalette.Highlight, "#27566a"), (QPalette.HighlightedText, "#ffffff"),
                         (QPalette.PlaceholderText, FRACO), (QPalette.ToolTipBase, CAMPO),
                         (QPalette.ToolTipText, TEXTO), (QPalette.Link, CIANO_LINHA)):
        p.setColor(papel, QColor(valor))
    app.setPalette(p)
    app.setStyleSheet(_folha())
    app._foco_do_teclado = _FocoDoTeclado(app)
    app.installEventFilter(app._foco_do_teclado)


def _folha() -> str:
    seta = recurso("simbolos", "seta_baixo_apagada.svg").as_posix()
    return f"""
* {{ outline: 0; }}
QWidget {{ color: {TEXTO}; }}
QToolTip {{ background: {CAMPO}; color: {TEXTO}; border: 1px solid #2a3f4a; padding: 6px 8px; }}
QLabel {{ background: transparent; }}
QLabel[papel="titulo"] {{ font-family: "{TITULO_FONTE}"; font-size: 30px; font-weight: 500; }}
QLabel[papel="subtitulo"] {{ font-family: "{TITULO_FONTE}"; font-size: 18px; font-weight: 500; }}
QLabel[papel="rotulo"] {{ font-weight: 500; }}
QLabel[papel="apagado"] {{ color: {APAGADO}; }}
QLabel[papel="pequeno"] {{ color: {APAGADO}; font-size: 13px; }}
QLabel[papel="valor"] {{ color: {CIANO}; }}
QLabel[papel="cobre"] {{ color: {COBRE}; font-size: 13px; }}
QLabel[papel="erro"] {{ color: {PERIGO}; font-size: 13px; }}

QFrame[vidro="painel"] {{
  border: 1px solid {BORDA.format('.15')}; border-radius: 18px;
  background: qlineargradient(x1:0,y1:0,x2:.45,y2:1, stop:0 rgba(170,210,230,.115), stop:1 rgba(170,210,230,.04)); }}
QFrame[vidro="cartao"] {{
  border: 1px solid {BORDA.format('.13')}; border-radius: 12px; background: rgba(160,200,220,.05); }}
QFrame[vidro="folha"] {{
  border: 1px solid {BORDA.format('.24')}; border-radius: 18px;
  background: qlineargradient(x1:0,y1:0,x2:.35,y2:1, stop:0 #1a2c37, stop:1 #101c25); }}
QFrame[linha="true"] {{ background: {BORDA.format('.13')}; border: 0; }}

QPushButton {{
  min-height: 42px; padding: 0 16px; border: 1px solid {BORDA.format('.25')}; border-radius: 10px;
  background: rgba(160,200,220,.08); }}
QPushButton:hover {{ background: rgba(160,200,220,.14); border-color: {BORDA.format('.36')}; }}
QPushButton:pressed {{ background: rgba(160,200,220,.05); }}
QPushButton:disabled {{ color: #5f727d; border-color: {BORDA.format('.12')}; background: rgba(160,200,220,.03); }}
QPushButton[foco="true"] {{ border: 2px solid {CIANO_LINHA}; padding: 0 15px; }}
QPushButton[tipo="principal"] {{ background: {CIANO}; color: #07141b; border: 1px solid {CIANO}; font-weight: 600; }}
QPushButton[tipo="principal"]:hover {{ background: #a5dfef; }}
QPushButton[tipo="principal"]:pressed {{ background: #79c3d9; }}
QPushButton[tipo="principal"]:disabled {{ background: #2c4753; color: #7b929d; border-color: #2c4753; }}
QPushButton[tipo="principal"][foco="true"] {{ border: 2px solid #ffffff; }}
QPushButton[tipo="perigo"] {{ color: {PERIGO}; border-color: rgba(231,154,139,.35); background: rgba(231,154,139,.06); }}
QPushButton[tipo="perigo"]:hover {{ background: rgba(231,154,139,.13); }}
QPushButton[tipo="leve"] {{ border-color: transparent; background: transparent; color: {APAGADO}; }}
QPushButton[tipo="leve"]:hover {{ color: {TEXTO}; background: rgba(160,200,220,.07); }}
QPushButton[tipo="ligacao"] {{ border-color: transparent; background: transparent; color: {CIANO_LINHA};
  text-align: left; padding: 0 1px; }}
QPushButton[tipo="ligacao"]:hover {{ color: #b5e6f4; }}
QPushButton[tipo="menu"] {{ text-align: left; padding: 0 14px; border-color: transparent; background: transparent;
  color: {APAGADO}; font-size: 15px; }}
QPushButton[tipo="menu"]:hover {{ color: {TEXTO}; background: rgba(160,200,220,.06); }}
QPushButton[tipo="menu"]:checked {{ color: #ffffff; font-weight: 500; border-color: rgba(127,208,232,.28);
  background: rgba(127,208,232,.12); }}
QPushButton[tipo="aba"] {{ border-color: transparent; background: transparent; color: {APAGADO}; padding: 0 11px;
  min-height: 40px; border-radius: 9px; }}
QPushButton[tipo="aba"]:hover {{ color: {TEXTO}; }}
QPushButton[tipo="aba"]:checked {{ color: #ffffff; background: rgba(127,208,232,.18); }}
QPushButton[tipo="apoio"] {{ text-align: left; padding: 0 14px; border-color: transparent; background: transparent;
  color: {COBRE}; font-size: 15px; }}
QPushButton[tipo="apoio"]:hover {{ background: rgba(217,167,124,.08); }}
QPushButton[tipo="item"] {{ text-align: left; padding: 0 12px; border-color: transparent; background: transparent; }}
QPushButton[tipo="item"]:hover {{ background: rgba(160,200,220,.08); }}
QPushButton[tipo="item"]:checked {{ background: rgba(127,208,232,.16); border-color: rgba(127,208,232,.35); color: #ffffff; }}
QPushButton[tipo="escolha"] {{ text-align: left; padding: 0 12px; background: {CAMPO}; }}
QPushButton[tipo="escolha"]:hover {{ background: #16242f; }}
QPushButton[tipo="tecla"] {{ min-height: 40px; padding: 0 14px; background: {CAMPO}; color: {APAGADO}; }}
QPushButton[tipo="tecla"]:checked {{ color: #ffffff; background: rgba(127,208,232,.2); border-color: {CIANO_ESCURO}; }}
QPushButton[tipo="menu"][foco="true"], QPushButton[tipo="aba"][foco="true"], QPushButton[tipo="item"][foco="true"],
QPushButton[tipo="leve"][foco="true"], QPushButton[tipo="ligacao"][foco="true"], QPushButton[tipo="apoio"][foco="true"],
QPushButton[tipo="escolha"][foco="true"], QPushButton[tipo="tecla"][foco="true"], QPushButton[tipo="perigo"][foco="true"]
  {{ border: 2px solid {CIANO_LINHA}; }}

QLineEdit, QComboBox {{
  min-height: 42px; padding: 0 12px; border: 1px solid {BORDA.format('.25')}; border-radius: 10px;
  background: {CAMPO}; selection-background-color: #27566a; }}
QLineEdit:focus, QComboBox[foco="true"] {{ border: 2px solid {CIANO_LINHA}; padding: 0 11px; }}
QLineEdit:disabled, QComboBox:disabled {{ color: #5f727d; }}
QComboBox:hover {{ background: #16242f; }}
QComboBox::drop-down {{ border: 0; width: 34px; }}
QComboBox::down-arrow {{ image: url("{seta}"); width: 16px; height: 16px; }}
QComboBox QAbstractItemView {{ background: {CAMPO}; border: 1px solid #2f4754; border-radius: 0; padding: 4px;
  outline: 0; selection-background-color: rgba(127,208,232,.22); }}
QComboBox QAbstractItemView::item {{ min-height: 40px; padding: 0 8px; }}

QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: rgba(170,210,230,.2); border-radius: 4px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: rgba(170,210,230,.36); }}
QScrollBar[foco="true"]::handle:vertical {{ background: {CIANO_LINHA}; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: rgba(170,210,230,.2); border-radius: 4px; min-width: 40px; }}
QScrollBar::handle:horizontal:hover {{ background: rgba(170,210,230,.36); }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: 0;
  width: 0; height: 0; }}

QMenu {{ background: {CAMPO}; border: 1px solid #2f4754; padding: 6px; }}
QMenu::item {{ padding: 9px 26px 9px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: rgba(127,208,232,.18); }}
QMenu::separator {{ height: 1px; background: #243640; margin: 6px 8px; }}
"""


_grao: QPixmap | None = None


def _textura() -> QPixmap:
    global _grao
    if _grao is None:
        lado = 128
        dados = bytearray()
        for b in os.urandom(lado * lado):
            dados += bytes((255, 255, 255, b % 7))
        _grao = QPixmap.fromImage(QImage(bytes(dados), lado, lado, lado * 4, QImage.Format_RGBA8888).copy())
    return _grao


def pintar_fundo(pintor: QPainter, largura: int, altura: int) -> None:
    g = QRadialGradient(0.52, 0.38, 0.78)
    g.setCoordinateMode(QRadialGradient.ObjectMode)
    for parada, valor in ((0, FUNDO_LUZ), (0.28, "#112530"), (0.55, FUNDO_MEIO), (1, FUNDO)):
        g.setColorAt(parada, QColor(valor))
    pintor.fillRect(0, 0, largura, altura, QBrush(g))
    pintor.drawTiledPixmap(0, 0, largura, altura, _textura())
