from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSpinBox, QWidget


class SettingsWidget(QWidget):
    cell_count_changed = pyqtSignal(int)

    def __init__(self, initial_cell_count: int = 4, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        field_lbl = QLabel("Cells per pack:")
        field_lbl.setObjectName("field_label")
        layout.addWidget(field_lbl)

        self._spinbox = QSpinBox()
        self._spinbox.setRange(1, 12)
        self._spinbox.setValue(initial_cell_count)
        self._spinbox.setToolTip("Number of cells in series in the battery pack")
        self._spinbox.valueChanged.connect(self._on_value_changed)
        layout.addWidget(self._spinbox)

        hint = QLabel("(Li-ion / LiPo: 3.0 – 4.2 V/cell)")
        hint.setObjectName("hint_label")
        layout.addWidget(hint)
        layout.addStretch()

    def _on_value_changed(self, value: int) -> None:
        self.cell_count_changed.emit(value)

    def cell_count(self) -> int:
        return self._spinbox.value()
