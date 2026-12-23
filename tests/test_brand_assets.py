"""Validate Home Assistant local brand icon assets."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "custom_components" / "morphy_kettle" / "brand"

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
EXPECTED_ICONS = {
    "icon.png": (256, 256),
    "icon@2x.png": (512, 512),
    "dark_icon.png": (256, 256),
    "dark_icon@2x.png": (512, 512),
}


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _read_rgba_png(path: Path) -> tuple[int, int, bytes]:
    data = path.read_bytes()
    assert data.startswith(PNG_SIGNATURE), f"{path.name} is not a PNG"

    offset = 8
    width = height = bit_depth = color_type = None
    idat = bytearray()
    saw_iend = False

    while offset + 8 <= len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        chunk = data[offset + 8 : offset + 8 + length]
        offset += 12 + length
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, compression, filter_method, interlace = (
                struct.unpack(">IIBBBBB", chunk)
            )
            assert compression == 0
            assert filter_method == 0
            assert interlace == 0
        elif chunk_type == b"IDAT":
            idat.extend(chunk)
        elif chunk_type == b"IEND":
            saw_iend = True
            break

    assert saw_iend, f"{path.name} is missing IEND"
    assert width is not None and height is not None
    assert bit_depth == 8, f"{path.name} must be 8-bit"
    assert color_type == 6, f"{path.name} must be RGBA (color type 6)"

    raw = zlib.decompress(bytes(idat))
    stride = width * 4
    expected = (stride + 1) * height
    assert len(raw) == expected, f"{path.name} has unexpected decompressed size"

    recon = bytearray(height * stride)
    src = 0
    for row in range(height):
        filter_type = raw[src]
        src += 1
        row_start = row * stride
        prev_start = (row - 1) * stride
        for i in range(stride):
            value = raw[src]
            src += 1
            left = recon[row_start + i - 4] if i >= 4 else 0
            up = recon[prev_start + i] if row else 0
            up_left = recon[prev_start + i - 4] if row and i >= 4 else 0
            if filter_type == 0:
                recon[row_start + i] = value
            elif filter_type == 1:
                recon[row_start + i] = (value + left) & 255
            elif filter_type == 2:
                recon[row_start + i] = (value + up) & 255
            elif filter_type == 3:
                recon[row_start + i] = (value + ((left + up) // 2)) & 255
            elif filter_type == 4:
                recon[row_start + i] = (value + _paeth(left, up, up_left)) & 255
            else:
                raise AssertionError(f"{path.name} uses unsupported PNG filter {filter_type}")

    return width, height, bytes(recon)


def test_brand_directory_contains_required_icons() -> None:
    assert BRAND.is_dir()
    present = {path.name for path in BRAND.iterdir() if path.is_file()}
    assert set(EXPECTED_ICONS) <= present


def test_brand_icons_are_rgba_pngs_with_exact_dimensions() -> None:
    for name, (expected_w, expected_h) in EXPECTED_ICONS.items():
        path = BRAND / name
        assert path.is_file(), f"missing {name}"
        width, height, pixels = _read_rgba_png(path)
        assert (width, height) == (expected_w, expected_h)

        alphas = pixels[3::4]
        assert any(alpha == 0 for alpha in alphas), f"{name} has no transparent pixels"
        assert any(alpha == 255 for alpha in alphas), f"{name} has no opaque pixels"
