import os
from math import ceil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from nexora.ui.widgets import (  # noqa: E402
    AnimatedNexoraMark,
    AutoHeightTextBrowser,
    MessageBubble,
)


def test_markdown_bubble_grows_to_full_document_height() -> None:
    app = QApplication.instance() or QApplication([])
    bubble = MessageBubble(
        "assistant",
        "**Task stopped safely.**\n\n"
        "Gemini quota exhausted. Check the active project limits and retry later.\n\n"
        "Your prompt is preserved above so you can retry.",
    )
    bubble.resize(720, 120)
    bubble.show()
    app.processEvents()

    body = bubble.findChild(AutoHeightTextBrowser)
    assert body is not None
    expected = ceil(body.document().documentLayout().documentSize().height())
    assert body.height() >= expected + 4
    assert body.verticalScrollBar().maximum() == 0
    bubble.close()


def test_nexora_mark_animates_without_using_the_old_n_badge() -> None:
    app = QApplication.instance() or QApplication([])
    mark = AnimatedNexoraMark(48)
    mark.show()
    app.processEvents()

    assert mark.accessibleName() == "Nexora"
    assert mark.size().width() == 48
    assert mark._animation.state().name == "Running"
    mark.close()
