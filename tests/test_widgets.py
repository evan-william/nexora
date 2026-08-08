import os
from math import ceil

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from nexora.ui.widgets import AutoHeightTextBrowser, MessageBubble  # noqa: E402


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
