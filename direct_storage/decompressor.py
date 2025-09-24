from __future__ import annotations

import io
import struct
from typing import BinaryIO

try:
    import importlib
    _lz4_mod = importlib.import_module("lz4.block")
    lz4b = _lz4_mod
except Exception as e:
    lz4b = None
    _lz4_import_err = e


def _read_exact(s: BinaryIO, n: int) -> bytes:
    b = s.read(n)
    if b is None or len(b) != n:
        raise EOFError(f"expected {n} bytes, got {len(b) if b is not None else 0}")
    return b


def _read_s32_le(s: BinaryIO) -> int:
    return struct.unpack("<i", _read_exact(s, 4))[0]


def _read_s64_le(s: BinaryIO) -> int:
    return struct.unpack("<q", _read_exact(s, 8))[0]


def _read_u8(s: BinaryIO) -> int:
    return _read_exact(s, 1)[0]


class Decompressor:
    @staticmethod
    def Decompress(compressedStream: BinaryIO) -> io.BytesIO:
        """
        Decompress a DSAR-style container composed of blocks that may be raw or LZ4-compressed.

        Layout (after initial header skips):
          - For i in [0, count):
              int64  decompressed_offset   (ignored)
              int64  compressed_offset     (seek target for the block data)
              int32  sizeDec               (uncompressed size)
              int32  sizeCom               (compressed size; 0 => padding)
              byte   compType              (0 = stored/raw, else LZ4)
              7 bytes reserved/padding

        Returns a BytesIO (HugeMemoryStream equivalent) containing the concatenated output.
        """
        fs = compressedStream
        fs.seek(0, io.SEEK_SET)

        wt = io.BytesIO()

        _read_exact(fs, 8)
        count = _read_s32_le(fs)
        _read_exact(fs, 20)

        for _ in range(count):
            _ = _read_s64_le(fs)
            offsetCom = _read_s64_le(fs)
            sizeDec = _read_s32_le(fs)
            sizeCom = _read_s32_le(fs)
            compType = _read_u8(fs)
            _read_exact(fs, 7)

            if sizeCom == 0:
                wt.write(bytes(sizeDec))
                continue

            back_pos = fs.tell()
            fs.seek(offsetCom, io.SEEK_SET)
            buffer = _read_exact(fs, sizeCom)

            if compType == 0:
                target = buffer
            else:
                if lz4b is None:
                    raise RuntimeError(
                        f"lz4 not available for decompression: {_lz4_import_err}"
                    )
                target = lz4b.decompress(buffer, uncompressed_size=sizeDec)

            fs.seek(back_pos, io.SEEK_SET)
            wt.write(target)

        wt.seek(0, io.SEEK_SET)
        return wt


def Decompress(compressedStream: BinaryIO) -> io.BytesIO:
    return Decompressor.Decompress(compressedStream)


__all__ = ["Decompressor", "Decompress"]
