"""A small, self-contained QR Code generator for the pairing link.

Phones from 2013 have weak cameras and little memory, so this encoder only
produces the sizes a short link needs: byte mode, error-correction level L
(the lowest, which keeps the code small), versions 1 to 10. That is a few
hundred lines of standard-library Python instead of a dependency the phone
build would have to carry.

The matrix is returned as rows of booleans, top row first, with no quiet zone.
"""

from __future__ import annotations

from .protocol import parse_address

LINK_SCHEME = "maddrop://"
MAX_VERSION = 10

# (number of blocks, codewords per block, data codewords per block) for level L.
_BLOCKS_L: dict[int, tuple[tuple[int, int, int], ...]] = {
    1: ((1, 26, 19),),
    2: ((1, 44, 34),),
    3: ((1, 70, 55),),
    4: ((1, 100, 80),),
    5: ((1, 134, 108),),
    6: ((2, 86, 68),),
    7: ((2, 98, 78),),
    8: ((2, 121, 97),),
    9: ((2, 146, 116),),
    10: ((2, 86, 68), (2, 87, 69)),
}

# Centre coordinates of the alignment patterns, per version.
_ALIGNMENT: dict[int, tuple[int, ...]] = {
    2: (6, 18),
    3: (6, 22),
    4: (6, 26),
    5: (6, 30),
    6: (6, 34),
    7: (6, 22, 38),
    8: (6, 24, 42),
    9: (6, 26, 46),
    10: (6, 28, 50),
}

_FORMAT_LEVEL_L = 0b01


def pairing_link(host: str, port: int) -> str:
    """The text a phone should read from the code on the computer."""
    return f"{LINK_SCHEME}{host}:{port}"


def parse_pairing_link(text: str) -> tuple[str, int]:
    """Read a scanned link, or a plain `host:port` a phone typed in by hand."""
    value = "".join(text.split())
    if value.lower().startswith(LINK_SCHEME):
        value = value[len(LINK_SCHEME) :]
    return parse_address(value)


# --- Reed-Solomon over GF(256), as QR Code specifies it -------------------


def _gf_tables() -> tuple[list[int], list[int]]:
    exponent = [0] * 512
    logarithm = [0] * 256
    value = 1
    for index in range(255):
        exponent[index] = value
        logarithm[value] = index
        value <<= 1
        if value & 0x100:
            value ^= 0x11D
    for index in range(255, 512):
        exponent[index] = exponent[index - 255]
    return exponent, logarithm


_GF_EXPONENT, _GF_LOGARITHM = _gf_tables()


def _gf_multiply(left: int, right: int) -> int:
    if left == 0 or right == 0:
        return 0
    return _GF_EXPONENT[_GF_LOGARITHM[left] + _GF_LOGARITHM[right]]


def _generator(degree: int) -> bytearray:
    result = bytearray([1])
    for index in range(degree):
        factor = _GF_EXPONENT[index]
        grown = bytearray(len(result) + 1)
        for position, coefficient in enumerate(result):
            grown[position] ^= coefficient
            grown[position + 1] ^= _gf_multiply(coefficient, factor)
        result = grown
    return result


def _remainder(data: bytes, degree: int) -> bytearray:
    generator = _generator(degree)
    working = bytearray(data) + bytearray(degree)
    for position in range(len(data)):
        factor = working[position]
        if not factor:
            continue
        for offset, coefficient in enumerate(generator):
            working[position + offset] ^= _gf_multiply(coefficient, factor)
    return working[len(data) :]


# --- Codewords ------------------------------------------------------------


def _data_codewords(version: int) -> int:
    return sum(count * data for count, _total, data in _BLOCKS_L[version])


def _payload_version(length: int) -> int:
    for version in range(1, MAX_VERSION + 1):
        count_bits = 8 if version < 10 else 16
        needed = 4 + count_bits + 8 * length
        if needed <= _data_codewords(version) * 8:
            return version
    raise ValueError("That link is too long for a pairing code.")


def _codewords(payload: bytes, version: int) -> bytearray:
    capacity = _data_codewords(version)
    count_bits = 8 if version < 10 else 16
    bits = [0, 1, 0, 0]  # byte mode
    bits += [int(digit) for digit in format(len(payload), f"0{count_bits}b")]
    for byte in payload:
        bits += [int(digit) for digit in format(byte, "08b")]
    bits += [0] * min(4, capacity * 8 - len(bits))
    while len(bits) % 8:
        bits.append(0)

    words = bytearray(
        int("".join(str(bit) for bit in bits[start : start + 8]), 2)
        for start in range(0, len(bits), 8)
    )
    pad = 0
    while len(words) < capacity:
        words.append(0xEC if pad % 2 == 0 else 0x11)
        pad += 1
    return words


def _interleave(data: bytearray, version: int) -> bytearray:
    blocks: list[tuple[bytes, bytearray]] = []
    offset = 0
    ecc_length = 0
    for count, total, length in _BLOCKS_L[version]:
        ecc_length = total - length
        for _ in range(count):
            chunk = bytes(data[offset : offset + length])
            offset += length
            blocks.append((chunk, _remainder(chunk, ecc_length)))

    output = bytearray()
    longest = max(len(chunk) for chunk, _ecc in blocks)
    for index in range(longest):
        for chunk, _ecc in blocks:
            if index < len(chunk):
                output.append(chunk[index])
    for index in range(ecc_length):
        for _chunk, ecc in blocks:
            output.append(ecc[index])
    return output


# --- Matrix ---------------------------------------------------------------


def _mask_bit(mask: int, row: int, column: int) -> bool:
    product = row * column
    if mask == 0:
        return (row + column) % 2 == 0
    if mask == 1:
        return row % 2 == 0
    if mask == 2:
        return column % 3 == 0
    if mask == 3:
        return (row + column) % 3 == 0
    if mask == 4:
        return (row // 2 + column // 3) % 2 == 0
    if mask == 5:
        return product % 2 + product % 3 == 0
    if mask == 6:
        return (product % 2 + product % 3) % 2 == 0
    return ((row + column) % 2 + product % 3) % 2 == 0


def _format_bits(mask: int) -> int:
    data = _FORMAT_LEVEL_L << 3 | mask
    remainder = data
    for _ in range(10):
        remainder = (remainder << 1) ^ ((remainder >> 9) * 0x537)
    return ((data << 10) | remainder) ^ 0x5412


def _version_bits(version: int) -> int:
    remainder = version
    for _ in range(12):
        remainder = (remainder << 1) ^ ((remainder >> 11) * 0x1F25)
    return version << 12 | remainder


def _layout(version: int) -> tuple[list[list[bool]], list[list[bool]]]:
    """Draw the fixed patterns and say which modules they occupy."""
    size = 17 + 4 * version
    modules = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def draw(row: int, column: int, dark: bool) -> None:
        modules[row][column] = dark
        fixed[row][column] = True

    # Finder patterns and the light separator around each one.
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for row_offset in range(-1, 8):
            for column_offset in range(-1, 8):
                row = top + row_offset
                column = left + column_offset
                if not (0 <= row < size and 0 <= column < size):
                    continue
                inside = 0 <= row_offset <= 6 and 0 <= column_offset <= 6
                dark = inside and (
                    row_offset in (0, 6)
                    or column_offset in (0, 6)
                    or (2 <= row_offset <= 4 and 2 <= column_offset <= 4)
                )
                draw(row, column, dark)

    # Timing patterns.
    for index in range(size):
        if not fixed[6][index]:
            draw(6, index, index % 2 == 0)
        if not fixed[index][6]:
            draw(index, 6, index % 2 == 0)

    # Alignment patterns, skipping only the three that sit on a finder.
    positions = _ALIGNMENT.get(version, ())
    last = len(positions) - 1
    for row_index, row in enumerate(positions):
        for column_index, column in enumerate(positions):
            if (row_index, column_index) in {(0, 0), (0, last), (last, 0)}:
                continue
            for row_offset in range(-2, 3):
                for column_offset in range(-2, 3):
                    draw(
                        row + row_offset,
                        column + column_offset,
                        max(abs(row_offset), abs(column_offset)) != 1,
                    )

    # Reserve the format areas and the always-dark module.
    for index in range(9):
        if not fixed[index][8]:
            draw(index, 8, False)
        if not fixed[8][index]:
            draw(8, index, False)
    for index in range(8):
        draw(8, size - 1 - index, False)
        draw(size - 1 - index, 8, False)
    draw(size - 8, 8, True)

    if version >= 7:
        bits = _version_bits(version)
        for index in range(18):
            dark = (bits >> index) & 1 != 0
            near = size - 11 + index % 3
            far = index // 3
            draw(far, near, dark)
            draw(near, far, dark)
    return modules, fixed


def _build(version: int, codewords: bytearray, mask: int) -> list[list[bool]]:
    size = 17 + 4 * version
    modules, fixed = _layout(version)

    # Data, two columns at a time, zig-zagging upwards then downwards.
    total = len(codewords) * 8
    taken = 0
    right = size - 1
    while right >= 1:
        if right == 6:
            right = 5
        upward = ((right + 1) & 2) == 0
        for step in range(size):
            row = size - 1 - step if upward else step
            for column in (right, right - 1):
                if fixed[row][column] or taken >= total:
                    continue
                byte = codewords[taken >> 3]
                dark = (byte >> (7 - (taken & 7))) & 1 != 0
                if _mask_bit(mask, row, column):
                    dark = not dark
                modules[row][column] = dark
                taken += 1
        right -= 2

    # Format information, one copy beside each finder pattern.
    bits = _format_bits(mask)
    for index in range(6):
        modules[index][8] = (bits >> index) & 1 != 0
    modules[7][8] = (bits >> 6) & 1 != 0
    modules[8][8] = (bits >> 7) & 1 != 0
    modules[8][7] = (bits >> 8) & 1 != 0
    for index in range(9, 15):
        modules[8][14 - index] = (bits >> index) & 1 != 0
    for index in range(8):
        modules[8][size - 1 - index] = (bits >> index) & 1 != 0
    for index in range(8, 15):
        modules[size - 15 + index][8] = (bits >> index) & 1 != 0
    modules[size - 8][8] = True
    return modules


def _balance_penalty(dark: int, total: int) -> int:
    """Rule 4: every 5% the dark share strays from half costs ten points."""
    return abs(dark * 20 - total * 10) // total * 10


def _penalty(modules: list[list[bool]]) -> int:
    size = len(modules)
    lines = [list(row) for row in modules]
    lines += [list(column) for column in zip(*modules)]

    score = 0
    for line in lines:
        previous = None
        run = 0
        for module in line:
            if module == previous:
                run += 1
            else:
                previous = module
                run = 1
            if run == 5:
                score += 3
            elif run > 5:
                score += 1

    for row in range(size - 1):
        for column in range(size - 1):
            first = modules[row][column]
            if (
                first == modules[row][column + 1]
                and first == modules[row + 1][column]
                and first == modules[row + 1][column + 1]
            ):
                score += 3

    finder_like = [True, False, True, True, True, False, True]
    for line in lines:
        for start in range(len(line) - 6):
            window = line[start : start + 7]
            if window != finder_like:
                continue
            before = line[max(0, start - 4) : start]
            after = line[start + 7 : start + 11]
            if len(before) == 4 and not any(before):
                score += 40
            elif len(after) == 4 and not any(after):
                score += 40

    dark = sum(1 for row in modules for module in row)
    return score + _balance_penalty(dark, size * size)


def encode(text: str) -> list[list[bool]]:
    """Encode `text` as a QR Code matrix, choosing the smallest version."""
    payload = text.encode("utf-8")
    version = _payload_version(len(payload))
    codewords = _interleave(_codewords(payload, version), version)

    best: list[list[bool]] | None = None
    best_score = 0
    for mask in range(8):
        candidate = _build(version, codewords, mask)
        score = _penalty(candidate)
        if best is None or score < best_score:
            best, best_score = candidate, score
    assert best is not None
    return best
