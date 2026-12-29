from __future__ import annotations

import atexit
import copy
import logging
import threading
import time
import weakref
from typing import Any, Callable, Optional

import config as base

from ..contratos import (
    Acao,
    Config,
    ConfigGesto,
    Disparo,
    Estado,
    Modo,
    Situacao,
    TipoAcao,
)
from .acoes import Executor, unidades_por_mao
from .entrada import Saida, SaidaWindows, tempo_duplo_clique
from .eventos import Evento, Tipo
from .luz import MedidorDeLuz
from .perfis import GERAL, ProgramaAtivo, perfil_do_programa, resolver_todos
from .ponteiro import Ponteiro
from .reconhecedor import Quadro, Reconhecedor

logger = logging.getLogger(__name__)

PARAR_MAXIMO = 2.0
ABRIR_CAMERA = 10.0
ESPERA_QUADRO = 0.05
SEM_QUADRO = 1.0
PRIMEIRO_QUADRO = 3.0
REABRIR = 8.0
TENTAR_CAMERA = 2.0
CONFERIR_TELA = 2.0
FALHAS_SEGUIDAS = 5
MSG_CAMERA = "camera_ocupada_ou_ausente"
MSG_ERRO = "erro_interno"
_CONTINUAS = (TipoAcao.ROLAGEM, TipoAcao.ZOOM, TipoAcao.VOLUME, TipoAcao.RODA, TipoAcao.TECLAS)


def _nova_camera(indice: int) -> Any:
    from core.camera import ThreadedCamera

    return ThreadedCamera(
        index=indice, width=base.CAMERA_WIDTH, height=base.CAMERA_HEIGHT, fps=base.CAMERA_FPS_TARGET)


def _novo_rastreador(maos: int) -> Any:
    from core.hand_tracker import HandTracker

    return HandTracker(
        max_num_hands=maos,
        min_detection_confidence=base.MIN_DETECTION_CONFIDENCE,
        min_tracking_confidence=base.MIN_TRACKING_CONFIDENCE,
    )


def maos_necessarias(config: Config) -> int:
    for perfil in config.perfis:
        if resolver_todos(config, perfil.id)["zoom"].ligado:
            return 2
    return 1


class Motor:
    def __init__(
        self,
        config: Config,
        *,
        nova_camera: Callable[[int], Any] = _nova_camera,
        novo_rastreador: Callable[[int], Any] = _novo_rastreador,
        saida: Optional[Saida] = None,
        programa_ativo: Optional[Callable[[float], str]] = None,
    ) -> None:
        self._config = copy.deepcopy(config)
        self._versao = 0
        self._nova_camera = nova_camera
        self._novo_rastreador = novo_rastreador
        self._programa_ativo = programa_ativo or ProgramaAtivo().consultar
        self._executor = Executor(saida or SaidaWindows(), self._falhou)
        self._trava = threading.RLock()
        self._parar = threading.Event()
        self._acordar = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._pausado = False
        self._simulando = False
        self._perfil_fixo: Optional[str] = None
        self._estado = Estado()
        self._numero = 0
        self._disparo: Optional[Disparo] = None
        self._falha: Optional[Disparo] = None
        self._aberturas: dict[int, _Abertura] = {}
        atexit.register(_ao_sair, weakref.ref(self))

    def iniciar(self) -> None:
        with self._trava:
            if self._thread is not None and self._thread.is_alive() and not self._parar.is_set():
                return
            anterior = self._thread
            self._parar = threading.Event()
            self._estado = self._retrato(Situacao.INICIANDO)
            self._executor.iniciar()
            self._thread = threading.Thread(
                target=self._rodar, args=(self._parar, anterior), name="AcenoVisao", daemon=True)
            self._thread.start()

    def parar(self) -> None:
        with self._trava:
            thread = self._thread
            self._parar.set()
            self._acordar.set()
            self._pausado = False
        self._executor.fechar()
        if thread is not None and thread is not threading.current_thread():
            thread.join(PARAR_MAXIMO)
        with self._trava:
            if self._thread is thread:
                self._estado = self._retrato(Situacao.PARADO)

    def pausar(self, sim: bool) -> None:
        self._pausado = bool(sim)
        if sim:
            self._executor.soltar()

    def simular(self, sim: bool) -> None:
        self._simulando = bool(sim)
        if sim:
            self._executor.soltar()

    def fixar_perfil(self, perfil_id: Optional[str]) -> None:
        self._perfil_fixo = perfil_id

    def aplicar(self, config: Config) -> None:
        nova = copy.deepcopy(config)
        with self._trava:
            self._config = nova
            self._versao += 1
        self._acordar.set()

    def estado(self) -> Estado:
        return self._estado

    def _retrato(self, situacao: Situacao, mensagem: str = "", **campos: Any) -> Estado:
        return Estado(situacao, mensagem, ultimo_disparo=self._disparo, ultima_falha=self._falha, **campos)

    def _falhou(self, disparo: Optional[Disparo]) -> None:
        self._falha = disparo

    def _publicar(self, parar: threading.Event, estado: Estado) -> None:
        with self._trava:
            if self._parar is parar and not parar.is_set():
                self._estado = estado

    def _rodar(self, parar: threading.Event, anterior: Optional[threading.Thread]) -> None:
        if anterior is not None:
            anterior.join(ABRIR_CAMERA)
        sessao: Optional[_Sessao] = None
        try:
            if not parar.is_set():
                _preparar_processo()
                sessao = _Sessao(self, parar)
                sessao.rodar()
        except Exception:
            logger.exception("Erro na thread de visão")
            self._publicar(parar, self._retrato(Situacao.ERRO, MSG_ERRO))
        finally:
            if sessao is not None:
                sessao.fechar()

    def _registrar(self, gesto: str, acao: Acao, instante: float, simulado: bool) -> None:
        self._numero += 1
        self._disparo = Disparo(self._numero, gesto, acao, instante, simulado)


def _ao_sair(referencia: weakref.ref) -> None:
    motor = referencia()
    if motor is not None:
        motor.parar()


def _preparar_processo() -> None:
    import cv2

    from core.utils import disable_power_throttling

    disable_power_throttling()
    cv2.setNumThreads(1)


class _Abertura:
    def __init__(self, camera: Any) -> None:
        self._camera = camera
        self._trava = threading.Lock()
        self._querida = True
        self.pronta = threading.Event()
        self.erro: Optional[Exception] = None
        threading.Thread(target=self._abrir, name="AcenoCamera", daemon=True).start()

    def _abrir(self) -> None:
        try:
            self._camera.open()
        except Exception as erro:
            self.erro = erro
        with self._trava:
            self.pronta.set()
            fechar = not self._querida and self.erro is None
        if fechar:
            self._fechar()

    def _fechar(self) -> None:
        try:
            self._camera.close()
        except Exception:
            logger.exception("Erro ao fechar a câmera")

    def querer(self, sim: bool) -> bool:
        with self._trava:
            if sim and self.pronta.is_set() and not self._querida:
                return False
            fechar = not sim and self._querida and self.pronta.is_set() and self.erro is None
            self._querida = sim
        if fechar:
            self._fechar()
        return True

    def pegar(self) -> Any:
        if self.erro is not None:
            raise self.erro
        return self._camera


class _Sessao:
    def __init__(self, motor: Motor, parar: threading.Event) -> None:
        from core.utils import FPSCounter

        self._motor = motor
        self._parar = parar
        self._executor = motor._executor
        self._camera: Any = None
        self._rastreador: Any = None
        self._ponteiro: Optional[Ponteiro] = None
        self._reconhecedor: Optional[Reconhecedor] = None
        self._fps = FPSCounter(window=30)
        self._luz = MedidorDeLuz()
        self._perfil = GERAL
        self._gestos: dict[str, ConfigGesto] = {}
        self._simulando = False
        self._pausado = False
        self._proporcao = base.CAMERA_WIDTH / base.CAMERA_HEIGHT
        self._tela_conferida = 0.0
        self._falhas = 0
        self._tempo_duplo = tempo_duplo_clique()
        with motor._trava:
            self._config, self._versao = motor._config, motor._versao

    def rodar(self) -> None:
        self._ponteiro = Ponteiro(self._config.ajustes, self._tempo_duplo)
        self._rastreador = self._motor._novo_rastreador(maos_necessarias(self._config))
        self._montar()
        while not self._parar.is_set():
            if self._abrir_camera():
                try:
                    self._usar_camera()
                finally:
                    self._soltar()
                    self._fechar_camera()

    def fechar(self) -> None:
        for passo in (self._soltar, self._fechar_camera, self._fechar_rastreador):
            try:
                passo()
            except Exception:
                logger.exception("Erro ao encerrar o motor")

    def _fechar_camera(self) -> None:
        camera, self._camera = self._camera, None
        if camera is not None:
            camera.close()

    def _fechar_rastreador(self) -> None:
        rastreador, self._rastreador = self._rastreador, None
        if rastreador is not None:
            rastreador.close()

    def _soltar(self) -> None:
        try:
            if self._reconhecedor is not None:
                self._reconhecedor.soltar()
        finally:
            try:
                if self._ponteiro is not None:
                    self._ponteiro.soltar()
            finally:
                self._executor.soltar()

    def _publicar(self, situacao: Situacao, mensagem: str = "", **campos: Any) -> None:
        self._motor._publicar(self._parar, self._motor._retrato(
            situacao, mensagem, perfil=self._perfil, proporcao=self._proporcao, **campos))

    def _abrir_camera(self) -> bool:
        self._motor._acordar.clear()
        self._atualizar_config()
        if self._parar.is_set():
            return False
        indice = self._config.ajustes.camera
        abertura = self._motor._aberturas.get(indice)
        if abertura is None or not abertura.querer(True):
            abertura = self._motor._aberturas[indice] = _Abertura(self._motor._nova_camera(indice))
        if self._motor._estado.situacao in (Situacao.ATIVO, Situacao.PAUSADO):
            self._publicar(Situacao.INICIANDO)
        aviso = time.perf_counter() + ABRIR_CAMERA
        while not abertura.pronta.wait(ESPERA_QUADRO):
            self._atualizar_config()
            if self._parar.is_set() or self._config.ajustes.camera != indice:
                abertura.querer(False)
                return False
            if time.perf_counter() >= aviso:
                self._publicar(Situacao.SEM_CAMERA, MSG_CAMERA)
        self._motor._aberturas.pop(indice, None)
        try:
            self._camera = abertura.pegar()
        except Exception as erro:
            logger.warning("Câmera %d não abriu: %s", indice, type(erro).__name__)
            self._publicar(Situacao.SEM_CAMERA, MSG_CAMERA)
            self._motor._acordar.wait(TENTAR_CAMERA)
            return False
        return True

    def _usar_camera(self) -> None:
        indice = self._config.ajustes.camera
        sequencia = 0
        ultimo = time.perf_counter()
        tolerancia, perdida = PRIMEIRO_QUADRO, False
        while not self._parar.is_set():
            self._atualizar_config()
            if self._config.ajustes.camera != indice:
                return
            self._conferir_chaves()
            imagem, sequencia = self._camera.read_new(sequencia, timeout=ESPERA_QUADRO, mirror=True)
            agora = time.perf_counter()
            if imagem is None:
                calada = agora - ultimo
                if self._camera.is_stalled or calada > tolerancia:
                    if not perdida:
                        perdida = True
                        self._soltar()
                        self._fps.reset()
                    self._publicar(Situacao.SEM_CAMERA, MSG_CAMERA)
                    if calada > REABRIR and not self._camera.is_stalled:
                        return
                continue
            ultimo, tolerancia, perdida = agora, SEM_QUADRO, False
            self._fps.tick()
            if self._pausado:
                self._publicar(Situacao.PAUSADO, fps=self._fps.value)
                continue
            try:
                self._quadro(imagem, agora)
                self._falhas = 0
            except Exception:
                self._falhas += 1
                self._soltar()
                if self._falhas >= FALHAS_SEGUIDAS:
                    raise
                logger.exception("Quadro descartado por erro")

    def _montar(self) -> None:
        self._gestos = resolver_todos(self._config, self._perfil)
        self._reconhecedor = Reconhecedor(
            self._config.ajustes, self._gestos, self._config.gestos_proprios, self._proporcao,
            espera_arrasto=max(0.65, self._tempo_duplo + 0.1),
        )

    def _atualizar_config(self) -> None:
        if self._motor._versao == self._versao:
            return
        with self._motor._trava:
            nova, self._versao = self._motor._config, self._motor._versao
        antiga, self._config = self._config, nova
        if all(p.id != self._perfil for p in nova.perfis):
            self._perfil = GERAL
        if self._reconhecedor is None or self._ponteiro is None:
            return
        self._rastreador.set_max_hands(maos_necessarias(nova))
        if nova.ajustes != antiga.ajustes:
            self._ponteiro.configurar(nova.ajustes)
        a, b = antiga.ajustes, nova.ajustes
        if (a.mao_dominante, a.sensibilidade_pinca) != (b.mao_dominante, b.sensibilidade_pinca):
            self._soltar()
            self._montar()
        else:
            self._ajustar_perfil()

    def _ajustar_perfil(self) -> None:
        self._gestos = resolver_todos(self._config, self._perfil)
        self._reconhecedor.ajustar(self._gestos, self._config.gestos_proprios)

    def _conferir_chaves(self) -> None:
        pausado, simulando = self._motor._pausado, self._motor._simulando
        if pausado != self._pausado:
            self._pausado = pausado
            self._soltar()
        if simulando != self._simulando:
            self._simulando = simulando
            self._soltar()
            self._ponteiro.simular(simulando)

    def _quadro(self, imagem: Any, agora: float) -> None:
        import cv2

        altura, largura = imagem.shape[:2]
        if abs(largura / altura - self._proporcao) > 1e-3:
            self._soltar()
            self._proporcao = largura / altura
            self._montar()
        programa = self._programa(agora)
        if agora - self._tela_conferida > CONFERIR_TELA:
            self._tela_conferida = agora
            self._ponteiro.atualizar_tela()

        self._luz.medir(imagem, agora)
        maos = self._rastreador.process(cv2.cvtColor(imagem, cv2.COLOR_BGR2RGB))
        eventos, quadro = self._reconhecedor.processar(maos, agora)
        for ev in eventos:
            self._tratar(ev, agora)
        self._mostrar(quadro, programa)

    def _programa(self, agora: float) -> str:
        programa = self._motor._programa_ativo(agora)
        fixo = self._motor._perfil_fixo
        if fixo is None:
            perfil = perfil_do_programa(self._config, programa)
        else:
            perfil = fixo if any(p.id == fixo for p in self._config.perfis) else GERAL
        if perfil != self._perfil:
            self._perfil = perfil
            self._ajustar_perfil()
        return programa

    def _mostrar(self, quadro: Quadro, programa: str) -> None:
        em_uso = quadro.modo is Modo.MOUSE
        self._publicar(
            Situacao.ATIVO, modo=quadro.modo, programa=programa, maos=quadro.maos,
            gesto=quadro.gesto, progresso=quadro.progresso, arrastando=quadro.arrastando,
            fps=self._fps.value, pouca_luz=self._luz.pouca, cursor=self._ponteiro.posicao if em_uso else None,
        )

    def _tratar(self, ev: Evento, agora: float) -> None:
        if self._motor._pausado or self._parar.is_set():
            return
        real = not (self._simulando or self._motor._simulando)
        if ev.tipo in (Tipo.CLIQUE, Tipo.DIREITO):
            self._motor._registrar(ev.gesto, Acao(), agora, not real)
        if ev.tipo in (Tipo.MOVER, Tipo.ARRASTO_FIM):
            self._ponteiro.tratar(ev)
            return
        if ev.tipo in (Tipo.CLIQUE, Tipo.DIREITO, Tipo.ARRASTO_INICIO):
            if real or self._simulando:
                self._ponteiro.tratar(ev)
            return
        if ev.tipo is Tipo.CONTINUO_FIM:
            self._executor.fim_continuo()
            return
        cfg = self._gestos.get(ev.gesto)
        if cfg is None or cfg.acao is None:
            return
        if ev.tipo in (Tipo.DISPARO, Tipo.CONTINUO_INICIO):
            self._motor._registrar(ev.gesto, cfg.acao, agora, not real)
        if not real:
            return
        if ev.tipo is Tipo.DISPARO:
            self._executor.executar(cfg.acao, self._motor._disparo)
        elif ev.tipo is Tipo.CONTINUO and cfg.acao.tipo in _CONTINUAS:
            unidades = ev.valor * unidades_por_mao(cfg.acao.tipo, cfg.sensibilidade or 50)
            rolagem = ev.gesto == "rolar" and cfg.acao.tipo in (TipoAcao.ROLAGEM, TipoAcao.RODA)
            if rolagem and self._config.ajustes.inverter_rolagem:
                unidades = -unidades
            self._executor.continuar(cfg.acao.tipo, unidades, cfg.acao.valor)
