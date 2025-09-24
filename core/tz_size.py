from __future__ import annotations

import io
import struct
from typing import BinaryIO


def _read_exact(stream: BinaryIO, n: int) -> bytes:
    data = stream.read(n)
    if data is None or len(data) != n:
        raise EOFError(f"expected {n} bytes, got {len(data) if data is not None else 0}")
    return data


def _read_u16_be(stream: BinaryIO) -> int:
    return struct.unpack(">H", _read_exact(stream, 2))[0]


class TZSize:
    def __init__(self, index: int) -> None:
        self.index: int = index
        self.ZSize: int = 0

    def Read(self, Reader: BinaryIO) -> None:
        """
        Mirrors the C# Read(Stream):
          - ZSize: big-endian uint16
        """
        self.ZSize = _read_u16_be(Reader)


__all__ = ["TZSize"]
