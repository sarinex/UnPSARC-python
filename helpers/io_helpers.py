from __future__ import annotations

import io
import os
import struct
import hashlib
from typing import Optional


def _read_exact(s: io.BufferedIOBase, n: int) -> bytes:
    b = s.read(n)
    if b is None or len(b) != n:
        raise EOFError(f"expected {n} bytes, got {len(b) if b is not None else 0}")
    return b


def _bitconverter_hex(bs: bytes) -> str:
    # C# BitConverter.ToString => "AB-CD-EF" uppercase with dashes
    return "-".join(f"{b:02X}" for b in bs)


class IOHelper:
    @staticmethod
    def ReadAtOffset(s: io.BufferedIOBase, Offset: int, Size: int,
                     ZSize: Optional[int] = None, CompressionType: Optional[str] = None) -> bytes:
        """
        Overload 1 (no compression):
            ReadAtOffset(s, Offset, Size) -> bytes

        Overload 2 (maybe-compressed block):
            ReadAtOffset(s, Offset, size, ZSize, CompressionType) -> bytes
              - Detects by 16-bit LE 'magic':
                  oodle: 0x068C (bytes: 8C 06)
                  zlib : 0xDA78 (bytes: 78 DA)
              - Falls back to raw block if decompression fails/returns empty.
        """
        pos = s.tell()
        try:
            s.seek(Offset, io.SEEK_SET)

            # Simple read (no compression parameters supplied)
            if ZSize is None or CompressionType is None:
                data = _read_exact(s, int(Size))
                return data

            # With compression parameters:
            magic = struct.unpack("<H", _read_exact(s, 2))[0]  # little-endian
            s.seek(Offset, io.SEEK_SET)
            block = _read_exact(s, int(ZSize))

            out = b""

            ctype = (CompressionType or "").lower()
            # oodle (magic 0x068C)
            if ctype == "oodl" and magic == 0x068C:
                try:
                    # our ctypes wrapper module in the project
                    from compression import oodle  # type: ignore
                    from compression.oodle import (
                        OodleLZ_FuzzSafe,
                        OodleLZ_CheckCRC,
                        OodleLZ_Verbosity,
                        OodleLZ_Decode_ThreadPhase,
                    )
                    out = oodle.decompress(
                        block,
                        int(Size),
                        OodleLZ_FuzzSafe.No,
                        OodleLZ_CheckCRC.No,
                        OodleLZ_Verbosity.None_,
                        OodleLZ_Decode_ThreadPhase.Unthreaded,
                    )
                except Exception:
                    out = b""

            # zlib (magic 0xDA78)
            if not out and ctype == "zlib" and magic == 0xDA78:
                try:
                    # Use the project's zlib_wrapper module (renamed to avoid stdlib shadowing)
                    from compression import zlib_wrapper
                    # our wrapper exposes both decompress and Decompress
                    if hasattr(zlib_wrapper, "Decompress"):
                        out = zlib_wrapper.Decompress(block, int(Size))  # type: ignore[attr-defined]
                    else:
                        out = zlib_wrapper.decompress(block, int(Size))  # type: ignore[attr-defined]
                except Exception:
                    out = b""

            return out if out else block
        finally:
            s.seek(pos, io.SEEK_SET)

    @staticmethod
    def ToByteArray(a: io.BufferedIOBase) -> bytes:
        """
        Copy the entire stream to bytes, starting from position 0.
        (Matches C#: sets Position=0 and copies; does NOT restore original position.)
        """
        a.seek(0, io.SEEK_SET)
        return a.read()

    @staticmethod
    def GetMD5(input: str) -> bytes:
        """
        MD5 over ASCII bytes with replacement for non-ASCII (C# Encoding.ASCII behavior).
        """
        data = input.encode("ascii", "replace")
        return hashlib.md5(data).digest()

    @staticmethod
    def GetMD5String(input: str) -> str:
        return _bitconverter_hex(IOHelper.GetMD5(input))

    @staticmethod
    def CheckFolderExists(filename: str, basefolder: str) -> None:
        """
        Ensure parent directory exists.
        Windows: emulate prefixing with \\?\\ like the C# implementation.
        Non-Windows: standard path combine.
        """
        combined = os.path.join(basefolder, filename)
        # Use absolute path to be compatible with Windows long-path prefix
        combined = os.path.abspath(combined)
        if os.name == "nt":
            # Mimic @"\\?\" + Path.Combine(...)
            path_for_dir = "\\\\?\\" + combined
        else:
            path_for_dir = combined

        dirpath = os.path.dirname(path_for_dir)
        if dirpath and not os.path.exists(dirpath):
            os.makedirs(dirpath, exist_ok=True)


# Optional snake_case aliases (if you prefer Python naming in your codebase)
def read_at_offset(s: io.BufferedIOBase, offset: int, size: int,
                   zsize: Optional[int] = None, compression_type: Optional[str] = None) -> bytes:
    return IOHelper.ReadAtOffset(s, offset, size, zsize, compression_type)


def to_byte_array(a: io.BufferedIOBase) -> bytes:
    return IOHelper.ToByteArray(a)


def get_md5(input: str) -> bytes:
    return IOHelper.GetMD5(input)


def get_md5_string(input: str) -> str:
    return IOHelper.GetMD5String(input)


def check_folder_exists(filename: str, basefolder: str) -> None:
    IOHelper.CheckFolderExists(filename, basefolder)
