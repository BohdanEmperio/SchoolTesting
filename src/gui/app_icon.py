from pathlib import Path

from PySide6.QtGui import QGuiApplication, QIcon


_APP_ICON_PATH = (
    Path(__file__).resolve().parents[2] / "assets" / "icons" / "school_testing.png"
)


def load_app_icon() -> QIcon:
    """Load the shared application icon used by top-level windows."""
    if QGuiApplication.instance() is None:
        raise RuntimeError("Create the Qt application before loading its icon.")
    if not _APP_ICON_PATH.is_file():
        raise FileNotFoundError(f"Application icon not found: {_APP_ICON_PATH}")

    icon = QIcon(str(_APP_ICON_PATH))
    if icon.isNull():
        raise ValueError(f"Unable to load application icon: {_APP_ICON_PATH}")
    return icon
