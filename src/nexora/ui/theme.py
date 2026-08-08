from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

PALETTE = {
    "canvas": "#0d100e",
    "sidebar": "#111412",
    "surface": "#171b18",
    "surface_hover": "#1d221e",
    "surface_active": "#242b26",
    "border": "#29312b",
    "border_strong": "#39443c",
    "text": "#eef5f0",
    "text_secondary": "#a9b4ac",
    "text_muted": "#727d75",
    "accent": "#72e6a6",
    "accent_hover": "#86edb4",
    "accent_pressed": "#58cf8e",
    "accent_text": "#08120c",
    "danger": "#f28b82",
    "warning": "#f1c66d",
}


def app_stylesheet() -> str:
    p = PALETTE
    return f"""
    * {{
        font-family: "Manrope";
        font-size: 13px;
        color: {p["text"]};
    }}
    QMainWindow, QDialog, QWidget#AppRoot {{ background: {p["canvas"]}; }}
    QWidget#Sidebar {{
        background: {p["sidebar"]};
        border-right: 1px solid {p["border"]};
    }}
    QWidget#Inspector {{
        background: {p["sidebar"]};
        border-left: 1px solid {p["border"]};
    }}
    QWidget#OnboardingBrand {{ background: #101a14; border-right: 1px solid {p["border"]}; }}
    QLabel#BrandMark {{ color: {p["accent"]}; font-size: 18px; font-weight: 600; }}
    QLabel#DisplayTitle {{ font-size: 31px; font-weight: 600; }}
    QLabel#PageTitle {{ font-size: 17px; font-weight: 600; }}
    QLabel#DialogTitle {{ font-size: 20px; font-weight: 600; }}
    QLabel#SectionLabel {{ color: {p["text_muted"]}; font-size: 11px; font-weight: 600; }}
    QLabel#Muted, QLabel#HelperText {{ color: {p["text_secondary"]}; }}
    QLabel#ProjectPath {{ color: {p["text_muted"]}; font-size: 11px; }}
    QLabel#ComposerStatus {{ color: {p["accent"]}; font-size: 12px; font-weight: 600; }}
    QLabel#TaskTitle {{ font-weight: 600; }}
    QLabel#TaskStatus {{ color: {p["text_secondary"]}; }}
    QLabel#TaskElapsed {{ color: {p["text_muted"]}; font-family: "Cascadia Mono"; }}
    QLabel#TaskHistoryTitle {{ color: {p["text"]}; font-size: 12px; font-weight: 600; }}
    QLabel#TaskHistoryMeta {{ color: {p["text_muted"]}; font-size: 10px; }}
    QLabel#WarningText {{ color: {p["warning"]}; }}
    QLabel#PathWell {{
        background: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 8px;
        color: {p["text_secondary"]};
        padding: 9px 10px;
    }}
    QLabel#ErrorText {{ color: {p["danger"]}; }}
    QLabel#SuccessText {{ color: {p["accent"]}; }}
    QLabel#CapabilityPill {{
        background: #1d2c23;
        color: {p["accent"]};
        border: 1px solid #315640;
        border-radius: 9px;
        padding: 2px 8px;
        font-size: 11px;
    }}
    QPushButton {{
        min-height: 30px;
        padding: 0 10px;
        background: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 7px;
    }}
    QPushButton:hover {{ background: {p["surface_hover"]}; border-color: {p["border_strong"]}; }}
    QPushButton:pressed {{ background: {p["surface_active"]}; }}
    QPushButton:focus {{ border: 1px solid {p["accent"]}; }}
    QPushButton:disabled {{ color: {p["text_muted"]}; background: {p["sidebar"]}; }}
    QPushButton#PrimaryButton {{
        background: {p["accent"]};
        color: {p["accent_text"]};
        border-color: {p["accent"]};
        font-weight: 600;
    }}
    QPushButton#PrimaryButton:hover {{ background: {p["accent_hover"]}; }}
    QPushButton#PrimaryButton:pressed {{ background: {p["accent_pressed"]}; }}
    QPushButton#GhostButton {{ background: transparent; border-color: transparent; }}
    QPushButton#GhostButton:hover {{ background: {p["surface_hover"]}; }}
    QPushButton#DangerButton {{
        background: {p["danger"]};
        color: #1a0908;
        border-color: {p["danger"]};
        font-weight: 600;
    }}
    QFrame#RunningTaskCard {{
        background: #121814;
        border: 1px solid #315640;
        border-radius: 11px;
    }}
    QFrame#RunningDot {{ background: {p["accent"]}; border-radius: 4px; }}
    QProgressBar#TaskProgress {{
        background: #223027;
        border: none;
        border-radius: 1px;
    }}
    QProgressBar#TaskProgress::chunk {{ background: {p["accent"]}; border-radius: 1px; }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {{
        background: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 8px;
        selection-background-color: #315640;
        padding: 8px 10px;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
        border-color: {p["accent"]};
    }}
    QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled {{ color: {p["text_muted"]}; }}
    QTextBrowser#MessageBody {{
        background: transparent;
        border: none;
        border-radius: 0;
        padding: 0;
        selection-background-color: #315640;
    }}
    QRadioButton {{ spacing: 9px; font-weight: 600; }}
    QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        background: {p["surface"]};
    }}
    QRadioButton::indicator:checked {{
        background: {p["accent"]};
        border: 4px solid #193523;
    }}
    QListWidget, QTreeView {{
        background: transparent;
        border: none;
        outline: none;
    }}
    QListWidget::item {{ border-radius: 7px; padding: 7px 8px; margin: 1px 0; }}
    QListWidget::item:hover {{ background: {p["surface_hover"]}; }}
    QListWidget::item:selected {{ background: {p["surface_active"]}; color: {p["text"]}; }}
    QListWidget#ConversationList::item {{ padding: 0; margin: 1px 0; }}
    QListWidget#QueueList::item {{
        background: {p["surface"]};
        border: 1px solid {p["border"]};
        padding: 9px;
        margin: 2px 0;
    }}
    QListWidget#ModelList::item {{
        background: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 10px;
        padding: 12px;
        margin: 4px 0;
    }}
    QListWidget#ModelList::item:selected {{ border-color: {p["accent"]}; background: #17251c; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: #39423b; border-radius: 4px; min-height: 32px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QSplitter::handle {{ background: {p["border"]}; width: 1px; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ color: {p["text_muted"]}; padding: 8px 10px; border-bottom: 2px solid transparent; }}
    QTabBar::tab:selected {{ color: {p["text"]}; border-bottom-color: {p["accent"]}; }}
    QToolTip {{ background: {p["surface_active"]}; border: 1px solid {p["border_strong"]}; padding: 5px; }}
    QMenu#HistoryContextMenu {{
        background: {p["surface"]};
        border: 1px solid {p["border_strong"]};
        padding: 5px;
    }}
    QMenu#HistoryContextMenu::item {{ padding: 7px 28px 7px 10px; border-radius: 5px; }}
    QMenu#HistoryContextMenu::item:selected {{ background: {p["surface_active"]}; }}
    QMenu#HistoryContextMenu::separator {{ height: 1px; background: {p["border"]}; margin: 4px 6px; }}
    QMessageBox {{ background: {p["surface"]}; }}
    """


def dark_palette() -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(PALETTE["canvas"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(PALETTE["surface"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PALETTE["sidebar"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(PALETTE["surface"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(PALETTE["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#315640"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(PALETTE["text"]))
    return palette


def install_fonts(app: object, assets_dir: Path) -> None:
    font_id = QFontDatabase.addApplicationFont(str(assets_dir / "Manrope-Variable.ttf"))
    families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
    family = families[0] if families else QFontDatabase.systemFont(
        QFontDatabase.SystemFont.GeneralFont
    ).family()
    app.setFont(QFont(family, 10))
