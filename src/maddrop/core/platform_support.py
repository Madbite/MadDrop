"""Where this build runs, and what that changes about storage.

Desktop keeps data in the per-user application folder and files in Downloads.
Android keeps settings inside the app, but received files are written wherever
the phone lets an app save something the user can find again: the public
Download folder on older releases, and `Android/media/<package>` from Android 10
on, falling back to private app storage when neither can be written.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIRECTORY_NAME = "MadDrop"

# Public folders an app may write to, most useful first. Android 10 and later
# block the first two, and the write probe below then falls through.
ANDROID_DOWNLOAD_FOLDERS = ("/storage/emulated/0/Download", "/sdcard/Download")
ANDROID_MEDIA_ROOT = "/storage/emulated/0/Android/media"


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


def android_package_name() -> str:
    """Read our own package name out of the path Android gave us.

    It looks like `/data/data/<package>/...` or `/data/user/0/<package>/...`,
    which is all MadDrop needs to name its folder under `Android/media`.
    """
    try:
        parts = data_directory().parts
    except OSError:
        return ""
    for index, part in enumerate(parts):
        if part != "data":
            continue
        following = parts[index + 1] if index + 2 < len(parts) else ""
        if following == "data":
            return parts[index + 2]
        if (
            following == "user"
            and index + 3 < len(parts)
            and parts[index + 2].isdigit()
        ):
            return parts[index + 3]
    return ""


def android_media_directory() -> Path | None:
    """`Android/media/<package>` is readable from the Files app and over USB."""
    package = android_package_name()
    return Path(ANDROID_MEDIA_ROOT) / package if package else None


def _is_writable(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".maddrop-write-test-{os.getpid()}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError:
        return False
    return True


def android_public_directory() -> Path | None:
    """The first folder the phone will let MadDrop write to, or nothing."""
    for root in ANDROID_DOWNLOAD_FOLDERS:
        candidate = Path(root) / APP_DIRECTORY_NAME
        if _is_writable(candidate):
            return candidate
    media = android_media_directory()
    if media is not None:
        candidate = media / APP_DIRECTORY_NAME
        if _is_writable(candidate):
            return candidate
    return None


def default_receive_directory() -> Path:
    """Where received files land when the user has not chosen a folder."""
    if is_mobile():
        public = android_public_directory()
        if public is not None:
            return public
        return data_directory() / "received"
    downloads = _qt_location("DownloadLocation")
    return (downloads or (Path.home() / "Downloads")) / APP_DIRECTORY_NAME


def supports_folder_picker() -> bool:
    """Mobile builds pick their own folder, so there is nothing to browse to."""
    return not is_mobile()


def dialog_minimum_width(desktop_width: int) -> int:
    """Dialogs may not be wider than a phone screen, whatever the desktop wants."""
    return min(desktop_width, 320) if is_mobile() else desktop_width
