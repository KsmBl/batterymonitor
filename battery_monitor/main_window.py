from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .battery_widget  import BatteryWidget
from .chart_widget    import HistoryChart
from .config          import load_config, save_config
from .data_source     import BatteryData, BatteryReader, estimate_cell_count
from .settings_widget import SettingsWidget
from . import theme


POLL_INTERVAL_MS = 1_000


def _make_label(object_name: str, text: str = "–") -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName(object_name)
    return lbl


def _make_divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFrameShape(QFrame.Shape.HLine)
    line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return line


class _RoundedPanel(QWidget):
    """Paints a solid rounded-rect background so the window corners look clipped."""

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(),
                            theme.CORNER_RADIUS, theme.CORNER_RADIUS)
        painter.setClipPath(path)
        painter.fillPath(path, QColor(theme.BACKGROUND))


class _TitleBar(QWidget):
    """Draggable title strip with minimise and close buttons."""

    def __init__(self, window: QMainWindow, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._window   = window
        self._drag_pos: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 4)
        layout.setSpacing(4)

        layout.addWidget(_make_label("title_label", title.upper()))
        layout.addStretch()

        min_btn = QPushButton("─")
        min_btn.setObjectName("wm_btn")
        min_btn.setFixedSize(22, 22)
        min_btn.setToolTip("Minimise")
        min_btn.clicked.connect(window.showMinimized)
        layout.addWidget(min_btn)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("wm_btn_close")
        close_btn.setFixedSize(22, 22)
        close_btn.setToolTip("Close")
        close_btn.clicked.connect(window.close)
        layout.addWidget(close_btn)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = (
                event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() == Qt.MouseButton.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None

    def mouseDoubleClickEvent(self, event) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        cell_count = self._resolve_cell_count()
        self._reader = BatteryReader(cell_count=cell_count)
        self._setup_ui()
        self._setup_timer()
        self._poll()

    def _resolve_cell_count(self) -> int:
        cfg = load_config()
        if "cell_count" in cfg:
            return int(cfg["cell_count"])
        tmp  = BatteryReader(cell_count=1)
        data = tmp.read()
        count = estimate_cell_count(data.voltage_v, data.capacity_pct) if (data and data.voltage_v > 0) else 4
        save_config({"cell_count": count})
        return count

    def _setup_ui(self) -> None:
        panel = _RoundedPanel()
        self.setCentralWidget(panel)

        root = QVBoxLayout(panel)
        root.setContentsMargins(0, 0, 0, 16)
        root.setSpacing(0)
        root.addWidget(_TitleBar(self, "Battery Monitor"))

        content_layout = QVBoxLayout()
        content_layout.setContentsMargins(16, 4, 16, 0)
        content_layout.setSpacing(12)
        root.addLayout(content_layout, stretch=1)

        # Battery graphic + stats
        top_row = QHBoxLayout()
        top_row.setSpacing(20)

        self._battery_widget = BatteryWidget()
        self._battery_widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        top_row.addWidget(self._battery_widget, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._lbl_status   = _make_label("value_label")
        self._lbl_voltage  = _make_label("value_label")
        self._lbl_per_cell = _make_label("value_label")
        self._lbl_temp     = _make_label("value_label")
        self._lbl_time     = _make_label("value_label")

        form = QFormLayout()
        form.setSpacing(6)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        for label, widget in [
            ("Status",       self._lbl_status),
            ("Pack Voltage", self._lbl_voltage),
            ("Per Cell",     self._lbl_per_cell),
            ("Temperature",  self._lbl_temp),
            ("Time Left",    self._lbl_time),
        ]:
            form.addRow(_make_label("field_label", label), widget)

        info_wrapper = QWidget()
        info_wrapper.setLayout(form)
        top_row.addWidget(info_wrapper, alignment=Qt.AlignmentFlag.AlignVCenter)
        top_row.addStretch()

        content_layout.addLayout(top_row)
        content_layout.addWidget(_make_divider())

        content_layout.addWidget(_make_label("section_header", "CHARGE HISTORY"))
        self._chart = HistoryChart()
        content_layout.addWidget(self._chart, stretch=1)

        content_layout.addWidget(_make_divider())

        self._settings = SettingsWidget(initial_cell_count=self._reader.cell_count)
        self._settings.cell_count_changed.connect(self._on_cell_count_changed)
        content_layout.addWidget(self._settings)

    def _setup_timer(self) -> None:
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(POLL_INTERVAL_MS)

    def _poll(self) -> None:
        data = self._reader.read()
        if data is None:
            self._show_no_battery()
            return
        self._update_labels(data)
        self._battery_widget.update_data(data)
        self._chart.add_point(data.capacity_pct)

    def _update_labels(self, data: BatteryData) -> None:
        status_map = {
            "Charging":    "⚡ Charging",
            "Discharging": "🔋 Discharging",
            "Full":        "✓ Full",
        }
        self._lbl_status.setText(status_map.get(data.status, data.status))
        self._lbl_voltage.setText(f"{data.voltage_v:.3f} V" if data.voltage_v else "–")
        self._lbl_per_cell.setText(f"{data.voltage_per_cell_v:.3f} V / cell" if data.voltage_per_cell_v else "–")
        self._lbl_temp.setText(f"{data.temp_c:.1f} °C" if data.temp_c is not None else "–")
        self._lbl_time.setText(data.time_remaining_label)

        if data.status == "Discharging" and data.capacity_pct < 20:
            self._lbl_time.setStyleSheet(f"color: {theme.RED}; font-weight: bold;")
        elif data.status == "Discharging" and data.capacity_pct < 40:
            self._lbl_time.setStyleSheet(f"color: {theme.YELLOW};")
        else:
            self._lbl_time.setStyleSheet("")

    def _show_no_battery(self) -> None:
        self._lbl_status.setText("No battery")
        for lbl in (self._lbl_voltage, self._lbl_per_cell, self._lbl_temp, self._lbl_time):
            lbl.setText("–")

    def _on_cell_count_changed(self, count: int) -> None:
        self._reader.cell_count = count
        save_config({"cell_count": count})
        self._poll()
