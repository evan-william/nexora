from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class Composer(QTextEdit):
    submit_requested = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.submit_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class MessageBubble(QFrame):
    def __init__(
        self,
        role: str,
        content: str,
        attachment_path: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("UserMessage" if role == "user" else "AssistantMessage")
        self.setStyleSheet(
            "QFrame#UserMessage { background:#1b2820; border:1px solid #2c4937; border-radius:12px; }"
            "QFrame#AssistantMessage { background:transparent; border:none; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        header = QLabel("You" if role == "user" else "Nexora")
        header.setObjectName("SectionLabel")
        layout.addWidget(header)

        body = QTextBrowser()
        body.setOpenExternalLinks(True)
        body.setMarkdown(content)
        body.setFrameShape(QFrame.Shape.NoFrame)
        body.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        body.document().documentLayout().documentSizeChanged.connect(
            lambda size: body.setFixedHeight(max(34, int(size.height()) + 8))
        )
        layout.addWidget(body)

        if attachment_path:
            path = Path(attachment_path)
            preview = QLabel()
            preview.setAlignment(Qt.AlignmentFlag.AlignLeft)
            preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            if path.exists() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                pixmap = QPixmap(str(path))
                preview.setPixmap(
                    pixmap.scaledToWidth(640, Qt.TransformationMode.SmoothTransformation)
                )
            else:
                preview.setText(str(path))
                preview.setObjectName("Muted")
            layout.addWidget(preview)


class EmptyConversation(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)
        mark = QLabel("N")
        mark.setObjectName("BrandMark")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(34, 34)
        mark.setStyleSheet(
            "background:#1d2c23; border:1px solid #315640; border-radius:17px; color:#72e6a6;"
        )
        title = QLabel("What should we build?")
        title.setObjectName("DisplayTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        helper = QLabel(
            "Ask about the project, request a change, run tests, or type /image followed by a prompt."
        )
        helper.setObjectName("Muted")
        helper.setWordWrap(True)
        helper.setAlignment(Qt.AlignmentFlag.AlignCenter)
        helper.setMaximumWidth(520)
        layout.addWidget(mark)
        layout.addWidget(title)
        layout.addWidget(helper)


class ActivityRow(QWidget):
    def __init__(self, title: str, detail: str, ok: bool = True) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 7, 4, 7)
        row.setSpacing(8)
        dot = QFrame()
        dot.setFixedSize(7, 7)
        dot.setStyleSheet(
            f"background:{'#72e6a6' if ok else '#f28b82'}; border-radius:3px;"
        )
        labels = QVBoxLayout()
        labels.setSpacing(2)
        name = QLabel(title)
        detail_label = QLabel(detail)
        detail_label.setObjectName("Muted")
        detail_label.setWordWrap(True)
        labels.addWidget(name)
        labels.addWidget(detail_label)
        row.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(labels, 1)
