from __future__ import annotations

from math import ceil
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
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


class AutoHeightTextBrowser(QTextBrowser):
    """Markdown browser that follows its laid-out document height without clipping."""

    height_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing_height = False
        self.setObjectName("MessageBody")
        self.setOpenExternalLinks(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.document().setDocumentMargin(0)
        self.document().setDefaultStyleSheet(
            "p { margin-top: 0px; margin-bottom: 8px; }"
            "ul, ol { margin-top: 4px; margin-bottom: 8px; }"
            "pre { white-space: pre-wrap; }"
        )
        self.document().documentLayout().documentSizeChanged.connect(self._sync_height)

    def setMarkdown(self, markdown: str) -> None:  # noqa: N802
        super().setMarkdown(markdown)
        self.document().setDocumentMargin(0)
        self._sync_height()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_height()

    def _sync_height(self, _size: object | None = None) -> None:
        if self._syncing_height:
            return
        self._syncing_height = True
        try:
            document = self.document()
            available_width = max(1, self.viewport().width())
            if abs(document.textWidth() - available_width) > 0.5:
                document.setTextWidth(available_width)
            document_height = ceil(document.documentLayout().documentSize().height())
            target = max(28, document_height + self.frameWidth() * 2 + 4)
            if self.height() != target:
                self.setFixedHeight(target)
                self.height_changed.emit()
        finally:
            self._syncing_height = False


class MessageBubble(QFrame):
    content_height_changed = Signal()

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

        body = AutoHeightTextBrowser()
        body.height_changed.connect(self.content_height_changed)
        body.setMarkdown(content)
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


class RunningTaskCard(QFrame):
    """Visible, safe task progress without exposing private chain-of-thought."""

    def __init__(self, model_name: str, project_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("RunningTaskCard")
        self.setAccessibleName("Current task progress")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(8)
        dot = QFrame()
        dot.setObjectName("RunningDot")
        dot.setFixedSize(8, 8)
        title = QLabel("Nexora is working")
        title.setObjectName("TaskTitle")
        self.elapsed_label = QLabel("0:00")
        self.elapsed_label.setObjectName("TaskElapsed")
        self.elapsed_label.setFixedWidth(44)
        self.elapsed_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        top.addWidget(dot)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(self.elapsed_label)

        self.status_label = QLabel("Sending your task to Gemini")
        self.status_label.setObjectName("TaskStatus")
        self.status_label.setWordWrap(True)
        meta = QLabel(f"{model_name}  ·  {project_name}")
        meta.setObjectName("Muted")
        meta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        progress = QProgressBar()
        progress.setObjectName("TaskProgress")
        progress.setRange(0, 0)
        progress.setTextVisible(False)
        progress.setFixedHeight(3)

        layout.addLayout(top)
        layout.addWidget(self.status_label)
        layout.addWidget(meta)
        layout.addWidget(progress)

        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._update_elapsed)
        self._timer.start()

    def set_status(self, status: str) -> None:
        self.status_label.setText(status)
        self.status_label.setAccessibleDescription(status)

    def finish(self) -> None:
        self._timer.stop()

    def _update_elapsed(self) -> None:
        seconds = max(0, self._elapsed.elapsed() // 1000)
        self.elapsed_label.setText(f"{seconds // 60}:{seconds % 60:02d}")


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
