from __future__ import annotations

import ctypes
import ntpath
import os
import sys
from ctypes import wintypes
from typing import Optional

from ..contratos import GESTOS, Acao, Config, ConfigGesto, Perfil, TipoAcao

GERAL = "geral"
VISUALIZADOR_DE_FOTOS = "photoviewer.dll"
CONFIGURAVEIS = {g.id: g for g in GESTOS if g.configuravel}


def _atalho(valor: str) -> Acao:
    return Acao(TipoAcao.ATALHO, valor)


_FABRICA = {
    "deslizar_esquerda": ConfigGesto(acao=_atalho("right"), confirmacao_ms=0, intervalo_ms=400),
    "deslizar_direita": ConfigGesto(acao=_atalho("left"), confirmacao_ms=0, intervalo_ms=400),
    "rolar": ConfigGesto(acao=Acao(TipoAcao.ROLAGEM), confirmacao_ms=0, intervalo_ms=0),
    "zoom": ConfigGesto(acao=Acao(TipoAcao.ZOOM), confirmacao_ms=0, intervalo_ms=0),
    "joia": ConfigGesto(acao=_atalho("playpause"), confirmacao_ms=500, intervalo_ms=1000),
    "tres_dedos": ConfigGesto(acao=_atalho("win+tab"), confirmacao_ms=500, intervalo_ms=1000),
    "quatro_dedos": ConfigGesto(acao=_atalho("win+shift+s"), confirmacao_ms=500, intervalo_ms=1000),
    "rock": ConfigGesto(acao=_atalho("win+d"), confirmacao_ms=500, intervalo_ms=1000),
}


def de_fabrica(gesto_id: str) -> ConfigGesto:
    modelo = _FABRICA.get(gesto_id, ConfigGesto(acao=Acao(), confirmacao_ms=500, intervalo_ms=1000))
    gesto = CONFIGURAVEIS.get(gesto_id)
    return ConfigGesto(
        ligado=gesto.ligado if gesto else True,
        acao=modelo.acao,
        confirmacao_ms=modelo.confirmacao_ms,
        sensibilidade=50,
        intervalo_ms=modelo.intervalo_ms,
    )


def perfis_de_fabrica() -> list[Perfil]:
    def troca(**acoes: Acao) -> dict[str, ConfigGesto]:
        return {gesto: ConfigGesto(acao=acao) for gesto, acao in acoes.items()}

    volume = Acao(TipoAcao.VOLUME)
    return [
        Perfil(GERAL, "Geral", [], {g: de_fabrica(g) for g in CONFIGURAVEIS}),
        Perfil("navegador", "Navegador",
               ["chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"],
               troca(deslizar_esquerda=_atalho("alt+right"), deslizar_direita=_atalho("alt+left"))),
        Perfil("fotos", "Fotos", ["photos.exe", "microsoft.photos.exe"], {}),
        Perfil("visualizador", "Visualizador de Fotos", [VISUALIZADOR_DE_FOTOS],
               troca(zoom=Acao(TipoAcao.RODA))),
        Perfil("apresentacoes", "Apresentações", ["powerpnt.exe"], {}),
        Perfil("musica", "Música e vídeo", ["spotify.exe", "vlc.exe"],
               troca(deslizar_esquerda=_atalho("nexttrack"), deslizar_direita=_atalho("prevtrack"),
                     rolar=volume)),
    ]


def resolver(config: Config, perfil_id: str, gesto_id: str) -> ConfigGesto:
    por_id = {p.id: p for p in config.perfis}
    saida = de_fabrica(gesto_id)
    for perfil in (por_id.get(GERAL), por_id.get(perfil_id)):
        cfg = perfil.gestos.get(gesto_id) if perfil else None
        if cfg is None:
            continue
        for campo, valor in vars(cfg).items():
            if valor is not None:
                setattr(saida, campo, valor)
    return saida


def resolver_todos(config: Config, perfil_id: str) -> dict[str, ConfigGesto]:
    ids = [*CONFIGURAVEIS, *(p.id for p in config.gestos_proprios)]
    return {gesto: resolver(config, perfil_id, gesto) for gesto in ids}


def perfil_do_programa(config: Config, exe: str) -> str:
    exe = ntpath.basename(exe).lower()
    if exe:
        for perfil in config.perfis:
            if perfil.id != GERAL and exe in (p.lower() for p in perfil.programas):
                return perfil.id
    return GERAL


_HOSPEDEIRO = "applicationframehost.exe"
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def programa_hospedado(exe: str, classe: str) -> str:
    if exe in ("dllhost.exe", "rundll32.exe") and classe.startswith("Photo_"):
        return VISUALIZADOR_DE_FOTOS
    return exe


class ProgramaAtivo:
    def __init__(self, intervalo: float = 0.2) -> None:
        self._intervalo = intervalo
        self._consultado = float("-inf")
        self._janela: Optional[int] = None
        self._nome = ""
        self._api = _Api() if sys.platform == "win32" else None

    def consultar(self, agora: float) -> str:
        if self._api is None or agora - self._consultado < self._intervalo:
            return self._nome
        self._consultado = agora
        janela = self._api.janela_ativa()
        if janela and (janela != self._janela or self._nome in ("", _HOSPEDEIRO)):
            self._janela = janela
            self._nome = self._api.programa(janela)
        return self._nome


class _Api:
    def __init__(self) -> None:
        self._user = user = ctypes.WinDLL("user32")
        self._kernel = kernel = ctypes.WinDLL("kernel32")
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        self._retorno = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user.EnumChildWindows.argtypes = [wintypes.HWND, self._retorno, wintypes.LPARAM]
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]

    def janela_ativa(self) -> int:
        return self._user.GetForegroundWindow() or 0

    def _pid(self, janela: int) -> int:
        pid = wintypes.DWORD()
        self._user.GetWindowThreadProcessId(janela, ctypes.byref(pid))
        return pid.value

    def _classe(self, janela: int) -> str:
        nome = ctypes.create_unicode_buffer(256)
        self._user.GetClassNameW(janela, nome, len(nome))
        return nome.value

    def _executavel(self, pid: int) -> str:
        processo = self._kernel.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not processo:
            return ""
        try:
            nome = ctypes.create_unicode_buffer(1024)
            tamanho = wintypes.DWORD(len(nome))
            if not self._kernel.QueryFullProcessImageNameW(processo, 0, nome, ctypes.byref(tamanho)):
                return ""
            return os.path.basename(nome.value).lower()
        finally:
            self._kernel.CloseHandle(processo)

    def programa(self, janela: int) -> str:
        dono = self._pid(janela)
        nome = self._executavel(dono)
        if nome != _HOSPEDEIRO:
            return programa_hospedado(nome, self._classe(janela))
        encontrado: list[int] = []

        def visitar(filha: int, _: int) -> bool:
            pid = self._pid(filha)
            if pid and pid != dono:
                encontrado.append(pid)
                return False
            return True

        self._user.EnumChildWindows(janela, self._retorno(visitar), 0)
        return self._executavel(encontrado[0]) if encontrado else nome
