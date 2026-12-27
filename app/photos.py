"""Receive only RGB pixels. Rebuild a small PNG without metadata or external links."""

import base64
import struct
import zlib


def chunk(kind, data):
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data))
    )


def thumbnail(encoded):
    try:
        rgb = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError("Invalid product photo.") from None
    if len(rgb) != 128 * 128 * 3:
        raise ValueError("Choose another product photo.")
    rows = b"".join(b"\0" + rgb[i : i + 384] for i in range(0, len(rgb), 384))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">2I5B", 128, 128, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )
