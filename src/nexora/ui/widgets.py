from __future__ import annotations

from math import ceil, cos, pi, sin
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QElapsedTimer, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPixmap,
    QResizeEvent,
    QShowEvent,
)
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


class AnimatedNexoraMark(QWidget):
    """A restrained Nexora glyph: one intro orbit, or a loop while work is active."""

    def __init__(
        self,
        size: int = 44,
        *,
        active: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAccessibleName("Nexora")
        self._active = active
        self._progress = 0.0
        self._played = False
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(1500 if active else 850)
        self._animation.setEasingCurve(
            QEasingCurve.Type.Linear if active else QEasingCurve.Type.OutCubic
        )
        self._animation.setLoopCount(-1 if active else 1)
        self._animation.valueChanged.connect(self._set_progress)

    def _set_progress(self, value: object) -> None:
        self._progress = float(value)
        self.update()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        super().showEvent(event)
        if self._active or not self._played:
            self._played = True
            self._animation.start()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802
        self._animation.stop()
        super().hideEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = float(min(self.width(), self.height()))
        center = side / 2
        scale = 1.0 if self._active else 0.84 + (0.16 * self._progress)
        outer = side * 0.29 * scale
        inner = side * 0.075 * scale

        star = QPainterPath()
        for index in range(8):
            angle = (-pi / 2) + index * (pi / 4)
            radius = outer if index % 2 == 0 else inner
            point_x = center + cos(angle) * radius
            point_y = center + sin(angle) * radius
            if index == 0:
                star.moveTo(point_x, point_y)
            else:
                star.lineTo(point_x, point_y)
        star.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#72e6a6"))
        painter.drawPath(star)

        orbit_angle = (-pi / 2) + (2 * pi * self._progress)
        orbit_radius = side * 0.36
        dot_radius = max(1.5, side * 0.055)
        painter.setBrush(QColor("#eef5f0"))
        painter.drawEllipse(
            center + cos(orbit_angle) * orbit_radius - dot_radius,
            center + sin(orbit_angle) * orbit_radius - dot_radius,
            dot_radius * 2,
            dot_radius * 2,
        )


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


class ConversationHistoryRow(QWidget):
    def __init__(self, title: str, meta: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 6, 9, 6)
        layout.setSpacing(1)
        title_label = QLabel(title)
        title_label.setObjectName("TaskHistoryTitle")
        meta_label = QLabel(meta)
        meta_label.setObjectName("TaskHistoryMeta")
        layout.addWidget(title_label)
        layout.addWidget(meta_label)


class EmptyConversation(QWidget):
    def __init__(
        self,
        project_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(12)
        mark = AnimatedNexoraMark(48)
        title = QLabel("What should we build?")
        title.setObjectName("DisplayTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        helper = QLabel(
            f"Start a new task in {project_name}. Your previous tasks stay available in History."
            if project_name
            else "Add a project folder, then ask Nexora to inspect, change, or test it."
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
        dot = AnimatedNexoraMark(18, active=True)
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
