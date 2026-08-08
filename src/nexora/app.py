from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from nexora.config import AppPaths, SettingsStore
from nexora.services.storage import Storage
from nexora.ui.main_window import MainWindow
from nexora.ui.theme import app_stylesheet, dark_palette, install_fonts


def resource_path(relative: str) -> Path:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return bundle_root / relative


def main() -> int:
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    QCoreApplication.setOrganizationName("Evan William")
    QCoreApplication.setApplicationName("Nexora")
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps)
    app = QApplication(sys.argv)
    app.setApplicationDisplayName("Nexora")
    app.setStyle("Fusion")
    install_fonts(app, resource_path("assets"))
    app.setPalette(dark_palette())
    app.setStyleSheet(app_stylesheet())
    icon_path = resource_path("assets/nexora.svg")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    paths = AppPaths.discover()
    window = MainWindow(SettingsStore(paths), Storage(paths.database_file))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
