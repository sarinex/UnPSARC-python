from __future__ import annotations

import io
import struct
from typing import Optional, BinaryIO


def _read_exact(stream: BinaryIO, n: int) -> bytes:
    b = stream.read(n)
    if b is None or len(b) != n:
        raise EOFError(f"expected {n} bytes, got {len(b) if b is not None else 0}")
    return b


def _read_s32_be(stream: BinaryIO) -> int:
    return struct.unpack(">i", _read_exact(stream, 4))[0]


def _read_u32_be(stream: BinaryIO) -> int:
    return struct.unpack(">I", _read_exact(stream, 4))[0]


class TEntry:
    def __init__(self, index: int) -> None:
        self.index: int = index
        self.HashNames: bytes = b""
        self.ZSizeIndex: int = 0
        self.UncompressedSize: int = 0
        self.Offset: int = 0
        self.OverwriteBuffer: bytes = b""

    def Read(self, Reader: BinaryIO) -> None:
        """
        Mirrors the C# Read(Stream) exactly:
          - HashNames: 16 bytes
          - ZSizeIndex: big-endian int32 (signed)
          - UncompressedSize: (ReadByte << 32) | ReadValueU32(Endian.Big)  -> 40-bit
          - Offset:           (ReadByte << 32) | ReadValueU32(Endian.Big)  -> 40-bit
        """
        self.HashNames = _read_exact(Reader, 0x10)
        self.ZSizeIndex = _read_s32_be(Reader)

        hi = _read_exact(Reader, 1)[0]
        lo = _read_u32_be(Reader)
        self.UncompressedSize = (hi << 32) | lo

        hi = _read_exact(Reader, 1)[0]
        lo = _read_u32_be(Reader)
        self.Offset = (hi << 32) | lo


__all__ = ["TEntry"]
