from __future__ import annotations

import contextlib
import logging
import sys
import time
from typing import Dict, Optional, Sequence, Tuple

from .hand_gl_renderer import STYLE_PRESETS, HandGLRenderer, HandStyle, clear_framebuffer
from .hand_mesh import HandMesh, build_hand_mesh
from .hand_pose import HandPoseSlots

logger = logging.getLogger(__name__)


try:
    from PySide6.QtCore import QCoreApplication, QEvent, Qt
    from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat
    from PySide6.QtOpenGL import QOpenGLWindow
    from PySide6.QtWidgets import QApplication
    _PYSIDE_OK = True
    _PYSIDE_ERROR: Optional[str] = None
except ImportError as e:
    _PYSIDE_OK = False
    _PYSIDE_ERROR = str(e)


def _surface_format() -> "QSurfaceFormat":
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setAlphaBufferSize(8)
    fmt.setDepthBufferSize(24)
    fmt.setSamples(4)
    fmt.setSwapInterval(0)
    return fmt


def probe_opengl() -> Tuple[bool, str]:
    if not _PYSIDE_OK:
        return False, f"PySide6 indisponivel: {_PYSIDE_ERROR}"
    app = QApplication.instance()
    platform = app.platformName() if app is not None else ""
    if platform in ("offscreen", "minimal"):
        return False, f"plataforma Qt '{platform}' sem display"
    try:
        ctx = QOpenGLContext()
        ctx.setFormat(_surface_format())
        if not ctx.create():
            return False, "QOpenGLContext.create() falhou"
        fmt = ctx.format()
        if (fmt.majorVersion(), fmt.minorVersion()) < (3, 3):
            return False, f"OpenGL {fmt.majorVersion()}.{fmt.minorVersion()} < 3.3"
        surface = QOffscreenSurface()
        surface.setFormat(fmt)
        surface.create()
        if not ctx.makeCurrent(surface):
            return False, "makeCurrent falhou"
        name = ctx.functions().glGetString(0x1F01) or "?"
        ctx.doneCurrent()
        surface.destroy()
        return True, str(name)
    except Exception as e:
        return False, str(e)


def _apply_click_through_win32(hwnd: int) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        gwl_exstyle = -20
        ws_ex_layered = 0x00080000
        ws_ex_transparent = 0x00000020
        ws_ex_toolwindow = 0x00000080
        user32 = ctypes.windll.user32
        ex_style = user32.GetWindowLongW(hwnd, gwl_exstyle)
        user32.SetWindowLongW(
            hwnd, gwl_exstyle,
            ex_style | ws_ex_layered | ws_ex_transparent | ws_ex_toolwindow,
        )
        return True
    except Exception as e:
        logger.debug("click-through win32 falhou: %s", e)
        return False


if _PYSIDE_OK:
    class _HologramGLWindow(QOpenGLWindow):
        def __init__(self, overlay: "HologramGLBackend") -> None:
            super().__init__()
            self._overlay = overlay
            self.setFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowTransparentForInput
                | Qt.WindowType.NoDropShadowWindowHint
            )
            self.setFormat(_surface_format())
            app = QApplication.instance()
            screen = app.primaryScreen() if app is not None else None
            if screen is not None:
                self.setGeometry(screen.geometry())

        def paint_now(self) -> None:
            QCoreApplication.sendEvent(self, QEvent(QEvent.Type.UpdateRequest))

        def initializeGL(self) -> None:
            try:
                ok = self._overlay._renderer.initialize()
                if not ok:
                    logger.warning(
                        "Holograma: shader falhou: %s",
                        getattr(self._overlay._renderer, "_last_error", "?"),
                    )
            except Exception as e:
                logger.warning("Holograma: init OpenGL falhou: %s", e)

        def paintGL(self) -> None:
            try:
                ctx = QOpenGLContext.currentContext()
                if ctx is not None:
                    dpr = self.devicePixelRatio()
                    ctx.functions().glViewport(
                        0, 0, int(self.width() * dpr), int(self.height() * dpr),
                    )
                clear_framebuffer()
                self._overlay._render()
            except Exception as e:
                logger.debug("paintGL erro: %s", e)

        def showEvent(self, event) -> None:
            super().showEvent(event)
            with contextlib.suppress(Exception):
                _apply_click_through_win32(int(self.winId()))


class HologramGLBackend:
    def __init__(
        self,
        *,
        hand_size_px: int = 180,
        opacity: float = 0.85,
        target_fps: int = 30,
        style: Optional[HandStyle] = None,
        frame_aspect: float = 16.0 / 9.0,
    ) -> None:
        self.available: bool = False
        self.click_through_active: bool = False
        self._enabled: bool = False
        self._min_paint_interval = 1.0 / max(10, int(target_fps))
        self._last_paint_t = 0.0
        self._dirty = False
        self._screen_w: int = 1920
        self._screen_h: int = 1080

        self._slots = HandPoseSlots(hand_size_px, frame_aspect)
        self._renderer = HandGLRenderer(
            style=style or STYLE_PRESETS["quest"], opacity=opacity,
        )
        self._meshes: Dict[int, Tuple[int, HandMesh]] = {}

        self._app = None
        self._window: Optional["_HologramGLWindow"] = None

        if not _PYSIDE_OK:
            logger.warning("HologramGLBackend: PySide6 indisponivel (%s)", _PYSIDE_ERROR)
            return
        try:
            self._app = QApplication.instance() or QApplication(
                sys.argv if hasattr(sys, "argv") else [],
            )
            if not isinstance(self._app, QApplication):
                logger.warning("HologramGLBackend: app Qt sem suporte a janelas")
                return
            ok, info = probe_opengl()
            if not ok:
                logger.warning("HologramGLBackend: OpenGL 3.3 indisponivel (%s)", info)
                return
            screen = self._app.primaryScreen()
            if screen is not None:
                geom = screen.geometry()
                dpr = float(screen.devicePixelRatio() or 1.0)
                self._screen_w = int(round(geom.width() * dpr))
                self._screen_h = int(round(geom.height() * dpr))
            self._window = _HologramGLWindow(self)
            self._window.hide()
            self.available = True
            self.click_through_active = True
            logger.info("Holograma GL pronto | %s", info)
        except Exception as e:
            logger.warning("HologramGLBackend init falhou: %s", e)
            self.available = False

    def set_enabled(self, enabled: bool) -> None:
        if not self.available or self._window is None or enabled == self._enabled:
            return
        self._enabled = enabled
        if enabled:
            self._window.show()
            self._window.raise_()
        else:
            self._window.hide()
            self._slots.clear()

    def toggle(self) -> bool:
        self.set_enabled(not self._enabled)
        return self._enabled

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def screen_size(self) -> Tuple[int, int]:
        return self._screen_w, self._screen_h

    def set_frame_aspect(self, aspect: float) -> None:
        self._slots.set_frame_aspect(aspect)

    def update_pose(
        self,
        landmarks: Optional[Sequence[Tuple[float, float, float]]],
        screen_x: float,
        screen_y: float,
    ) -> None:
        self.update_poses([(landmarks, screen_x, screen_y)])

    def update_poses(self, poses: Sequence[Optional[Tuple]]) -> None:
        self._slots.update(poses)
        self._dirty = True

    def update_cursor(self, screen_x: float, screen_y: float) -> None:
        pass

    def fire_burst(self, kind: str = "click") -> None:
        pass

    def pump(self) -> None:
        if not self.available or self._app is None:
            return
        try:
            self._app.processEvents()
            self._paint_if_needed()
        except Exception as e:
            logger.debug("pump erro: %s", e)

    def _paint_if_needed(self) -> None:
        if not self._dirty or self._window is None or not self._enabled:
            return
        now = time.perf_counter()
        if now - self._last_paint_t < self._min_paint_interval:
            return
        self._dirty = False
        self._last_paint_t = now
        self._window.paint_now()

    def close(self) -> None:
        if self._window is not None:
            try:
                self._window.makeCurrent()
                self._renderer.release()
                self._window.doneCurrent()
            except Exception:
                pass
            try:
                self._window.close()
                self._window.deleteLater()
            except Exception:
                pass
            self._window = None
        self.available = False
        self._enabled = False

    def _render(self) -> None:
        if not self._enabled:
            return
        for i, posed in enumerate(self._slots.posed):
            if posed is None:
                continue
            version = self._slots.versions[i]
            cached = self._meshes.get(i)
            if cached is None or cached[0] != version:
                cached = (version, build_hand_mesh(posed))
                self._meshes[i] = cached
            self._renderer.render(cached[1], posed, self._screen_w, self._screen_h)
