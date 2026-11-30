from __future__ import annotations

import platform
import sys
import uuid
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from maddrop.core.identity import app_data_directory
from maddrop.core.network import LanTransferService
from maddrop.core.platform_support import default_receive_directory
from maddrop.core.profile import ProfileStore
from maddrop.resources import asset_path
from maddrop.ui.main_window import MainWindow


def _default_receive_directory() -> Path:
    return default_receive_directory()


class PairingLinkHandler(QObject):
    """Open `maddrop://` links the system hands to the app.

    Android delivers a scanned link as intent data, which Qt turns into a file
    open event. On Windows the app is not registered for the scheme, so this
    normally stays idle there.
    """

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.FileOpen:
            url = event.url()  # type: ignore[attr-defined]
            if url.isValid() and url.scheme().lower() == "maddrop":
                self.window.open_pairing_link(url.toString())
                return True
        return False


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("MadDrop")
    application.setOrganizationName("MadDrop")
    application.setApplicationDisplayName("MadDrop")
    application.setWindowIcon(QIcon(str(asset_path("maddrop.ico"))))

    settings = QSettings("MadDrop", "MadDrop")
    device_id = str(settings.value("identity/deviceId", "") or "")
    if not device_id:
        device_id = str(uuid.uuid4())
        settings.setValue("identity/deviceId", device_id)

    default_name = platform.node().strip() or "This device"
    display_name = str(settings.value("device/name", default_name))
    download_directory = Path(
        str(settings.value("receive/directory", str(_default_receive_directory())))
    ).expanduser()

    try:
        service = LanTransferService(
            device_id=device_id,
            display_name=display_name,
            identity_directory=app_data_directory() / "identity",
            download_directory=download_directory,
        )
    except Exception as exc:
        QMessageBox.critical(None, "MadDrop could not start", str(exc))
        return 1

    window = MainWindow(
        service=service,
        settings=settings,
        device_id=device_id,
        display_name=display_name,
        download_directory=download_directory,
        profile_store=ProfileStore(app_data_directory() / "profile.json"),
    )
    # Keep the handler alive for as long as the window: it is parented to it.
    application.installEventFilter(PairingLinkHandler(window))
    window.show()
    # Paint the window first, then bring discovery up off the UI thread.
    QTimer.singleShot(0, window.start_network)
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
