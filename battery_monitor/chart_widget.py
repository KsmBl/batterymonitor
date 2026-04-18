from __future__ import annotations

import time
from collections import deque

from PyQt6.QtWidgets import QWidget, QVBoxLayout

from . import theme


class _PyQtGraphBackend:
    def __init__(self, max_points: int) -> None:
        import pyqtgraph as pg

        pg.setConfigOption("background", theme.BACKGROUND)
        pg.setConfigOption("foreground", theme.SUBTEXT)

        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setLabel("left",   "Charge (%)")
        self.plot_widget.setLabel("bottom", "Time (s ago)")
        self.plot_widget.setYRange(0, 100, padding=0.05)
        self.plot_widget.showGrid(x=True, y=True, alpha=0.15)

        # Style axes
        pi = self.plot_widget.getPlotItem()
        for ax_name in ("left", "bottom"):
            ax = pi.getAxis(ax_name)
            ax.setPen(pg.mkPen(color=theme.SURFACE2, width=1))
            ax.setTextPen(pg.mkPen(color=theme.SUBTEXT))

        pen  = pg.mkPen(color=theme.ACCENT, width=2)
        fill = pg.mkBrush(color=(137, 180, 250, 35))
        self.curve = self.plot_widget.plot([], [], pen=pen, fillLevel=0, brush=fill)

        self.plot_widget.setXRange(-max_points * 5, 0, padding=0)

    @property
    def widget(self) -> QWidget:
        return self.plot_widget

    def refresh(self, timestamps: deque, values: deque) -> None:
        if not values:
            return
        now = time.time()
        self.curve.setData([t - now for t in timestamps], list(values))


class _QtChartsBackend:
    def __init__(self, max_points: int) -> None:
        from PyQt6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis
        from PyQt6.QtGui import QColor, QPainter, QPen
        from PyQt6.QtCore import Qt

        self._max_points = max_points
        self.series = QLineSeries()
        pen = QPen(QColor(theme.ACCENT))
        pen.setWidth(2)
        self.series.setPen(pen)

        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.setBackgroundBrush(QColor(theme.BACKGROUND))
        self.chart.setPlotAreaBackgroundBrush(QColor(theme.SURFACE))
        self.chart.setPlotAreaBackgroundVisible(True)
        self.chart.legend().hide()
        from PyQt6.QtCore import QMargins
        self.chart.setMargins(QMargins(8, 8, 8, 8))

        window_s = max_points * 5
        self.axis_x = QValueAxis()
        self.axis_x.setRange(-window_s, 0)
        self.axis_x.setLabelFormat("%ds")
        self.axis_x.setGridLineColor(QColor(theme.SURFACE2))
        self.axis_x.setLabelsColor(QColor(theme.SUBTEXT))
        self.axis_x.setTitleText("Time (s ago)")
        self.axis_x.setTitleBrush(QColor(theme.SUBTEXT))

        self.axis_y = QValueAxis()
        self.axis_y.setRange(0, 100)
        self.axis_y.setLabelFormat("%d%%")
        self.axis_y.setGridLineColor(QColor(theme.SURFACE2))
        self.axis_y.setLabelsColor(QColor(theme.SUBTEXT))
        self.axis_y.setTitleText("Charge")
        self.axis_y.setTitleBrush(QColor(theme.SUBTEXT))

        self.chart.addAxis(self.axis_x, Qt.AlignmentFlag.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignmentFlag.AlignLeft)
        self.series.attachAxis(self.axis_x)
        self.series.attachAxis(self.axis_y)

        self.chart_view = QChartView(self.chart)
        self.chart_view.setRenderHint(QPainter.RenderHint.Antialiasing)

    @property
    def widget(self) -> QWidget:
        return self.chart_view

    def refresh(self, timestamps: deque, values: deque) -> None:
        now = time.time()
        self.series.clear()
        for t, v in zip(timestamps, values):
            self.series.append(t - now, v)


class HistoryChart(QWidget):
    MAX_POINTS = 120  # 10 min at 5-second intervals

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._timestamps: deque[float] = deque(maxlen=self.MAX_POINTS)
        self._values: deque[float]     = deque(maxlen=self.MAX_POINTS)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        try:
            self._backend: _PyQtGraphBackend | _QtChartsBackend = _PyQtGraphBackend(self.MAX_POINTS)
        except ImportError:
            self._backend = _QtChartsBackend(self.MAX_POINTS)

        layout.addWidget(self._backend.widget)
        self.setMinimumHeight(160)

    def add_point(self, value: float) -> None:
        self._timestamps.append(time.time())
        self._values.append(value)
        self._backend.refresh(self._timestamps, self._values)
