"""Vygeneruje ikony doplňku (PNG) bez externích knihoven: modrý čtverec s bílou šipkou."""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

BLUE = (29, 95, 209)
SS = 4  # supersampling pro vyhlazení hran


def _inside(x: float, y: float) -> tuple[bool, bool]:
    """(v pozadí?, v šipce?) pro bod v souřadnicích 0..1."""
    r = 0.22
    cx = min(max(x, r), 1 - r)
    cy = min(max(y, r), 1 - r)
    bg = (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    w = 0.075  # poloviční tloušťka čáry
    shaft = abs(x - 0.5) <= w and 0.18 <= y <= 0.62
    head = (
        y <= 0.66
        and y >= 0.40
        and abs(x - 0.5) <= (0.66 - y)
        and abs(x - 0.5) >= (0.66 - y) - 2.1 * w
    )
    base = 0.24 <= x <= 0.76 and 0.76 <= y <= 0.76 + 2 * w
    return bg, (shaft or head or base)


def render(size: int) -> bytes:
    rows = []
    for py in range(size):
        row = bytearray([0])  # filtr 0
        for px in range(size):
            bgc = fg = 0
            for sy in range(SS):
                for sx in range(SS):
                    x = (px + (sx + 0.5) / SS) / size
                    y = (py + (sy + 0.5) / SS) / size
                    bg, arrow = _inside(x, y)
                    bgc += bg
                    fg += bg and arrow
            n = SS * SS
            alpha = bgc / n
            white = fg / max(bgc, 1)
            rgb = [round(c * (1 - white) + 255 * white) for c in BLUE]
            row += bytes([*rgb, round(alpha * 255)])
        rows.append(bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for s in (16, 32, 48, 128):
        (out / f"icon-{s}.png").write_bytes(render(s))
        print(f"icon-{s}.png")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "extension/icons")
