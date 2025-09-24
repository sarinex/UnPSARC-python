from __future__ import annotations

import io
import sys
import struct
import hashlib
from typing import Dict, List, Optional, Any, BinaryIO, cast

# Prefer concrete project modules first to mirror C# structure
from core.t_entry import TEntry  # type: ignore
from core.tz_size import TZSize  # type: ignore
from helpers.huge_memory_streams import HugeMemoryStream  # type: ignore


# ---- helpers to mirror Gibbed.IO big-endian reads & fixed strings ----

def _read_exact(stream: BinaryIO, n: int) -> bytes:
    data = stream.read(n)
    if data is None or len(data) != n:
        raise EOFError(f"expected {n} bytes, got {len(data) if data is not None else 0}")
    return data


def _read_str(stream: BinaryIO, n: int) -> str:
    return _read_exact(stream, n).decode("ascii", errors="strict")


def _read_u16_be(stream: BinaryIO) -> int:
    return struct.unpack(">H", _read_exact(stream, 2))[0]


def _read_s32_be(stream: BinaryIO) -> int:
    return struct.unpack(">i", _read_exact(stream, 4))[0]


def _bitconverter_hex(md5_bytes: bytes) -> str:
    # C# BitConverter.ToString => uppercase hex with '-' between bytes, e.g., "AB-CD-EF"
    return "-".join(f"{b:02X}" for b in md5_bytes)


def _md5_key_from_text(text: str) -> str:
    return _bitconverter_hex(hashlib.md5(text.encode("utf-8")).digest())


def _stream_to_bytes(s: Any) -> bytes:
    # Try C#-style HugeMemoryStream API first
    to_byte_array = getattr(s, "ToByteArray", None)
    if callable(to_byte_array):
        return cast(bytes, to_byte_array())

    # Then Python BytesIO-like API
    getvalue = getattr(s, "getvalue", None)
    if callable(getvalue):
        return cast(bytes, getvalue())

    # Fallback: read whole stream (preserve pos)
    pos = s.tell() if hasattr(s, "tell") else None
    try:
        if hasattr(s, "seek"):
            s.seek(0)
        data = s.read()
        return cast(bytes, data)
    finally:
        if pos is not None and hasattr(s, "seek"):
            s.seek(pos)


def _try_directstorage_decompress(reader: BinaryIO) -> BinaryIO:
    # Prefer the project's module: direct_storage.decompressor
    try:
        from direct_storage.decompressor import Decompressor as _DSD  # type: ignore
        return _DSD.Decompress(cast(BinaryIO, reader))
    except Exception:
        pass
    # Fallbacks for external modules (unlikely in this project)
    try:
        import DirectStorage  # type: ignore
        if hasattr(DirectStorage, "Decompressor"):
            return DirectStorage.Decompressor.Decompress(cast(BinaryIO, reader))  # type: ignore[attr-defined]
        if hasattr(DirectStorage, "Decompress"):
            return DirectStorage.Decompress(cast(BinaryIO, reader))  # type: ignore[attr-defined]
    except Exception:
        pass
    raise RuntimeError(
        "Archive is DSAR-compressed but no DirectStorage decompressor is available."
    )


def _oodle_exists() -> bool:
    # Check for the project wrapper first
    try:
        from compression import oodle  # noqa: F401
        return True
    except Exception:
        pass
    # Fallback: top-level module via importlib (avoid static analyzer error)
    try:
        import importlib
        importlib.import_module("oodle")
        return True
    except Exception:
        return False


# ---- main class ----

class PSARC:
    def __init__(self, reader: BinaryIO, writer: Optional[BinaryIO] = None) -> None:
        self.ArchiveMagic: str = ""
        self.MajorVersion: int = 0
        self.MinorVersion: int = 0
        self.CompressionType: str = ""
        self.StartOFDatas: int = 0
        self.SizeOfEntry: int = 0
        self.FilesCount: int = 0
        self.ZSizeCount: int = 0
        self.BlockSize: int = 0
        self.Zero: int = 0
        self.Entries: List[Any] = []
        self.ZSizes: List[Any] = []
        self.FileNames: Dict[str, str] = {}

        self.Reader: BinaryIO = reader
        self.Writer: Optional[BinaryIO] = writer

    # Mirror the C# Read() method
    def Read(self) -> None:
        reader: BinaryIO = self.Reader
        reader.seek(0, io.SEEK_SET)

        self.ArchiveMagic = _read_str(reader, 4)
        if self.ArchiveMagic == "DSAR":
            print("Archive is Compressed (DSAR), trying to Decompress...")
            self.Reader = reader = _try_directstorage_decompress(reader)
            reader.seek(0, io.SEEK_SET)
            self.ArchiveMagic = _read_str(reader, 4)

        if self.ArchiveMagic != "PSAR":
            raise Exception(f"Not valid PSARC file! Magic:{self.ArchiveMagic}")

        self.MajorVersion = _read_u16_be(reader)
        self.MinorVersion = _read_u16_be(reader)
        self.CompressionType = _read_str(reader, 4)

        if self.CompressionType not in ("oodl", "zlib"):
            raise Exception(f"Unsupported Compression method : {self.CompressionType}")

        if self.CompressionType == "oodl" and not _oodle_exists():
            print("'oo2core_9_win64.dll' does not exist in the current application path!!!")
            print("To fix this, copy the dll from your game directory to the same directory that UnPSARC.exe is stored.")
            print("Press any key to exit")
            try:
                # Block like Console.ReadKey(); for scripts, swallow EOF.
                sys.stdin.read(1)
            except Exception:
                pass
            return  # match C# early return

        self.StartOFDatas = _read_s32_be(reader)
        self.SizeOfEntry = _read_s32_be(reader)
        self.FilesCount = _read_s32_be(reader)
        self.ZSizeCount = (self.StartOFDatas - (self.SizeOfEntry * self.FilesCount) + 32) // 2
        self.BlockSize = _read_s32_be(reader)
        self.Zero = _read_s32_be(reader)

        # Entries
        self.Entries = [None] * self.FilesCount
        for index in range(self.FilesCount):
            # Expect a TEntry(index).Read(reader)
            tentry = _make_tentry(index)
            tentry.Read(reader)  # type: ignore[attr-defined]
            self.Entries[index] = tentry

        # ZSizes
        self.ZSizes = [None] * self.ZSizeCount
        for index in range(self.ZSizeCount):
            tz = _make_tzsize(index)
            tz.Read(reader)  # type: ignore[attr-defined]
            self.ZSizes[index] = tz

        # Archive.TryUnpack(..., out filenamebuffer, Entries[0], ...)
        filenamebuffer = _archive_try_unpack(
            self.Reader,
            self.Entries[0],
            self.ZSizes,
            self.BlockSize,
            self.CompressionType,
        )

        self.FileNames = dict(self._LoadFileNames(_stream_to_bytes(filenamebuffer)))

    # private Dictionary<string, string> LoadFileNames(byte[] file)
    def _LoadFileNames(self, file_bytes: bytes) -> Dict[str, str]:
        text = file_bytes.decode("utf-8", errors="ignore")
        # Split by "\n" and "\0"
        parts: List[str] = []
        start = 0
        for i, ch in enumerate(text):
            if ch == "\n" or ch == "\x00":
                parts.append(text[start:i])
                start = i + 1
        if start <= len(text):
            tail = text[start:]
            if tail:
                parts.append(tail)

        ret: Dict[str, str] = {}
        for name in parts:
            # As in C#: add original, UPPER, lower variants if not present; keys are MD5 hex with dashes.
            key = _md5_key_from_text(name)
            if key not in ret:
                ret[key] = name

            up = name.upper()
            key_up = _md5_key_from_text(up)
            if key_up not in ret:
                ret[key_up] = up  # Issue #20

            low = name.lower()
            key_low = _md5_key_from_text(low)
            if key_low not in ret:
                ret[key_low] = low  # Mostly not needed
        return ret


# ---- dynamic bindings for external types used in C# code ----

def _make_tentry(index: int) -> Any:
    """Instantiate the project's TEntry(index), matching C# structure."""
    try:
        return TEntry(index)
    except Exception:
        pass
    # Fallbacks for alternative packaging
    for mod_name in ("core.t_entry", "UnPSARC", "unpsarc", "entries", "psarc_entries"):
        try:
            mod = __import__(mod_name, fromlist=["TEntry"])
            _T = getattr(mod, "TEntry", None)
            if _T is not None:
                return _T(index)
        except Exception:
            continue
    raise RuntimeError("TEntry class not found. Ensure core.t_entry.TEntry exists.")


def _make_tzsize(index: int) -> Any:
    try:
        return TZSize(index)
    except Exception:
        pass
    for mod_name in ("core.tz_size", "UnPSARC", "unpsarc", "entries", "psarc_entries"):
        try:
            mod = __import__(mod_name, fromlist=["TZSize"])
            _Z = getattr(mod, "TZSize", None)
            if _Z is not None:
                return _Z(index)
        except Exception:
            continue
    raise RuntimeError("TZSize class not found. Ensure core.tz_size.TZSize exists.")


def _archive_try_unpack(reader: BinaryIO, first_entry: Any, zsizes: List[Any], block_size: int, compression: str) -> Any:
    """
    Call Archive.TryUnpack, supporting either:
      - ret = Archive.TryUnpack(reader, first_entry, zsizes, block_size, compression)
      - Archive.TryUnpack(reader, out_stream, first_entry, zsizes, block_size, compression)  # returns None, fills out_stream
    """
    # Try a module-level Archive with TryUnpack
    archive_obj = None
    # Prefer our project's archive module
    try:
        from archive import Archive as _Arch  # type: ignore
        archive_obj = _Arch
    except Exception:
        pass
    if archive_obj is None:
        for mod_name in ("UnPSARC", "unpsarc", "psarc_archive"):
            try:
                mod = __import__(mod_name, fromlist=["Archive"])
                archive_obj = getattr(mod, "Archive", None)
                if archive_obj is not None:
                    break
            except Exception:
                continue
    if archive_obj is None:
        raise RuntimeError("Archive.TryUnpack not found. Ensure archive.Archive exists.")

    TryUnpack = getattr(archive_obj, "TryUnpack", None)
    if TryUnpack is None:
        raise RuntimeError("Archive.TryUnpack not found on Archive object.")

    # Signature 1: returns stream
    try:
        ret = TryUnpack(reader, first_entry, zsizes, block_size, compression)
        if ret is not None:
            return ret
    except TypeError:
        pass

    # Signature 2: accepts an output stream to fill
    try:
        # Try to construct HugeMemoryStream if available; else use BytesIO as a drop-in
        out_stream = _make_huge_memory_stream()
        TryUnpack(reader, out_stream, first_entry, zsizes, block_size, compression)
        return out_stream
    except TypeError as e:  # pragma: no cover
        raise RuntimeError(f"Archive.TryUnpack signature not supported: {e}")


def _make_huge_memory_stream() -> Any:
    # Use the project's implementation directly
    try:
        return HugeMemoryStream()
    except Exception:
        # Fallback: BytesIO with ToByteArray method
        class _CompatBytesIO(io.BytesIO):
            def ToByteArray(self) -> bytes:
                return self.getvalue()
        return _CompatBytesIO()
