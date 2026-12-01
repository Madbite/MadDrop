from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QPoint, QSettings, QSize, QThread, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QDragEnterEvent,
    QDropEvent,
    QIcon,
    QImage,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from maddrop.core.identity import certificate_der, load_private_key
from maddrop.core.network import LanTransferService
from maddrop.core.pairing import pairing_code
from maddrop.core.platform_support import dialog_minimum_width
from maddrop.core.profile import (
    Profile,
    ProfileStore,
    available_space,
    capacity_warning,
    transfer_limit,
    upgrade,
)
from maddrop.core.protocol import (
    IncomingOffer,
    PairingRequest,
    PeerDevice,
    parse_address,
)
from maddrop.core.qr import encode as encode_qr
from maddrop.core.qr import pairing_link, parse_pairing_link
from maddrop.core.sender import PairWorker, SendWorker
from maddrop.resources import asset_path
from maddrop.ui.account import AccountDialog, UpsellDialog
from maddrop.ui.animation import fade_in, flash, slide_in
from maddrop.ui.swipe import FlyingChip, SwipeToSend

APP_STYLE = """
QMainWindow, QWidget#root {
    background: #080a10;
    color: #f8fbff;
}
QWidget {
    color: #f8fbff;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 10pt;
}
QLabel#eyebrow {
    color: #b3c1d6;
    font-size: 9pt;
    font-weight: 600;
}
QLabel#muted {
    color: #c6d2e4;
}
QLabel#headline {
    font-size: 26pt;
    font-weight: 650;
    color: #f8faff;
}
QLabel#sectionTitle {
    font-size: 13pt;
    font-weight: 650;
    color: #f5f8fd;
}
QLabel#brand {
    font-size: 15pt;
    font-weight: 750;
    letter-spacing: 0.3px;
}
QLabel#brandLogo {
    background: #0c111b;
    border: 1px solid #203858;
    border-radius: 10px;
}
QFrame#panel {
    background: #10151e;
    border: 1px solid #202a38;
    border-radius: 16px;
}
QFrame#dropZone {
    background: #0b1018;
    border: 1px dashed #29405e;
    border-radius: 14px;
}
QFrame#dropZone[dragging="true"] {
    border: 1px solid #006fff;
    background: #101d31;
}
QFrame#deviceRow, QFrame#transferRow {
    background: #141b27;
    border: 1px solid #222e40;
    border-radius: 12px;
}
QFrame#deviceRow[selected="true"] {
    border: 1px solid #006fff;
    background: #10203a;
}
QFrame#deviceRow[paired="true"] {
    border: 1px solid #1f4a73;
}
QFrame#deviceRow[receiving="true"] {
    border: 1px solid #4da3ff;
    background: #12253c;
}
QLabel#deviceIcon {
    background: #17243a;
    border-radius: 14px;
}
QPushButton#statusPill {
    color: #d6e6ff;
    background: #101b2d;
    border: 1px solid #254b7c;
    border-radius: 11px;
    padding: 6px 10px;
    font-size: 9pt;
    font-weight: 600;
}
QPushButton {
    background: #192333;
    border: 1px solid #2a394e;
    border-radius: 9px;
    padding: 9px 13px;
    color: #f0f4fa;
    font-weight: 600;
}
QPushButton:hover {
    background: #202f44;
    border-color: #3d587b;
}
QPushButton:pressed {
    background: #121a27;
}
QPushButton:disabled {
    color: #97a5b9;
    background: #141b26;
    border-color: #202938;
}
QPushButton#primaryButton {
    background: #006fff;
    color: #ffffff;
    border: 1px solid #006fff;
    padding: 11px 16px;
}
QPushButton#primaryButton:hover {
    background: #2182ff;
    border-color: #2182ff;
}
QPushButton#primaryButton:disabled {
    color: #bccadd;
    background: #1a2b43;
    border-color: #1a2b43;
}
QPushButton#quietButton {
    background: transparent;
    border-color: transparent;
    color: #d7e1f0;
}
QPushButton#quietButton:hover {
    background: #151e2b;
    border-color: #26364c;
}
QListWidget {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget::item {
    background: #141b27;
    border: 1px solid #222e40;
    border-radius: 8px;
    padding: 9px 10px;
    margin: 3px 0;
}
QListWidget::item:selected {
    background: #10203a;
    border-color: #006fff;
}
QProgressBar {
    background: #263247;
    border: none;
    border-radius: 4px;
    height: 7px;
    text-align: center;
}
QProgressBar::chunk {
    background: #006fff;
    border-radius: 4px;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    width: 8px;
    background: transparent;
}
QScrollBar::handle:vertical {
    background: #30415b;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QLineEdit {
    background: #0c111a;
    border: 1px solid #2a394e;
    border-radius: 8px;
    padding: 9px 10px;
    selection-background-color: #006fff;
}
QMenu {
    background: #10151e;
    border: 1px solid #26364b;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item {
    padding: 8px 26px 8px 12px;
    border-radius: 5px;
}
QMenu::item:selected {
    background: #14294a;
}
QDialog {
    background: #10151e;
}
"""


def format_bytes(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
    return f"{size} B"


def format_duration(seconds: int) -> str:
    if seconds <= 0:
        return "under a second"
    minutes, remaining = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} hr {minutes:02} min"
    if minutes:
        return f"{minutes} min {remaining:02} sec"
    return f"{remaining} sec"


class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("dropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(165)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)
        layout.addStretch()
        self.title = QLabel("Drop files here")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("font-size: 14pt; font-weight: 650;")
        layout.addWidget(self.title)
        subtitle = QLabel("or choose files from your device")
        subtitle.setObjectName("muted")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)
        layout.addStretch()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            self.setProperty("dragging", True)
            self.style().unpolish(self)
            self.style().polish(self)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragging", False)
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragging", False)
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [
            Path(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        if paths:
            self.files_dropped.emit(paths)
        event.acceptProposedAction()


class DeviceRow(QFrame):
    selected = Signal(str)
    pair_requested = Signal(str)

    def __init__(self, peer: PeerDevice, is_selected: bool = False) -> None:
        super().__init__()
        self.peer = peer
        self.setObjectName("deviceRow")
        self.setProperty("selected", is_selected)
        self.setProperty("paired", peer.paired)
        self.setMinimumHeight(84)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)

        icon = QLabel()
        icon.setObjectName("deviceIcon")
        icon.setFixedSize(42, 42)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon).pixmap(22, 22)
        icon.setPixmap(pixmap)
        layout.addWidget(icon)

        details = QVBoxLayout()
        details.setSpacing(3)
        name = QLabel(peer.name)
        name.setStyleSheet("font-weight: 650;")
        subtitle = QLabel(f"{peer.platform}  ·  {self._status_text()}")
        subtitle.setObjectName("muted")
        subtitle.setStyleSheet("font-size: 9pt;")
        details.addWidget(name)
        details.addWidget(subtitle)
        layout.addLayout(details, 1)

        if (not peer.paired or peer.identity_changed) and peer.can_pair:
            pair_button = QPushButton("Pair")
            pair_button.setObjectName("quietButton")
            pair_button.setMinimumWidth(56)
            pair_button.clicked.connect(
                lambda: self.pair_requested.emit(peer.device_id)
            )
            layout.addWidget(pair_button)

        button = QPushButton("Selected" if is_selected else "Select")
        button.setObjectName("quietButton")
        button.setMinimumWidth(82)
        button.clicked.connect(lambda: self.selected.emit(peer.device_id))
        layout.addWidget(button)

    def _status_text(self) -> str:
        if self.peer.identity_changed:
            return "Identity changed — pair again"
        if self.peer.paired:
            return "Paired"
        if not self.peer.can_pair:
            return "Older MadDrop — update to pair"
        return "Not paired"

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def pulse(self) -> None:
        self.setProperty("receiving", True)
        self.style().unpolish(self)
        self.style().polish(self)
        QTimer.singleShot(700, self._end_pulse)

    def _end_pulse(self) -> None:
        self.setProperty("receiving", False)
        self.style().unpolish(self)
        self.style().polish(self)


class TransferRow(QFrame):
    def __init__(self, title: str, direction: str) -> None:
        super().__init__()
        self.setObjectName("transferRow")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        self.title_label = QLabel(title)
        self.title_label.setStyleSheet("font-weight: 650;")
        self.status_label = QLabel(direction)
        self.status_label.setObjectName("muted")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.title_label, 1)
        top.addWidget(self.status_label)
        layout.addLayout(top)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        layout.addWidget(self.progress)
        self._created = time.monotonic()

        self.detail_label = QLabel("Preparing transfer")
        self.detail_label.setObjectName("muted")
        self.detail_label.setStyleSheet("font-size: 9pt;")
        layout.addWidget(self.detail_label)

        self.note_label = QLabel("")
        self.note_label.setWordWrap(True)
        self.note_label.setStyleSheet("font-size: 9pt; color: #ffb454;")
        self.note_label.hide()
        layout.addWidget(self.note_label)

    def set_status(self, status: str, detail: str | None = None) -> None:
        self.status_label.setText(status)
        if detail:
            self.detail_label.setText(detail)
        if status in {"Sent", "Received"}:
            self.progress.setValue(100)
            self.progress.hide()
        elif status in {"Failed", "Declined"}:
            self.progress.hide()

    def set_progress(
        self,
        current: int,
        total: int,
        speed: float,
        eta: int,
        detail: str | None = None,
    ) -> None:
        # Local transfers usually finish instantly, so the bar only appears
        # when a transfer is genuinely still running after half a second.
        if current < total and time.monotonic() - self._created > 0.5:
            self.progress.show()
        self.progress.setValue(round(100 * current / total) if total else 100)
        text = f"{format_bytes(current)} of {format_bytes(total)}"
        if speed > 0:
            text += f"  ·  {format_bytes(int(speed))}/s  ·  {format_duration(eta)} left"
        if detail:
            text = f"{detail}  ·  {text}"
        self.detail_label.setText(text)

    def add_note(self, text: str) -> None:
        self.note_label.setText(text)
        self.note_label.show()


class IncomingTransferDialog(QDialog):
    def __init__(self, offer: IncomingOffer, download_directory: Path, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Incoming transfer")
        self.setMinimumWidth(dialog_minimum_width(460))
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)

        title = QLabel(f"{offer.sender_name} wants to send files")
        title.setStyleSheet("font-size: 15pt; font-weight: 700;")
        layout.addWidget(title)
        total = format_bytes(offer.total_bytes)
        summary = QLabel(f"{len(offer.files)} files  ·  {total}")
        summary.setObjectName("muted")
        layout.addWidget(summary)
        safety_note = QLabel("Only accept files from devices you recognize.")
        safety_note.setObjectName("muted")
        safety_note.setStyleSheet("font-size: 9pt;")
        layout.addWidget(safety_note)

        file_list = QListWidget()
        file_list.setMinimumHeight(min(40 + 40 * len(offer.files), 220))
        file_list.setMaximumHeight(220)
        for item in offer.files:
            entry = QListWidgetItem(f"{item.name}  ·  {format_bytes(item.size)}")
            entry.setIcon(QApplication.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon))
            file_list.addItem(entry)
        layout.addWidget(file_list)

        destination = QLabel(f"Files will be saved to\n{download_directory}")
        destination.setObjectName("muted")
        destination.setWordWrap(True)
        layout.addWidget(destination)

        free = available_space(download_directory)
        warning = capacity_warning(offer.total_bytes, download_directory)
        if warning:
            warning_label = QLabel(warning)
            warning_label.setWordWrap(True)
            warning_label.setStyleSheet("color: #ff8a80; font-weight: 600;")
            layout.addWidget(warning_label)

        buttons = QHBoxLayout()
        buttons.addStretch()
        reject = QPushButton("Reject")
        accept = QPushButton("Accept and save")
        accept.setObjectName("primaryButton")
        reject.clicked.connect(self.reject)
        accept.clicked.connect(self.accept)
        if free > 0 and offer.total_bytes > free:
            accept.setEnabled(False)
            accept.setToolTip("There is not enough free space to save this transfer.")
        buttons.addWidget(reject)
        buttons.addWidget(accept)
        layout.addLayout(buttons)


class PairingDialog(QDialog):
    """Shows the 3-digit code on both devices while they pair."""

    def __init__(
        self, device_name: str, code: str, incoming: bool, parent=None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pair device")
        self.setMinimumWidth(dialog_minimum_width(420))
        self.setModal(True)
        self._incoming = incoming
        self._finished = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)

        title = QLabel(
            f"Pair with {device_name}?"
            if incoming
            else f"Pairing with {device_name}"
        )
        title.setStyleSheet("font-size: 15pt; font-weight: 700;")
        title.setWordWrap(True)
        layout.addWidget(title)

        note = QLabel(
            "Check that this 3-digit code matches the one shown on the other "
            "device. Only pair with devices you recognize."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.code_label = QLabel("  ".join(code))
        self.code_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_label.setStyleSheet(
            "font-size: 34pt; font-weight: 750; letter-spacing: 6px; color: #4da3ff;"
        )
        layout.addWidget(self.code_label)

        self.status_label = QLabel(
            "" if incoming else "Waiting for the other device to confirm…"
        )
        self.status_label.setObjectName("muted")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.decline_button = QPushButton("Decline" if incoming else "Cancel")
        self.accept_button = QPushButton("Pair" if incoming else "Done")
        self.accept_button.setObjectName("primaryButton")
        if not incoming:
            self.accept_button.setEnabled(False)
        self.decline_button.clicked.connect(self.reject)
        self.accept_button.clicked.connect(self.accept)
        buttons.addWidget(self.decline_button)
        buttons.addWidget(self.accept_button)
        layout.addLayout(buttons)

    def finish(self, success: bool, message: str, code: str | None = None) -> None:
        if self._finished:
            return
        self._finished = True
        if code:
            self.code_label.setText("  ".join(code))
        self.status_label.setText(message)
        if success:
            self.accept_button.setEnabled(True)
            self.accept_button.setText("Done")
            self.decline_button.setVisible(False)
            self.accept_button.setFocus()
        else:
            self.reject()


QR_DISPLAY_SIZE = 224
QR_QUIET_ZONE = 4


def qr_image(modules: list[list[bool]], device_ratio: float = 1.0) -> QImage:
    """Paint a QR matrix at a whole-pixel scale so the modules stay crisp.

    The scale follows the screen's pixel ratio, otherwise a high-DPI screen would
    draw the code at half the size the dialog asks for.
    """
    across = len(modules) + QR_QUIET_ZONE * 2
    scale = max(2, round(QR_DISPLAY_SIZE * device_ratio / across))
    image = QImage(across * scale, across * scale, QImage.Format.Format_RGB32)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#080a10"))
    for row, modules_row in enumerate(modules):
        for column, dark in enumerate(modules_row):
            if dark:
                painter.drawRect(
                    (column + QR_QUIET_ZONE) * scale,
                    (row + QR_QUIET_ZONE) * scale,
                    scale,
                    scale,
                )
    painter.end()
    image.setDevicePixelRatio(device_ratio)
    return image


class PairingQrDialog(QDialog):
    """A code a phone can scan instead of typing an address by hand."""

    def __init__(self, address: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pair with a phone")
        self.setMinimumWidth(dialog_minimum_width(420))
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(14)

        title = QLabel("Scan this with a phone")
        title.setStyleSheet("font-size: 15pt; font-weight: 700;")
        layout.addWidget(title)

        code = QLabel()
        code.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if address:
            host, port = parse_address(address)
            code.setPixmap(
                QPixmap.fromImage(
                    qr_image(encode_qr(pairing_link(host, port)), self.devicePixelRatioF())
                )
            )
        else:
            code.setText("MadDrop is not on a network yet, so there is no address to share.")
            code.setObjectName("muted")
            code.setWordWrap(True)
        layout.addWidget(code)

        if address:
            note = QLabel(
                "Point the phone's camera at the code, or open MadDrop on the phone "
                "and choose Connect by address with the address below."
            )
            note.setObjectName("muted")
            note.setWordWrap(True)
            layout.addWidget(note)

            address_label = QLabel(address)
            address_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            address_label.setStyleSheet(
                "font-size: 13pt; font-weight: 650; letter-spacing: 1px; color: #4da3ff;"
            )
            address_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(address_label)

        buttons = QHBoxLayout()
        buttons.addStretch()
        done = QPushButton("Done")
        done.setObjectName("primaryButton")
        done.clicked.connect(self.accept)
        buttons.addWidget(done)
        layout.addLayout(buttons)


COMPACT_WIDTH = 980


class AddressProbe(QThread):
    """Looks up a device by address without blocking the window."""

    found = Signal(object)
    failed = Signal(str)

    def __init__(self, service: LanTransferService, host: str, port: int) -> None:
        super().__init__()
        self.service = service
        self.host = host
        self.port = port

    def run(self) -> None:
        try:
            self.found.emit(self.service.connect_to_device(self.host, self.port))
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    network_failed = Signal(str)
    address_ready = Signal(str)

    def __init__(
        self,
        service: LanTransferService,
        settings: QSettings,
        device_id: str,
        display_name: str,
        download_directory: Path,
        profile_store: ProfileStore | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.settings = settings
        self.device_id = device_id
        self.display_name = display_name
        self.download_directory = download_directory.expanduser()
        self.devices: dict[str, PeerDevice] = {}
        self.device_rows: dict[str, DeviceRow] = {}
        self.selected_device_id: str | None = None
        self.workers: dict[str, SendWorker] = {}
        self.pair_workers: dict[str, PairWorker] = {}
        self.transfer_rows: dict[str, TransferRow] = {}
        self._secret_buffer = ""
        self._seen_devices: set[str] = set()
        self._intro_played = False
        self.profile_store = profile_store
        self.profile: Profile | None = (
            profile_store.current() if profile_store is not None else None
        )
        self._network_starting = False
        self.network_failed.connect(self._network_unavailable)
        self.address_ready.connect(self._show_address)
        self._manual_peers: dict[str, PeerDevice] = {}
        self._probe_workers: list[AddressProbe] = []
        self._last_address = ""
        self._load_manual_peers()

        self.setWindowTitle("MadDrop")
        self.setWindowIcon(QIcon(str(asset_path("maddrop.ico"))))
        self.setMinimumSize(360, 520)
        self.resize(1180, 800)
        self.setStyleSheet(APP_STYLE)
        self._build_ui()
        self._update_account_button()

        self.service.devices_changed.connect(self._update_devices)
        self.service.status_changed.connect(self._set_network_status)
        self.service.offer_received.connect(self._handle_incoming_offer)
        self.service.incoming_progress.connect(self._update_incoming_progress)
        self.service.incoming_complete.connect(self._incoming_complete)
        self.service.incoming_failed.connect(self._incoming_failed)
        self.service.incoming_scanned.connect(self._incoming_scanned)
        self.service.pair_requested.connect(self._handle_pair_request)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(32, 24, 32, 26)
        outer.setSpacing(24)

        header = QHBoxLayout()
        header.setSpacing(14)
        logo = QLabel()
        logo.setObjectName("brandLogo")
        logo.setFixedSize(42, 42)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(
            QPixmap(str(asset_path("maddrop_logo.png"))).scaled(
                QSize(34, 34),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        header.addWidget(logo)
        brand = QLabel("MadDrop")
        brand.setObjectName("brand")
        header.addWidget(brand)
        header.addSpacing(14)
        tagline = QLabel("Send directly. Stay in control.")
        tagline.setObjectName("muted")
        header.addWidget(tagline)
        header.addStretch()

        self.account_button = QPushButton("Sign in")
        self.account_button.setObjectName("quietButton")
        self.account_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.account_button.clicked.connect(self._open_account)
        header.addWidget(self.account_button)

        self.network_status = QPushButton("Starting local discovery…")
        self.network_status.setObjectName("statusPill")
        self.network_status.setCursor(Qt.CursorShape.PointingHandCursor)
        self.network_status.clicked.connect(self.start_network)
        header.addWidget(self.network_status)

        self.device_menu_button = QPushButton(self.display_name)
        self.device_menu_button.setObjectName("quietButton")
        self.device_menu_button.setMenu(self._create_device_menu())
        header.addWidget(self.device_menu_button)
        outer.addLayout(header)

        intro = QVBoxLayout()
        intro.setSpacing(6)
        headline = QLabel("Share files with nearby devices")
        headline.setObjectName("headline")
        subtitle = QLabel(
            "Fast, direct transfers over your local network. Your files stay between devices."
        )
        subtitle.setObjectName("muted")
        intro.addWidget(headline)
        intro.addWidget(subtitle)
        outer.addLayout(intro)

        self.main_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.main_row.setSpacing(18)
        self.send_panel = self._build_send_panel()
        self.devices_panel = self._build_devices_panel()
        self.main_row.addWidget(self.send_panel, 11)
        self.main_row.addWidget(self.devices_panel, 9)
        outer.addLayout(self.main_row, 1)
        self._apply_compact_layout(self.width() < COMPACT_WIDTH)

        self.history_panel = self._build_history_panel()
        outer.addWidget(self.history_panel)

    def _panel(self, title: str, subtitle: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("panel")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        header = QHBoxLayout()
        label = QLabel(title)
        label.setObjectName("sectionTitle")
        header.addWidget(label)
        header.addStretch()
        if subtitle:
            note = QLabel(subtitle)
            note.setObjectName("muted")
            header.addWidget(note)
        layout.addLayout(header)
        return frame, layout

    def _build_send_panel(self) -> QFrame:
        frame, layout = self._panel("Send files")
        self.drop_zone = DropZone()
        self.drop_zone.files_dropped.connect(self._add_files)
        layout.addWidget(self.drop_zone)

        buttons = QHBoxLayout()
        self.add_files_button = QPushButton("Choose files")
        self.add_files_button.clicked.connect(self._choose_files)
        self.remove_file_button = QPushButton("Remove selected")
        self.remove_file_button.setObjectName("quietButton")
        self.remove_file_button.clicked.connect(self._remove_selected_file)
        buttons.addWidget(self.add_files_button)
        buttons.addWidget(self.remove_file_button)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.file_list = QListWidget()
        self.file_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.file_list.setMinimumHeight(106)
        self.file_list.setMaximumHeight(160)
        self.file_list.itemSelectionChanged.connect(self._update_send_button)
        layout.addWidget(self.file_list)
        self.file_count_label = QLabel("No files selected")
        self.file_count_label.setObjectName("muted")
        layout.addWidget(self.file_count_label)

        target_line = QHBoxLayout()
        target_title = QLabel("Send to")
        target_title.setObjectName("muted")
        self.selected_target = QLabel("Choose a nearby device")
        self.selected_target.setStyleSheet("font-weight: 650;")
        target_line.addWidget(target_title)
        target_line.addSpacing(8)
        target_line.addWidget(self.selected_target, 1)
        self.send_button = QPushButton("Send files")
        self.send_button.setObjectName("primaryButton")
        self.send_button.setMinimumWidth(135)
        self.send_button.clicked.connect(self._send_files)
        target_line.addWidget(self.send_button)
        layout.addLayout(target_line)

        # Hidden gesture: type "drop" on the window to reveal the swipe rail.
        self.swipe = SwipeToSend("Swipe to send")
        self.swipe.setEnabled(False)
        self.swipe.swiped.connect(self._send_files)
        self.swipe.hide()
        layout.addWidget(self.swipe)
        return frame

    def _build_devices_panel(self) -> QFrame:
        frame, layout = self._panel("Nearby devices", "Same Wi-Fi or LAN")
        self.device_count = QLabel("Searching")
        self.device_count.setObjectName("muted")
        layout.addWidget(self.device_count)

        self.device_scroll = QScrollArea()
        self.device_scroll.setWidgetResizable(True)
        self.device_scroll.setMinimumHeight(300)
        self.device_scroll.setStyleSheet("background: transparent;")
        self.device_scroll.viewport().setStyleSheet("background: transparent;")
        self.device_contents = QWidget()
        self.device_contents.setStyleSheet("background: transparent;")
        self.device_list_layout = QVBoxLayout(self.device_contents)
        self.device_list_layout.setContentsMargins(0, 0, 0, 0)
        self.device_list_layout.setSpacing(10)
        self.device_scroll.setWidget(self.device_contents)
        layout.addWidget(self.device_scroll, 1)

        self.empty_devices = QLabel(
            "No other devices yet.\n\nOpen MadDrop on another device connected to this network."
        )
        self.empty_devices.setObjectName("muted")
        self.empty_devices.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_devices.setWordWrap(True)
        self.empty_devices.setMinimumHeight(170)
        layout.addWidget(self.empty_devices)
        self.device_scroll.hide()
        self.empty_devices.show()

        tip = QLabel("Transfers use an encrypted direct connection. Nothing is uploaded to a cloud.")
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        tip.setStyleSheet("font-size: 9pt; border-top: 1px solid #202b3f; padding-top: 10px;")
        layout.addWidget(tip)
        return frame

    def _build_history_panel(self) -> QFrame:
        frame, layout = self._panel("Recent transfers")
        self.history_empty = QLabel("Your transfer activity will appear here.")
        self.history_empty.setObjectName("muted")
        layout.addWidget(self.history_empty)
        self.history_rows = QVBoxLayout()
        self.history_rows.setSpacing(9)
        layout.addLayout(self.history_rows)
        return frame

    def _create_device_menu(self) -> QMenu:
        menu = QMenu(self)
        rename = menu.addAction("Change device name")
        rename.triggered.connect(self._change_device_name)
        folder = menu.addAction("Change receive folder")
        folder.triggered.connect(self._choose_receive_folder)
        open_folder = menu.addAction("Open receive folder")
        open_folder.triggered.connect(self._open_receive_folder)
        menu.addSeparator()
        by_address = menu.addAction("Connect by address…")
        by_address.triggered.connect(self._connect_by_address)
        menu.addSeparator()
        qr_pairing = menu.addAction("Pair a phone (QR code)…")
        qr_pairing.triggered.connect(self._show_pairing_qr)
        return menu

    def _connect_by_address(self) -> None:
        own = self.service.address_label() or "starting up"
        label = (
            "Enter the other device's address.\n\n"
            f"This device is reachable at {own}"
        )
        text, accepted = QInputDialog.getText(
            self, "Connect by address", label, text=self._last_address
        )
        if not accepted or not text.strip():
            return
        try:
            host, port = parse_address(text)
        except ValueError as exc:
            QMessageBox.warning(self, "Check the address", str(exc))
            return
        self._last_address = text.strip()
        self._connect_to(host, port)

    def _connect_to(self, host: str, port: int) -> None:
        self._set_network_status("Connecting…")
        worker = AddressProbe(self.service, host, port)
        worker.found.connect(self._manual_peer_found)
        worker.failed.connect(self._manual_peer_failed)
        worker.finished.connect(lambda: self._forget_probe(worker))
        self._probe_workers.append(worker)
        worker.start()

    def _show_pairing_qr(self) -> None:
        """The opposite direction: this device shows a code for a phone."""
        PairingQrDialog(self.service.address_label(), self).exec()

    def open_pairing_link(self, text: str) -> None:
        """A scanned `maddrop://` link handed over by the system."""
        try:
            host, port = parse_pairing_link(text)
        except ValueError as exc:
            QMessageBox.warning(self, "Check the pairing link", str(exc))
            return
        self._connect_to(host, port)

    def _forget_probe(self, worker: AddressProbe) -> None:
        if worker in self._probe_workers:
            self._probe_workers.remove(worker)
        worker.deleteLater()

    def _manual_peer_found(self, peer: PeerDevice) -> None:
        previous = self._manual_peers.get(peer.device_id)
        if previous is not None and previous.fingerprint != peer.fingerprint:
            # Same device id, different certificate: say so rather than trust it.
            peer = replace(peer, identity_changed=True)
        self._manual_peers[peer.device_id] = peer
        self._save_manual_peers()
        self.selected_device_id = peer.device_id
        # The address we just verified wins over any stale entry.
        self.devices[peer.device_id] = peer
        self._render_devices()
        self._set_network_status(f"Connected to {peer.name}")

    def _manual_peer_failed(self, message: str) -> None:
        self._set_network_status("Address not reachable")
        QMessageBox.warning(self, "Could not connect", message)

    def _show_address(self, label: str) -> None:
        self.statusBar().showMessage(f"This device is reachable at {label}", 15000)

    def _save_manual_peers(self) -> None:
        payload = [
            {
                "address": peer.address,
                "port": peer.port,
                "device_id": peer.device_id,
                "name": peer.name,
                "platform": peer.platform,
                "fingerprint": peer.fingerprint,
            }
            for peer in self._manual_peers.values()
        ]
        self.settings.setValue("manual/peers", json.dumps(payload))
        self.settings.sync()

    def _load_manual_peers(self) -> None:
        raw = self.settings.value("manual/peers", "")
        if not isinstance(raw, str) or not raw:
            return
        try:
            entries = json.loads(raw)
        except ValueError:
            return
        if not isinstance(entries, list):
            return
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            try:
                peer = PeerDevice(
                    device_id=str(entry["device_id"])[:64],
                    name=str(entry["name"])[:48] or "Saved device",
                    platform=str(entry.get("platform", "Device"))[:24],
                    address=str(entry["address"]),
                    port=int(entry["port"]),
                    fingerprint=str(entry["fingerprint"]).lower(),
                )
            except (KeyError, TypeError, ValueError):
                continue
            if len(peer.fingerprint) == 64 and peer.address and peer.device_id:
                self._manual_peers[peer.device_id] = peer

    def start_network(self) -> None:
        """Start discovery off the UI thread so the window stays instant."""
        if self._network_starting:
            return
        self._network_starting = True
        threading.Thread(
            target=self._start_network_worker,
            name="MadDrop network start",
            daemon=True,
        ).start()

    def _start_network_worker(self) -> None:
        try:
            self.service.start()
            label = self.service.address_label()
            if label:
                self.address_ready.emit(label)
        except Exception as exc:
            self.network_failed.emit(str(exc))
        finally:
            self._network_starting = False

    def _network_unavailable(self, message: str) -> None:
        self._set_network_status("Network unavailable — click to retry")
        QMessageBox.warning(
            self,
            "Local network unavailable",
            f"MadDrop could not start local discovery.\n\n{message}\n\n"
            "Check that this device is connected to Wi-Fi and allow MadDrop through "
            "the private-network firewall.",
        )

    def _set_network_status(self, status: str) -> None:
        self.network_status.setText(status)
        flash(self.network_status)

    def _create_transfer_row(
        self, transfer_id: str, title: str, direction: str
    ) -> TransferRow:
        existing = self.transfer_rows.get(transfer_id)
        if existing is not None:
            return existing
        row = TransferRow(title, direction)
        self.transfer_rows[transfer_id] = row
        self.history_empty.hide()
        self.history_rows.insertWidget(0, row)
        slide_in(row)
        while len(self.transfer_rows) > 5:
            oldest_id = next(iter(self.transfer_rows))
            if oldest_id == transfer_id:
                break
            oldest = self.transfer_rows.pop(oldest_id)
            self.history_rows.removeWidget(oldest)
            oldest.deleteLater()
        return row

    def _update_devices(self, devices: list[PeerDevice]) -> None:
        discovered = {peer.device_id: peer for peer in devices}
        # A discovered peer carries a fresher address, but the saved entry stays:
        # it is the fallback when discovery is blocked, and it remembers which
        # certificate this address had last time.
        self.devices = {**self._manual_peers, **discovered}
        self._render_devices()

    def _render_devices(self) -> None:
        if self.selected_device_id not in self.devices:
            self.selected_device_id = None
        while self.device_list_layout.count():
            item = self.device_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        self.device_rows = {}
        peers = sorted(self.devices.values(), key=lambda peer: peer.name.casefold())
        self.device_count.setText(
            f"{len(peers)} available" if peers else "Searching your local network"
        )
        self.empty_devices.setVisible(not peers)
        self.device_scroll.setVisible(bool(peers))
        arrivals = [
            peer.device_id for peer in peers if peer.device_id not in self._seen_devices
        ]
        for peer in peers:
            row = DeviceRow(peer, peer.device_id == self.selected_device_id)
            row.selected.connect(self._select_device)
            row.pair_requested.connect(self._pair_device)
            self.device_rows[peer.device_id] = row
            self.device_list_layout.addWidget(row)
            if peer.device_id in arrivals:
                fade_in(row, 240, min(arrivals.index(peer.device_id), 5) * 50)
        self._seen_devices.update(self.devices)
        self.device_list_layout.addStretch()
        if self.selected_device_id:
            self.selected_target.setText(self.devices[self.selected_device_id].name)
        else:
            self.selected_target.setText("Choose a nearby device")
        self._update_send_button()

    def _select_device(self, device_id: str) -> None:
        if device_id not in self.devices:
            return
        self.selected_device_id = device_id
        self._update_devices(list(self.devices.values()))

    def _add_files(self, paths: list[Path]) -> None:
        known = {self.file_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.file_list.count())}
        added = 0
        for path in paths:
            try:
                path = path.expanduser().resolve(strict=True)
                if not path.is_file() or str(path) in known:
                    continue
                item = QListWidgetItem(
                    QApplication.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon),
                    f"{path.name}  ·  {format_bytes(path.stat().st_size)}",
                )
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.file_list.addItem(item)
                known.add(str(path))
                added += 1
            except OSError:
                continue
        count = self.file_list.count()
        if added:
            flash(self.drop_zone, 280)
        total = 0
        for i in range(count):
            try:
                total += Path(
                    self.file_list.item(i).data(Qt.ItemDataRole.UserRole)
                ).stat().st_size
            except OSError:
                continue
        self.file_count_label.setText(
            "No files selected" if not count else f"{count} files  ·  {format_bytes(total)}"
        )
        self.drop_zone.title.setText(
            "Drop more files here" if count else "Drop files here"
        )
        self._update_send_button()

    def _choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Choose files to send")
        if files:
            self._add_files([Path(value) for value in files])

    def _remove_selected_file(self) -> None:
        for item in self.file_list.selectedItems():
            row = self.file_list.row(item)
            self.file_list.takeItem(row)
        self._add_files([])

    def _update_send_button(self) -> None:
        busy = any(worker.isRunning() for worker in self.workers.values())
        self.add_files_button.setEnabled(not busy)
        self.remove_file_button.setEnabled(
            not busy and bool(self.file_list.selectedItems())
        )
        self.drop_zone.setEnabled(not busy)
        can_send = (
            bool(self.file_list.count())
            and self.selected_device_id in self.devices
            and not busy
        )
        self.send_button.setEnabled(can_send)
        self.swipe.setEnabled(can_send)

    def _send_files(self) -> None:
        peer = self.devices.get(self.selected_device_id or "")
        if peer is None:
            return
        if peer.identity_changed:
            QMessageBox.warning(
                self,
                "Device identity changed",
                "This device's security identity changed since you paired with "
                "it. Pair again before sending files.",
            )
            return
        paths = [
            Path(self.file_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.file_list.count())
        ]
        total = 0
        for path in paths:
            try:
                total += path.stat().st_size
            except OSError:
                continue
        limit = transfer_limit(self.profile)
        if total > limit:
            self._offer_premium(
                f"This transfer is {format_bytes(total)}. Free accounts are "
                f"limited to {format_bytes(limit)} per transfer."
            )
            return
        self._play_send_animation(peer)
        transfer_id = str(uuid.uuid4())
        row = self._create_transfer_row(transfer_id, f"To {peer.name}", "Outgoing")
        row.set_status("Waiting for acceptance", "Waiting for the recipient to approve")

        worker = SendWorker(
            peer=peer,
            paths=paths,
            sender_name=self.display_name,
            sender_device_id=self.device_id,
            transfer_id=transfer_id,
        )
        worker.status_changed.connect(self._outgoing_status)
        worker.progress_changed.connect(self._outgoing_progress)
        worker.transfer_done.connect(self._outgoing_done)
        worker.finished.connect(lambda key=transfer_id: self._cleanup_worker(key))
        self.workers[transfer_id] = worker
        worker.start()
        self._update_send_button()

    def _play_send_animation(self, peer: PeerDevice) -> None:
        row = self.device_rows.get(peer.device_id)
        if row is None:
            return
        row.pulse()
        start = self.file_list.mapTo(
            self,
            QPoint(self.file_list.width() // 2, self.file_list.height() // 2),
        )
        end = row.mapTo(self, QPoint(row.width() // 2, row.height() // 2))
        names = [
            self.file_list.item(index).text().split("  ·  ")[0]
            for index in range(min(3, self.file_list.count()))
        ]
        for index, name in enumerate(names):
            FlyingChip(self, name, start, end).launch(index * 80)

    def _outgoing_status(self, transfer_id: str, status: str) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is not None:
            row.set_status(status)

    def _outgoing_progress(
        self,
        transfer_id: str,
        filename: str,
        current: int,
        total: int,
        speed: float,
        eta: int,
    ) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is not None:
            row.set_progress(current, total, speed, eta, filename)

    def _outgoing_done(self, transfer_id: str, success: bool, message: str) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is not None:
            row.set_status("Sent" if success else ("Declined" if "declined" in message.lower() else "Failed"), message)
        if success:
            self.file_list.clear()
            self._add_files([])
        elif "declined" not in message.lower() and "cancelled" not in message.lower():
            self.statusBar().showMessage(message, 7000)
        self._update_send_button()

    def _cleanup_worker(self, transfer_id: str) -> None:
        worker = self.workers.pop(transfer_id, None)
        if worker is not None:
            worker.deleteLater()
        self._update_send_button()

    def _handle_incoming_offer(self, offer: IncomingOffer) -> None:
        dialog = IncomingTransferDialog(offer, self.download_directory, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        if accepted:
            row = self._create_transfer_row(
                offer.transfer_id, f"From {offer.sender_name}", "Incoming"
            )
            row.set_status(
                "Accepted",
                f"Waiting for {len(offer.files)} file(s)  ·  {format_bytes(offer.total_bytes)}",
            )
        else:
            row = self._create_transfer_row(
                offer.transfer_id, f"From {offer.sender_name}", "Incoming"
            )
            row.set_status("Declined", "The request was rejected")
        self.service.decide_offer(offer.transfer_id, accepted)

    def _update_incoming_progress(
        self,
        transfer_id: str,
        filename: str,
        current: int,
        total: int,
        index: int,
        count: int,
        speed: float,
        eta: int,
    ) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is not None:
            row.set_status("Receiving")
            row.set_progress(
                current,
                total,
                speed,
                eta,
                f"{index}/{count}  ·  {filename}",
            )

    def _incoming_complete(
        self, transfer_id: str, paths: list[str], _directory: str
    ) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is not None:
            names = ", ".join(Path(path).name for path in paths[:3])
            if len(paths) > 3:
                names += f" and {len(paths) - 3} more"
            row.set_status("Received", f"Saved to {self.download_directory}  ·  {names}")

    def _incoming_failed(self, transfer_id: str, message: str) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is not None:
            row.set_status("Failed", message)
        self.statusBar().showMessage(message, 7000)

    def _update_account_button(self) -> None:
        if self.profile is None:
            self.account_button.setText("Sign in")
            self.account_button.setToolTip("Create a local MadDrop account")
        else:
            suffix = " · Premium" if self.profile.is_premium else ""
            self.account_button.setText(f"{self.profile.username}{suffix}")
            self.account_button.setToolTip(self.profile.email)

    def _open_account(self) -> None:
        dialog = AccountDialog(self, self.profile)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        profile = dialog.profile
        if profile is None:
            return
        if self.profile_store is not None:
            profile = self.profile_store.save(profile)
        self.profile = profile
        self._update_account_button()
        # Registering is the natural moment to ask about Premium.
        if not profile.is_premium:
            self._offer_premium()

    def _offer_premium(self, reason: str = "") -> None:
        dialog = UpsellDialog(self, reason)
        dialog.exec()
        if dialog.premium_enabled and self.profile is not None:
            upgraded = upgrade(self.profile)
            if self.profile_store is not None:
                upgraded = self.profile_store.save(upgraded)
            self.profile = upgraded
            self._update_account_button()

    def _incoming_scanned(
        self, transfer_id: str, name: str, risk: str, reason: str
    ) -> None:
        row = self.transfer_rows.get(transfer_id)
        if row is None:
            return
        label = "High risk" if risk == "dangerous" else "Check this file"
        row.add_note(f"{label}: {name} — {reason}")
        if risk == "dangerous":
            self.statusBar().showMessage(
                f"{name} was flagged by MadDrop's file check", 9000
            )

    def _pair_device(self, device_id: str) -> None:
        peer = self.devices.get(device_id)
        if peer is None:
            return
        if not peer.can_pair:
            QMessageBox.information(
                self,
                "Older MadDrop on that device",
                "That device is running an older version of MadDrop that cannot "
                "pair. Update MadDrop on it to use the 3-digit code; until then "
                "you can still send files, but the device cannot be verified.",
            )
            return
        try:
            certificate = certificate_der(self.service.certificate_path)
            private_key = load_private_key(self.service.private_key_path)
        except Exception as exc:
            QMessageBox.warning(
                self, "Pairing unavailable", f"MadDrop could not read its identity.\n\n{exc}"
            )
            return

        worker = PairWorker(
            peer=peer,
            device_id=self.device_id,
            display_name=self.display_name,
            fingerprint=self.service.fingerprint,
            certificate_der=certificate,
            private_key=private_key,
        )
        dialog = PairingDialog(
            peer.name,
            pairing_code(self.service.fingerprint, peer.fingerprint),
            incoming=False,
            parent=self,
        )
        worker.pairing_done.connect(partial(self._pairing_finished, dialog))
        worker.finished.connect(partial(self._forget_pair_worker, device_id))
        self.pair_workers[device_id] = worker
        worker.start()
        dialog.exec()

    def _pairing_finished(
        self, dialog: PairingDialog, success: bool, message: str, code: str
    ) -> None:
        dialog.finish(success, message, code or None)
        if success:
            self.service.refresh_devices()
            self.statusBar().showMessage(message, 6000)

    def _forget_pair_worker(self, device_id: str) -> None:
        self.pair_workers.pop(device_id, None)

    def _handle_pair_request(self, request: PairingRequest) -> None:
        dialog = PairingDialog(request.name, request.code, incoming=True, parent=self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self.service.decide_pair(request.request_id, accepted)
        if accepted:
            self.statusBar().showMessage(f"Paired with {request.name}", 6000)

    def _change_device_name(self) -> None:
        value, accepted = QInputDialog.getText(
            self,
            "Change device name",
            "Name shown to nearby devices:",
            QLineEdit.EchoMode.Normal,
            self.display_name,
        )
        if accepted and value.strip():
            self.display_name = value.strip()[:48]
            self.settings.setValue("device/name", self.display_name)
            self.device_menu_button.setText(self.display_name)
            self.service.set_display_name(self.display_name)

    def _choose_receive_folder(self) -> None:
        current = str(self.download_directory)
        selected = QFileDialog.getExistingDirectory(
            self, "Choose receive folder", current
        )
        if not selected:
            return
        try:
            self.service.set_download_directory(Path(selected))
            self.download_directory = Path(selected).expanduser().resolve()
            self.settings.setValue("receive/directory", str(self.download_directory))
        except OSError as exc:
            QMessageBox.warning(self, "Folder unavailable", str(exc))

    def _open_receive_folder(self) -> None:
        self.download_directory.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.download_directory)))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_compact_layout(self.width() < COMPACT_WIDTH)

    def _apply_compact_layout(self, compact: bool) -> None:
        """Phones are tall and narrow: stack the panels instead of shrinking them."""
        direction = (
            QBoxLayout.Direction.TopToBottom
            if compact
            else QBoxLayout.Direction.LeftToRight
        )
        if self.main_row.direction() != direction:
            self.main_row.setDirection(direction)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._intro_played:
            self._intro_played = True
            # Staggered entrance: the panels settle in one after another so the
            # window paints immediately instead of waiting on the slowest one.
            fade_in(self.send_panel, 280)
            fade_in(self.devices_panel, 280, 60)
            fade_in(self.history_panel, 280, 120)

    def keyPressEvent(self, event) -> None:
        text = event.text().lower()
        if text and text.isalpha():
            self._secret_buffer = (self._secret_buffer + text)[-6:]
            if self._secret_buffer.endswith("drop"):
                self._secret_buffer = ""
                self._reveal_swipe()
        super().keyPressEvent(event)

    def _reveal_swipe(self) -> None:
        if self.swipe.isHidden():
            self.swipe.show()
            fade_in(self.swipe, 260)
            self.statusBar().showMessage("Swipe mode unlocked", 4000)
        self._update_send_button()

    def closeEvent(self, event) -> None:
        for worker in self.workers.values():
            worker.requestInterruption()
        for worker in self.pair_workers.values():
            worker.requestInterruption()
        # Accept first: a dead network stack must never keep the window open.
        event.accept()
        self.service.stop()
        for worker in self.workers.values():
            worker.wait(1200)
        for worker in self.pair_workers.values():
            worker.wait(1200)
        event.accept()
