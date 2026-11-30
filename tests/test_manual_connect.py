from __future__ import annotations

import tempfile
import time
import unittest
import uuid
from pathlib import Path

from PySide6.QtCore import Qt

from maddrop.core.network import LanTransferService
from maddrop.core.protocol import DEFAULT_PORT, parse_address
from maddrop.core.sender import SendWorker, probe_peer


class AddressParsingTests(unittest.TestCase):
    def test_a_bare_host_uses_the_default_port(self) -> None:
        self.assertEqual(parse_address("192.168.1.20"), ("192.168.1.20", DEFAULT_PORT))

    def test_an_explicit_port_is_kept(self) -> None:
        self.assertEqual(parse_address(" 192.168.1.20:5000 "), ("192.168.1.20", 5000))

    def test_impossible_ports_are_rejected(self) -> None:
        for value in ("host:0", "host:70000", "host:http", "host:-1"):
            with self.assertRaises(ValueError, msg=value):
                parse_address(value)

    def test_empty_or_spaced_addresses_are_rejected(self) -> None:
        for value in ("", "   ", "192.168.1.20 30"):
            with self.assertRaises(ValueError, msg=value):
                parse_address(value)


class _AutoAccept:
    """Accepts the next offer immediately, on the network thread."""

    def __init__(self, service: LanTransferService) -> None:
        self.service = service
        self.offers: list[object] = []
        service.offer_received.connect(
            self.accept, Qt.ConnectionType.DirectConnection
        )

    def accept(self, offer) -> None:
        self.offers.append(offer)
        self.service.decide_offer(offer.transfer_id, True)


class ManualConnectTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.received = root / "received"
        self.receiver = LanTransferService(
            device_id=str(uuid.uuid4()),
            display_name="Phone",
            identity_directory=root / "phone-id",
            download_directory=self.received,
        )
        self.sender = LanTransferService(
            device_id=str(uuid.uuid4()),
            display_name="Laptop",
            identity_directory=root / "laptop-id",
            download_directory=root / "sent",
        )
        self.receiver.start()
        self.sender.start()

    def tearDown(self) -> None:
        for service in (self.sender, self.receiver):
            try:
                service.stop()
            except Exception:
                pass
        self.tmp.cleanup()

    def test_the_other_device_answers_with_its_identity(self) -> None:
        peer = probe_peer("127.0.0.1", self.receiver.port)
        self.assertEqual(peer.device_id, self.receiver.device_id)
        self.assertEqual(peer.name, "Phone")
        self.assertEqual(peer.port, self.receiver.port)
        self.assertEqual(len(peer.fingerprint), 64)
        self.assertTrue(peer.can_pair)

    def test_the_pinned_fingerprint_is_stable(self) -> None:
        first = self.sender.connect_to_device("127.0.0.1", self.receiver.port)
        second = self.sender.connect_to_device("127.0.0.1", self.receiver.port)
        self.assertEqual(first.fingerprint, second.fingerprint)
        self.assertFalse(first.identity_changed)

    def test_connecting_to_your_own_address_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            self.sender.connect_to_device("127.0.0.1", self.sender.port)

    def test_a_wrong_address_explains_itself(self) -> None:
        with self.assertRaises(ConnectionError) as caught:
            self.sender.connect_to_device("127.0.0.1", 9)
        self.assertIn("Could not reach", str(caught.exception))

    def test_a_manual_peer_receives_a_file_without_any_discovery(self) -> None:
        peer = self.sender.connect_to_device("127.0.0.1", self.receiver.port)
        accepter = _AutoAccept(self.receiver)

        source = Path(self.tmp.name) / "holiday.txt"
        source.write_text("hello from the laptop", encoding="utf-8")

        worker = SendWorker(peer, [source], "Laptop", self.sender.device_id)
        outcome: dict[str, object] = {}
        worker.transfer_done.connect(
            lambda _tid, ok, message: outcome.update(ok=ok, message=message),
            Qt.ConnectionType.DirectConnection,
        )
        worker.run()

        self.assertTrue(accepter.offers, "the receiver never saw the offer")
        self.assertTrue(outcome.get("ok"), outcome.get("message"))

        destination = self.received / "holiday.txt"
        deadline = time.time() + 10
        while time.time() < deadline and not destination.exists():
            time.sleep(0.02)
        self.assertTrue(destination.exists(), "the file never arrived")
        self.assertEqual(destination.read_text(encoding="utf-8"), "hello from the laptop")


if __name__ == "__main__":
    unittest.main()
