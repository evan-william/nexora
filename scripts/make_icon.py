from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QGuiApplication, QIcon

root = Path(__file__).resolve().parents[1]
app = QGuiApplication([])
icon = QIcon(str(root / "assets" / "nexora.svg"))
pixmap = icon.pixmap(QSize(256, 256))
if not pixmap.save(str(root / "assets" / "nexora.ico"), "ICO"):
    raise SystemExit("Qt could not create the Windows icon.")
