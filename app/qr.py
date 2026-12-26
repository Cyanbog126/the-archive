"""A QR code for a short text, as the path of an SVG picture. ISO/IEC 18004 with bytes, error correction level M and the versions 1 to 6 only."""
import re
from collections.abc import Iterator

Grid = list[list[bool | None]]  # None: free for the text

SIZES = {1: (1, 16, 10), 2: (1, 28, 16), 3: (1, 44, 26), 4: (2, 32, 18), 5: (2, 43, 24), 6: (4, 27, 16)}  # version -> blocks, bytes of text and of correction in each
MASKS = (lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3, lambda r, c: (r // 2 + c // 3) % 2,
         lambda r, c: r * c % 2 + r * c % 3, lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2)  # 0: turned over
FIELD, FORMAT, FORMAT_MASK = 0x11D, 0x537, 0x5412  # numbers of the standard
HEAD_BITS = 12  # what stands before the text: its kind and its length


def _times(a: int, b: int) -> int:
    """In the field of 256 elements."""
    out = 0
    while b:
        out ^= a if b & 1 else 0
        a = a << 1 ^ (FIELD if a & 0x80 else 0)
        b >>= 1
    return out


def _correction(data: bytes, count: int) -> bytes:
    """Reed-Solomon: what lets a reader repair spots it cannot see."""
    factors, root = [1], 1
    for _ in range(count):
        factors = [a ^ _times(b, root) for a, b in zip([*factors, 0], [0, *factors], strict=True)]
        root = _times(root, 2)
    rest = [*data, *[0] * count]
    for i in range(len(data)):
        lead = rest[i]
        for j, factor in enumerate(factors):
            rest[i + j] ^= _times(factor, lead)
    return bytes(rest[len(data):])


def _words(text: bytes, version: int) -> bytes:
    """The text with its correction, the blocks mixed so that a spot hurts each of them a little."""
    blocks, size, count = SIZES[version]
    bits = f"0100{len(text):08b}" + "".join(f"{b:08b}" for b in text) + "0000"
    data = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    data += (b"\xec\x11" * blocks * size)[:blocks * size - len(data)]
    parts = [data[i * size:(i + 1) * size] for i in range(blocks)]
    return bytes(b for group in (parts, [_correction(p, count) for p in parts]) for column in zip(*group, strict=True) for b in column)


def _frame(version: int) -> Grid:
    """Everything that is the same for every text: the corners, the lines between them, and the place of the format."""
    n = 17 + 4 * version
    grid: Grid = [[None] * n for _ in range(n)]
    for i in range(n):
        grid[6][i] = grid[i][6] = i % 2 == 0
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):
        for r in range(max(top - 1, 0), min(top + 8, n)):
            for c in range(max(left - 1, 0), min(left + 8, n)):
                grid[r][c] = max(abs(r - top - 3), abs(c - left - 3)) not in (2, 4)
    if version > 1:
        for r in range(n - 9, n - 4):
            for c in range(n - 9, n - 4):
                grid[r][c] = max(abs(r - n + 7), abs(c - n + 7)) != 1
    _put_format(grid, 0)
    return grid


def _put_format(grid: Grid, mask: int) -> None:
    n, rest = len(grid), mask
    for _ in range(10):
        rest = rest << 1 ^ (FORMAT if rest & 0x200 else 0)
    value = (mask << 10 | rest) ^ FORMAT_MASK
    bits = [bool(value >> i & 1) for i in range(15)]
    first = [(r, 8) for r in (0, 1, 2, 3, 4, 5, 7, 8)] + [(8, c) for c in (7, 5, 4, 3, 2, 1, 0)]
    second = [(8, n - 1 - i) for i in range(8)] + [(n - 7 + i, 8) for i in range(7)]
    for places in (first, second):
        for (r, c), bit in zip(places, bits, strict=True):
            grid[r][c] = bit
    grid[n - 8][8] = True


def _free(grid: Grid) -> Iterator[tuple[int, int]]:
    """The free places in the order of the text: up and down in strips of two, from the right, around the line in column 6."""
    n = len(grid)
    for strip, right in enumerate([*range(n - 1, 6, -2), 5, 3, 1]):
        for r in range(n) if strip % 2 else range(n - 1, -1, -1):
            for c in (right, right - 1):
                if grid[r][c] is None:
                    yield r, c


def _trouble(rows: list[str]) -> int:
    """How hard a picture is to read: long runs, squares, what looks like a corner, too much of one colour."""
    lines = rows + ["".join(column) for column in zip(*rows, strict=True)]
    runs = sum(len(m[0]) - 2 for line in lines for m in re.finditer("0{5,}|1{5,}", line))
    corners = sum(len(re.findall("(?=10111010000|00001011101)", line)) for line in lines)
    squares = sum(a[i:i + 2] == b[i:i + 2] and a[i] == a[i + 1] for a, b in zip(rows, rows[1:], strict=False) for i in range(len(a) - 1))
    dark = 100 * sum(row.count("1") for row in rows) / len(rows) ** 2
    return runs + 40 * corners + 3 * squares + 10 * int(abs(dark - 50) / 5)


def rows(text: str) -> list[str]:
    """The picture, a line of "0" (light) and "1" (dark) for each row. ValueError when the text is too long."""
    data = text.encode()
    version = next((v for v, (blocks, size, _) in SIZES.items() if 8 * len(data) + HEAD_BITS <= 8 * blocks * size), 0)
    if not version:
        raise ValueError(f"too long for a small QR code: {len(data)} bytes")
    frame = _frame(version)
    bits = "".join(f"{b:08b}" for b in _words(data, version))
    places = list(_free(frame))
    tries = []
    for mask, stays in enumerate(MASKS):
        grid = [row[:] for row in frame]
        _put_format(grid, mask)
        for (r, c), bit in zip(places, bits.ljust(len(places), "0"), strict=True):
            grid[r][c] = (bit == "1") != (stays(r, c) == 0)
        tries.append(["".join("1" if dark else "0" for dark in row) for row in grid])
    return min(tries, key=_trouble)


def svg(text: str) -> dict:
    """{"size": modules on a side, "path": the dark ones as the d of an SVG path}. The page adds the light border of four modules."""
    picture = rows(text)
    return {"size": len(picture), "path": "".join(f"M{m.start()} {r}h{len(m[0])}v1h-{len(m[0])}z" for r, row in enumerate(picture) for m in re.finditer("1+", row))}
