from __future__ import annotations

import logging
import math
import sys
import time
from typing import List, Optional, Sequence, Tuple

from .click_burst import BurstManager
from .hand_gl_renderer import STYLE_PRESETS
from .hand_pose import HandPoseSlots
from .hand_renderer import compute_hand_primitives, get_particle_cloud
from .hand_soft_renderer import SoftHandRenderer
from .smoothing import OneEuroSmoother2D

logger = logging.getLogger(__name__)


try:
    from PySide6.QtCore import Qt, QPointF, QTimer
    from PySide6.QtGui import (
        QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen,
        QRadialGradient,
    )
    from PySide6.QtWidgets import QApplication, QWidget
    _PYSIDE_OK = True
    _IMPORT_ERROR = None
except ImportError as e:
    _PYSIDE_OK = False
    _IMPORT_ERROR = str(e)


_LIGHT_DX: float = 0.5
_LIGHT_DY: float = 0.7


def _qcolor(hex_str: str, alpha: int = 255) -> "QColor":
    c = QColor(hex_str)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


if _PYSIDE_OK:
    class _HologramWidget(QWidget):
        def __init__(self, overlay: "HologramOverlay", target_fps: int) -> None:
            super().__init__()
            self._o = overlay

            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.Tool
                | Qt.WindowType.WindowTransparentForInput
                | Qt.WindowType.NoDropShadowWindowHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

            app = QApplication.instance()
            if app is not None:
                screen = app.primaryScreen()
                if screen is not None:
                    geom = screen.geometry()
                    self.setGeometry(geom)

            interval_ms = max(8, int(1000 / max(10, target_fps)))
            self._timer = QTimer(self)
            self._timer.timeout.connect(self.update)
            self._timer.start(interval_ms)

        def paintEvent(self, event) -> None:
            try:
                self._o._render(self)
            except Exception as e:
                logger.debug("Erro no paint: %s", e)


class HologramOverlay:
    _DEEP_BLUE = "#0070ff"

    def __init__(
        self,
        *,
        hand_size_px: int = 150,
        opacity: float = 0.85,
        target_fps: int = 24,
        bone_color: str = "#00d4ff",
        point_color: str = "#e0f7ff",
        transparent_color: str = "#010203",
        view_dorsal: bool = True,
        particles_enabled: bool = True,
        particle_count: int = 180,
        style: str = "quest",
        frame_aspect: float = 16.0 / 9.0,
    ) -> None:
        self.available: bool = False
        self.click_through_active: bool = False
        self._enabled: bool = False

        self._hand_size_px = hand_size_px
        self._opacity = max(0.0, min(1.0, opacity))
        self._target_fps = max(10, target_fps)
        self._bone_color_hex = bone_color
        self._point_color_hex = point_color
        self._deep_blue_hex = self._DEEP_BLUE
        self._view_dorsal = bool(view_dorsal)

        self._style_name = (style or "quest").lower()
        self._legacy = self._style_name == "neon"
        hand_style = STYLE_PRESETS.get(self._style_name, STYLE_PRESETS["quest"])
        self._slots = HandPoseSlots(hand_size_px, frame_aspect)
        self._soft = SoftHandRenderer(style=hand_style, opacity=opacity)

        self._particles_enabled = bool(particles_enabled)
        self._particle_count = max(0, int(particle_count))
        self._cloud = (
            get_particle_cloud(count=self._particle_count, seed=42)
            if self._particles_enabled and self._particle_count > 0
            else ()
        )

        self._screen_w: int = 1920
        self._screen_h: int = 1080

        self._pose_landmarks: Optional[Sequence[Tuple[float, float, float]]] = None
        self._pose_x: float = 0.0
        self._pose_y: float = 0.0
        self._pose_visible: bool = False

        self._lm_smoothers: Optional[List[OneEuroSmoother2D]] = None
        self._lm_smoother_min_cutoff: float = 0.8
        self._lm_smoother_beta: float = 1.5

        self._latest_pinch_left: Tuple[float, float] = (0.0, 0.0)
        self._latest_pinch_right: Tuple[float, float] = (0.0, 0.0)
        self._latest_pinch_double: Tuple[float, float] = (0.0, 0.0)

        self._cursor_x: float = 0.0
        self._cursor_y: float = 0.0
        self._has_cursor: bool = False

        self._bursts = BurstManager()

        self._start_time = time.perf_counter()

        self._app: Optional["QApplication"] = None
        self._widget: Optional["_HologramWidget"] = None

        self._gl_backend = None
        try:
            import config as _cfg
            _backend_pref = getattr(_cfg, "HOLOGRAM_BACKEND", "qpainter").lower()
        except Exception:
            _backend_pref = "qpainter"

        if _backend_pref in ("gl", "auto") and not self._legacy:
            try:
                from .hologram_gl_backend import HologramGLBackend
                gl = HologramGLBackend(
                    hand_size_px=hand_size_px,
                    opacity=opacity,
                    target_fps=target_fps,
                    style=hand_style,
                    frame_aspect=frame_aspect,
                )
                if gl.available:
                    self._gl_backend = gl
                    self.available = True
                    self.click_through_active = True
                    logger.info(
                        "HologramOverlay: backend GL ativo (OpenGL 3D)",
                    )
                    return
                else:
                    if _backend_pref == "gl":
                        logger.error(
                            "HOLOGRAM_BACKEND='gl' forcado mas GL backend "
                            "falhou no init. Holograma desativado.",
                        )
                        return
                    logger.info(
                        "HologramOverlay: GL backend indisponivel "
                        "(auto), caindo pra QPainter.",
                    )
            except Exception as e:
                if _backend_pref == "gl":
                    logger.error(
                        "HOLOGRAM_BACKEND='gl' forcado mas import/init "
                        "falhou (%s). Holograma desativado.", e,
                    )
                    return
                logger.info(
                    "HologramOverlay: GL backend import falhou (%s), "
                    "fallback QPainter.", e,
                )

        if not _PYSIDE_OK:
            logger.warning(
                "HologramOverlay: PySide6 nao instalado (%s). "
                "Holograma desativado — projeto continua funcional sem ele. "
                "Instale com: pip install PySide6",
                _IMPORT_ERROR,
            )
            return

        try:
            self._init_qt()
            self.available = True
            self.click_through_active = True
        except Exception as e:
            logger.warning(
                "HologramOverlay: falha ao inicializar PySide6 (%s). "
                "Holograma desativado, projeto continua funcional.",
                e,
            )
            self.available = False

    def _init_qt(self) -> None:
        self._app = QApplication.instance()
        if self._app is None:
            self._app = QApplication(sys.argv if hasattr(sys, "argv") else [])
        if not isinstance(self._app, QApplication):
            raise RuntimeError("QApplication de widgets indisponivel")

        screen = self._app.primaryScreen()
        if screen is not None:
            geom = screen.geometry()
            self._screen_w = geom.width()
            self._screen_h = geom.height()

        self._widget = _HologramWidget(self, self._target_fps)
        self._widget.hide()

    def set_enabled(self, enabled: bool) -> None:
        if self._gl_backend is not None:
            self._gl_backend.set_enabled(enabled)
            self._enabled = self._gl_backend.enabled
            return
        if not self.available or self._widget is None:
            return
        if enabled == self._enabled:
            return
        self._enabled = enabled
        if enabled:
            self._widget.show()
            self._widget.raise_()
        else:
            self._widget.hide()
            self._bursts.clear()
            self._pose_visible = False

    def toggle(self) -> bool:
        if self._gl_backend is not None:
            new_state = self._gl_backend.toggle()
            self._enabled = new_state
            return new_state
        self.set_enabled(not self._enabled)
        return self._enabled

    @property
    def enabled(self) -> bool:
        if self._gl_backend is not None:
            return self._gl_backend.enabled
        return self._enabled

    @property
    def screen_size(self) -> Tuple[int, int]:
        if self._gl_backend is not None:
            return self._gl_backend.screen_size
        return self._screen_w, self._screen_h

    def update_pose(
        self,
        landmarks: Optional[Sequence[Tuple[float, float, float]]],
        screen_x: float,
        screen_y: float,
    ) -> None:
        if self._gl_backend is not None:
            self._gl_backend.update_pose(landmarks, screen_x, screen_y)
            return
        if not self._legacy:
            self._slots.update([(landmarks, screen_x, screen_y)])
            self._pose_visible = self._slots.any_visible
            self._pose_x = screen_x
            self._pose_y = screen_y
            return
        if landmarks is None or len(landmarks) < 21:
            self._pose_visible = False
            self._pose_landmarks = None
            self._lm_smoothers = None
            return
        smoothed = self._smooth_landmarks(landmarks)
        if self._view_dorsal:
            anchor_x = smoothed[9][0]
            smoothed = [
                (2.0 * anchor_x - lm[0], lm[1], lm[2])
                for lm in smoothed
            ]
        self._pose_landmarks = smoothed
        self._pose_visible = True
        self._pose_x = screen_x
        self._pose_y = screen_y

    def update_poses(
        self,
        poses: Sequence[Optional[Tuple]],
        primary: int = 0,
    ) -> None:
        if self._gl_backend is not None:
            self._gl_backend.update_poses(poses)
            return
        if self._legacy:
            pose = poses[primary] if primary < len(poses) else None
            self.update_pose(*(pose if pose is not None else (None, 0.0, 0.0)))
            return
        self._slots.update(poses)
        self._pose_visible = self._slots.any_visible

    def _smooth_landmarks(
        self,
        raw: Sequence[Tuple[float, float, float]],
    ) -> List[Tuple[float, float, float]]:
        if self._lm_smoothers is None or len(self._lm_smoothers) != len(raw):
            self._lm_smoothers = [
                OneEuroSmoother2D(
                    freq=60.0,
                    min_cutoff=self._lm_smoother_min_cutoff,
                    beta=self._lm_smoother_beta,
                    d_cutoff=1.0,
                )
                for _ in raw
            ]

        out: List[Tuple[float, float, float]] = []
        for smoother, p in zip(self._lm_smoothers, raw):
            sx, sy = smoother(p[0], p[1])
            out.append((sx, sy, p[2]))
        return out

    def set_frame_aspect(self, aspect: float) -> None:
        if self._gl_backend is not None:
            self._gl_backend.set_frame_aspect(aspect)
            return
        self._slots.set_frame_aspect(aspect)

    def update_cursor(self, screen_x: float, screen_y: float) -> None:
        if self._gl_backend is not None:
            self._gl_backend.update_cursor(screen_x, screen_y)
            return
        self._cursor_x = screen_x
        self._cursor_y = screen_y
        self._has_cursor = True

    def fire_burst(self, kind: str = "click") -> None:
        if self._gl_backend is not None:
            self._gl_backend.fire_burst(kind)
            return
        if not self._enabled:
            return
        if not self._legacy:
            return
        if self._pose_visible:
            if kind == "right":
                x, y = self._latest_pinch_right
            elif kind == "double":
                x, y = self._latest_pinch_double
            else:
                x, y = self._latest_pinch_left
        elif self._has_cursor:
            x, y = self._cursor_x, self._cursor_y
        else:
            return
        self._bursts.fire(x, y, kind)

    @property
    def logical_pixels(self) -> bool:
        return self._gl_backend is None

    def paint(self) -> None:
        if self._gl_backend is not None:
            self._gl_backend._paint_if_needed()

    def pump(self) -> None:
        if self._gl_backend is not None:
            self._gl_backend.pump()
            return
        if not self.available or self._app is None:
            return
        try:
            self._app.processEvents()
        except Exception as e:
            logger.debug("Erro em pump: %s", e)

    def close(self) -> None:
        if self._gl_backend is not None:
            try:
                self._gl_backend.close()
            except Exception as e:
                logger.debug("GL backend close falhou: %s", e)
            self._gl_backend = None
        if self._widget is not None:
            try:
                self._widget.close()
                self._widget.deleteLater()
            except Exception as e:
                logger.debug("widget close falhou: %s", e)
            self._widget = None
        self.available = False
        self._enabled = False

    def _render(self, widget: "_HologramWidget") -> None:
        if not self._enabled:
            return

        painter = QPainter(widget)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        try:
            t = time.perf_counter() - self._start_time
            self._bursts.cleanup()

            two_pi_t = t * 6.2831853
            self._anim_pulse = 1.0 + 0.15 * math.sin(two_pi_t * 1.2)
            self._anim_breath = 0.85 + 0.15 * math.sin(two_pi_t * 1.2)
            self._anim_t = t

            if not self._legacy:
                for posed in self._slots.posed:
                    if posed is None:
                        continue
                    self._soft.paint(painter, posed)
                    pinch = posed.pinch_point
                    self._latest_pinch_left = pinch
                    self._latest_pinch_right = pinch
                    self._latest_pinch_double = pinch
            elif self._pose_visible and self._pose_landmarks is not None:
                prims = compute_hand_primitives(
                    self._pose_landmarks,
                    self._pose_x, self._pose_y,
                    self._hand_size_px,
                )
                self._latest_pinch_left = prims.pinch_left
                self._latest_pinch_right = prims.pinch_right
                self._latest_pinch_double = prims.pinch_double

                self._draw_palm(painter, prims.palm, t)
                if self._cloud:
                    self._draw_cloud(painter, t)
                self._draw_cursor_marker(painter, prims.cursor_marker, t)
                self._draw_fingers(painter, prims.fingers, t)
                self._draw_tip_halos(painter, prims.tips, t)
                self._draw_tip_cores(painter, prims.tips, t)
            elif self._has_cursor:
                self._draw_idle_ring(painter, self._cursor_x, self._cursor_y, t)

            self._draw_bursts(painter, t)
        finally:
            painter.end()

    def _path_from_points(self, points) -> "QPainterPath":
        path = QPainterPath()
        n = len(points)
        if n == 0:
            return path
        if n == 1:
            path.moveTo(QPointF(points[0][0], points[0][1]))
            return path

        path.moveTo(QPointF(points[0][0], points[0][1]))
        if n == 2:
            path.lineTo(QPointF(points[1][0], points[1][1]))
            path.closeSubpath()
            return path

        tension = 0.7
        factor = tension / 3.0

        for i in range(n):
            p0 = points[(i - 1) % n]
            p1 = points[i]
            p2 = points[(i + 1) % n]
            p3 = points[(i + 2) % n]

            c1x = p1[0] + (p2[0] - p0[0]) * factor
            c1y = p1[1] + (p2[1] - p0[1]) * factor
            c2x = p2[0] - (p3[0] - p1[0]) * factor
            c2y = p2[1] - (p3[1] - p1[1]) * factor

            path.cubicTo(
                QPointF(c1x, c1y),
                QPointF(c2x, c2y),
                QPointF(p2[0], p2[1]),
            )

        return path

    def _make_directional_gradient(
        self, points, hex_color, light_alpha, shadow_alpha,
    ):
        if not points:
            return None
        cx = sum(p[0] for p in points) / len(points)
        cy = sum(p[1] for p in points) / len(points)
        radius = max(
            ((p[0] - cx) ** 2 + (p[1] - cy) ** 2) ** 0.5
            for p in points
        ) * 1.15
        if radius < 1.0:
            radius = 1.0

        norm = (_LIGHT_DX ** 2 + _LIGHT_DY ** 2) ** 0.5
        lx, ly = _LIGHT_DX / norm, _LIGHT_DY / norm

        p_light = (cx - lx * radius, cy - ly * radius)
        p_shadow = (cx + lx * radius, cy + ly * radius)

        grad = QLinearGradient(
            QPointF(*p_light), QPointF(*p_shadow),
        )
        grad.setColorAt(0.0, _qcolor(hex_color, light_alpha))
        grad.setColorAt(0.6, _qcolor(hex_color,
                                      int((light_alpha + shadow_alpha) / 2)))
        grad.setColorAt(1.0, _qcolor(hex_color, shadow_alpha))
        return grad

    def _draw_glowing_stroke(
        self, painter, path, hex_color, width, opacity_scale=1.0,
    ) -> None:
        pen = QPen(_qcolor(hex_color, int(90 * opacity_scale)), width * 3.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(path)
        pen = QPen(_qcolor(hex_color, int(230 * opacity_scale)), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(path)

    def _draw_palm(self, painter, palm, t):
        if not palm.points:
            return
        path = self._path_from_points(palm.points)

        fill_grad = self._make_directional_gradient(
            palm.points, self._bone_color_hex,
            light_alpha=95, shadow_alpha=6,
        )
        if fill_grad is not None:
            painter.setBrush(QBrush(fill_grad))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(path)

        self._draw_glowing_stroke(
            painter, path, self._bone_color_hex,
            palm.outline_width, self._opacity,
        )

        self._draw_palm_wireframe(painter, palm.points)

        pen = QPen(_qcolor(self._point_color_hex, 75),
                   max(0.7, palm.outline_width * 0.30))
        pen.setDashPattern([2.0, 14.0])
        pen.setDashOffset(-t * 8.0)
        painter.setPen(pen)
        painter.drawPath(path)

    _CLOUD_BUCKET_ALPHAS = (50, 95, 140, 185, 225)

    def _draw_cloud(self, painter, t):
        landmarks = self._pose_landmarks
        if not self._cloud or landmarks is None or len(landmarks) < 21:
            return

        anchor = landmarks[9]
        ax, ay = anchor[0], anchor[1]
        xs = [lm[0] for lm in landmarks]
        ys = [lm[1] for lm in landmarks]
        bbox_w = max(max(xs) - min(xs), 1e-6)
        bbox_h = max(max(ys) - min(ys), 1e-6)
        scale = self._hand_size_px / max(bbox_w, bbox_h)
        cx, cy = self._pose_x, self._pose_y
        size_px = self._hand_size_px

        buckets: list[list[QPointF]] = [[] for _ in range(5)]
        for p in self._cloud:
            host = landmarks[p.host_idx]
            host_sx = cx + (host[0] - ax) * scale
            host_sy = cy + (host[1] - ay) * scale
            px = host_sx + p.offset_x * size_px
            py = host_sy + p.offset_y * size_px
            twk = 0.7 + 0.3 * math.sin(t * 2.0 + p.phase)
            alpha = p.base_alpha * twk
            idx = min(4, max(0, int(alpha * 5.0)))
            buckets[idx].append(QPointF(px, py))

        for i, pts in enumerate(buckets):
            if not pts:
                continue
            pen = QPen(
                _qcolor(self._point_color_hex, self._CLOUD_BUCKET_ALPHAS[i]),
                1.8,
            )
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawPoints(pts)

    def _draw_palm_wireframe(self, painter, points):
        if len(points) < 6:
            return
        pen = QPen(_qcolor(self._bone_color_hex, 45), 0.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        pairs = ((0, 3), (1, 4))
        for a, b in pairs:
            painter.drawLine(
                QPointF(points[a][0], points[a][1]),
                QPointF(points[b][0], points[b][1]),
            )

    def _draw_fingers(self, painter, fingers, t):
        for finger in fingers:
            if not finger.points or len(finger.points) < 3:
                continue
            path = self._path_from_points(finger.points)

            fill_grad = self._make_directional_gradient(
                finger.points, self._bone_color_hex,
                light_alpha=85, shadow_alpha=4,
            )
            if fill_grad is not None:
                painter.setBrush(QBrush(fill_grad))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawPath(path)

            self._draw_glowing_stroke(
                painter, path, self._bone_color_hex,
                finger.outline_width, self._opacity,
            )

            self._draw_finger_rib(painter, finger.points)

    def _draw_finger_rib(self, painter, points):
        if len(points) < 8:
            return
        pen = QPen(_qcolor(self._bone_color_hex, 60), 0.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawLine(
            QPointF(points[1][0], points[1][1]),
            QPointF(points[6][0], points[6][1]),
        )

    def _draw_tip_halos(self, painter, tips, t):
        painter.setPen(Qt.PenStyle.NoPen)
        breath = self._anim_breath
        for tip in tips:
            grad = QRadialGradient(QPointF(tip.x, tip.y), tip.halo_radius)
            inner_a = int(180 * breath * self._opacity)
            grad.setColorAt(0.0, _qcolor(self._point_color_hex, inner_a))
            grad.setColorAt(0.4, _qcolor(self._point_color_hex,
                                          int(inner_a * 0.5)))
            grad.setColorAt(1.0, _qcolor(self._point_color_hex, 0))
            painter.setBrush(QBrush(grad))
            painter.drawEllipse(QPointF(tip.x, tip.y),
                                tip.halo_radius, tip.halo_radius)

    def _draw_tip_cores(self, painter, tips, t):
        pulse = self._anim_pulse
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(_qcolor(self._point_color_hex, 255)))
        for tip in tips:
            r = tip.core_radius * pulse
            painter.drawEllipse(QPointF(tip.x, tip.y), r, r)

    def _draw_cursor_marker(self, painter, position, t):
        x, y = position
        pulse = 1.0 + (self._anim_pulse - 1.0) * 0.8

        r_halo = 7.5 * pulse
        grad = QRadialGradient(QPointF(x, y), r_halo * 2.0)
        grad.setColorAt(0.0, _qcolor(self._point_color_hex, 90))
        grad.setColorAt(0.5, _qcolor(self._bone_color_hex, 45))
        grad.setColorAt(1.0, _qcolor(self._bone_color_hex, 0))
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(x, y), r_halo * 2.0, r_halo * 2.0)

        r_inner = 2.2
        painter.setBrush(QBrush(_qcolor(self._point_color_hex, 230)))
        painter.drawEllipse(QPointF(x, y), r_inner, r_inner)

    def _draw_idle_ring(self, painter, x, y, t):
        pulse = 1.0 + (self._anim_pulse - 1.0) * 1.2
        r = 22.0 * pulse
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_qcolor(self._bone_color_hex, 150), 1.8))
        painter.drawEllipse(QPointF(x, y), r, r)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(_qcolor(self._point_color_hex, 220)))
        painter.drawEllipse(QPointF(x, y), 2.5, 2.5)

    def _draw_bursts(self, painter, t):
        snapshots = self._bursts.snapshots()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for snap in snapshots:
            base = (
                self._bone_color_hex if snap.color_kind == "red"
                else self._deep_blue_hex
            )
            if snap.radius > 0 and snap.alpha > 0.05:
                alpha = int(255 * snap.alpha)
                pen = QPen(_qcolor(base, alpha), snap.width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawEllipse(
                    QPointF(snap.x, snap.y),
                    snap.radius, snap.radius,
                )
            if snap.secondary_radius > 0 and snap.secondary_alpha > 0.05:
                alpha2 = int(255 * snap.secondary_alpha)
                pen = QPen(_qcolor(base, alpha2), 2.0)
                painter.setPen(pen)
                painter.drawEllipse(
                    QPointF(snap.x, snap.y),
                    snap.secondary_radius, snap.secondary_radius,
                )
