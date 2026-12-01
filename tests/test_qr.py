from __future__ import annotations

import unittest

from maddrop.core import qr
from maddrop.core.qr import LINK_SCHEME, encode, pairing_link, parse_pairing_link

# Verified against an independent decoder (zxing-cpp) when this encoder was
# written; it guards the layout, mask choice and error correction from drift.
PAIRING_MATRIX = (
    "1111111011110010101111111",
    "1000001000011000001000001",
    "1011101001010101101011101",
    "1011101000111111001011101",
    "1011101000111000001011101",
    "1000001001010000101000001",
    "1111111010101010101111111",
    "0000000011001101100000000",
    "1101101001000001001000001",
    "1001100100111111100011100",
    "0110111001010101100101001",
    "1001110000001000100111101",
    "0001011101110011011101011",
    "0011010100111101010111000",
    "0010101011000001101111111",
    "0011110001010011011001111",
    "0001011011110110111110100",
    "0000000011001010100010110",
    "1111111001010110101011001",
    "1000001001110110100011001",
    "1011101011000001111111010",
    "1011101011011100001101011",
    "1011101000111111000010111",
    "1000001010110001010001111",
    "1111111011110011101110001",
)


def as_rows(matrix: list[list[bool]]) -> tuple[str, ...]:
    return tuple("".join("1" if module else "0" for module in row) for row in matrix)


class PairingLinkTests(unittest.TestCase):
    def test_link_round_trips(self) -> None:
        link = pairing_link("192.168.1.20", 47731)
        self.assertEqual(link, "maddrop://192.168.1.20:47731")
        self.assertEqual(parse_pairing_link(link), ("192.168.1.20", 47731))

    def test_scanned_link_tolerates_wrapping(self) -> None:
        self.assertEqual(
            parse_pairing_link("  maddrop://10.0.0.5:47731\n"), ("10.0.0.5", 47731)
        )

    def test_plain_address_still_works(self) -> None:
        self.assertEqual(parse_pairing_link("10.0.0.5"), ("10.0.0.5", 47731))
        self.assertEqual(parse_pairing_link("10.0.0.5:5000"), ("10.0.0.5", 5000))

    def test_junk_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_pairing_link("maddrop://")
        with self.assertRaises(ValueError):
            parse_pairing_link("192.168.1.20:notaport")

    def test_scheme_is_the_one_the_manifest_answers(self) -> None:
        self.assertEqual(LINK_SCHEME, "maddrop://")


class QrEncodingTests(unittest.TestCase):
    def test_a_pairing_link_fits_an_old_phone_camera(self) -> None:
        matrix = encode(pairing_link("192.168.1.20", 47731))
        # Version 2: 25 modules across, plus a quiet zone on each side.
        self.assertEqual(len(matrix), 25)
        self.assertTrue(all(len(row) == 25 for row in matrix))

    def test_known_link_matches_the_verified_code(self) -> None:
        self.assertEqual(as_rows(encode(pairing_link("192.168.1.20", 47731))), PAIRING_MATRIX)

    def test_balance_penalty_matches_the_spec(self) -> None:
        self.assertEqual(qr._balance_penalty(50, 100), 0)
        self.assertEqual(qr._balance_penalty(51, 100), 0)
        self.assertEqual(qr._balance_penalty(55, 100), 10)
        self.assertEqual(qr._balance_penalty(0, 100), 100)

    def test_encoding_is_repeatable(self) -> None:
        first = encode(pairing_link("10.0.0.5", 47731))
        second = encode(pairing_link("10.0.0.5", 47731))
        self.assertEqual(as_rows(first), as_rows(second))

    def test_finder_patterns_are_in_three_corners(self) -> None:
        matrix = encode(pairing_link("192.168.1.20", 47731))
        size = len(matrix)
        finder = [
            [True] * 7,
            [True] + [False] * 5 + [True],
            [True, False, True, True, True, False, True],
            [True, False, True, True, True, False, True],
            [True, False, True, True, True, False, True],
            [True] + [False] * 5 + [True],
            [True] * 7,
        ]
        for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
            block = [row[left : left + 7] for row in matrix[top : top + 7]]
            self.assertEqual(block, finder)

    def test_timing_pattern_alternates(self) -> None:
        matrix = encode(pairing_link("192.168.1.20", 47731))
        row = matrix[6]
        self.assertEqual([module for module in row[8:-8]], [index % 2 == 0 for index in range(8, len(row) - 8)])

    def test_longer_text_grows_the_code_and_overflow_is_refused(self) -> None:
        small = encode(pairing_link("10.0.0.5", 47731))
        large = encode("x" * 200)
        self.assertLess(len(small), len(large))
        with self.assertRaises(ValueError):
            encode("x" * 400)


if __name__ == "__main__":
    unittest.main()
