import sys

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from battery_monitor.main_window import MainWindow
from battery_monitor.theme import STYLESHEET


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Battery Monitor")
    app.setApplicationVersion("1.0.0")
    app.setStyleSheet(STYLESHEET)

    window = MainWindow()
    window.setWindowTitle("Battery Monitor")
    window.resize(500, 460)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
