"""Where this build runs, and what that changes about storage.

Desktop keeps data in the per-user application folder and files in Downloads.
Android has no user-visible Downloads folder an app may write to directly, so
both live inside the app's private storage instead.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIRECTORY_NAME = "MadDrop"


def is_android() -> bool:
    return sys.platform == "android" or "ANDROID_ARGUMENT" in os.environ


def is_ios() -> bool:
    return sys.platform == "ios"


def is_mobile() -> bool:
    return is_android() or is_ios()


def _qt_location(name: str) -> Path | None:
    """Ask Qt for a standard folder, tolerating a build without Qt."""
    try:
        from PySide6.QtCore import QStandardPaths
    except Exception:
        return None
    try:
        location = getattr(QStandardPaths.StandardLocation, name)
        value = QStandardPaths.writableLocation(location)
    except Exception:
        return None
    return Path(value) if value else None


def data_directory() -> Path:
    """Per-user private storage for the identity, profile and settings."""
    if is_mobile():
        from_qt = _qt_location("AppDataLocation")
        if from_qt is not None:
            return from_qt
        fallback = os.environ.get("ANDROID_PRIVATE") or os.environ.get("HOME")
        return Path(fallback or ".") / APP_DIRECTORY_NAME

    if sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return root / APP_DIRECTORY_NAME


def default_receive_directory() -> Path:
    """Where received files land when the user has not chosen a folder."""
    if is_mobile():
        return data_directory() / "received"
    downloads = _qt_location("DownloadLocation")
    return (downloads or (Path.home() / "Downloads")) / APP_DIRECTORY_NAME


def supports_folder_picker() -> bool:
    """Mobile builds save to app storage, so there is no folder to browse to."""
    return not is_mobile()


def dialog_minimum_width(desktop_width: int) -> int:
    """Dialogs may not be wider than a phone screen, whatever the desktop wants."""
    return min(desktop_width, 320) if is_mobile() else desktop_width
