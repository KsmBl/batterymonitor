from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPaintEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PyQt6.QtWidgets import QWidget

from . import theme
from .data_source import BatteryData


class BatteryWidget(QWidget):
    PREFERRED_W = 200
    PREFERRED_H = 95

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._capacity_pct: float = 0.0
        self._status: str = "Unknown"
        self.setMinimumSize(self.PREFERRED_W, self.PREFERRED_H)

    def update_data(self, data: BatteryData) -> None:
        self._capacity_pct = data.capacity_pct
        self._status = data.status
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(self.PREFERRED_W, self.PREFERRED_H)

    def _fill_color(self) -> QColor:
        pct = self._capacity_pct
        if pct > 50:
            return QColor(theme.GREEN)
        elif pct > 20:
            return QColor(theme.YELLOW)
        else:
            return QColor(theme.RED)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())

        # Geometry
        margin     = 4.0
        nub_w      = w * 0.055
        nub_h      = h * 0.38
        body_w     = w - margin * 2 - nub_w
        body_h     = h - margin * 2
        body_x     = margin
        body_y     = margin
        corner_r   = 9.0
        border_w   = 2.0

        body_rect = QRectF(body_x, body_y, body_w, body_h)
        nub_rect  = QRectF(
            body_x + body_w,
            body_y + (body_h - nub_h) / 2,
            nub_w,
            nub_h,
        )
        nub_r = 3.0

        # --- Body background ---
        painter.setPen(QPen(QColor(theme.SURFACE2), border_w))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawRoundedRect(body_rect, corner_r, corner_r)

        # --- Nub (terminal) — right two corners rounded, left flush ---
        nub_path = QPainterPath()
        nub_path.moveTo(nub_rect.left(), nub_rect.top())
        nub_path.lineTo(nub_rect.right() - nub_r, nub_rect.top())
        nub_path.arcTo(
            nub_rect.right() - nub_r * 2, nub_rect.top(),
            nub_r * 2, nub_r * 2,
            90, -90,
        )
        nub_path.lineTo(nub_rect.right(), nub_rect.bottom() - nub_r)
        nub_path.arcTo(
            nub_rect.right() - nub_r * 2, nub_rect.bottom() - nub_r * 2,
            nub_r * 2, nub_r * 2,
            0, -90,
        )
        nub_path.lineTo(nub_rect.left(), nub_rect.bottom())
        nub_path.closeSubpath()

        painter.setPen(QPen(QColor(theme.SURFACE2), border_w))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawPath(nub_path)

        # --- Fill ---
        inner_margin = border_w + 2.0
        inner_rect   = body_rect.adjusted(
            inner_margin, inner_margin, -inner_margin, -inner_margin
        )
        fill_w    = inner_rect.width() * (self._capacity_pct / 100.0)
        fill_rect = QRectF(
            inner_rect.left(), inner_rect.top(),
            fill_w, inner_rect.height(),
        )

        # Clip to inner rounded rect so fill doesn't bleed into corners
        clip_path = QPainterPath()
        clip_path.addRoundedRect(inner_rect, corner_r - 2, corner_r - 2)
        painter.setClipPath(clip_path)

        # Gradient fill: slightly lighter on top
        fill_color = self._fill_color()
        grad = QLinearGradient(fill_rect.topLeft(), fill_rect.bottomLeft())
        lighter = fill_color.lighter(130)
        grad.setColorAt(0.0, lighter)
        grad.setColorAt(1.0, fill_color)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawRect(fill_rect)
        painter.setClipping(False)

        # --- Body border (drawn on top so it stays crisp) ---
        painter.setPen(QPen(QColor(theme.TEXT), border_w))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(body_rect, corner_r, corner_r)

        # --- Percentage text ---
        painter.setPen(QColor(theme.TEXT))
        pct_font = painter.font()
        pct_font.setPointSizeF(h * 0.21)
        pct_font.setBold(True)
        painter.setFont(pct_font)
        painter.drawText(body_rect, Qt.AlignmentFlag.AlignCenter, f"{int(self._capacity_pct)}%")

        # --- Charging lightning bolt overlay ---
        if self._status == "Charging":
            self._draw_bolt(painter, body_rect)

        painter.end()

    def _draw_bolt(self, painter: QPainter, body_rect: QRectF) -> None:
        cx = body_rect.center().x()
        cy = body_rect.center().y()
        bh = body_rect.height() * 0.52
        bw = bh * 0.46

        bolt = QPolygonF([
            QPointF(cx + bw * 0.12,  cy - bh * 0.50),
            QPointF(cx - bw * 0.08,  cy - bh * 0.04),
            QPointF(cx + bw * 0.22,  cy - bh * 0.04),
            QPointF(cx - bw * 0.12,  cy + bh * 0.50),
            QPointF(cx + bw * 0.08,  cy + bh * 0.04),
            QPointF(cx - bw * 0.22,  cy + bh * 0.04),
        ])

        painter.setBrush(QColor(255, 255, 200, 190))
        painter.setPen(QPen(QColor(200, 200, 100, 140), 0.8))
        painter.drawPolygon(bolt)
