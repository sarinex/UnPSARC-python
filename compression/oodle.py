# Requires oo2core_9_win64.dll to be present (64-bit).

from __future__ import annotations

import os
import ctypes
import ctypes.util
from enum import IntEnum, IntFlag


# ----- Enums (values mirror the C# definitions) -----

class OodleLZ_Verbosity(IntEnum):
    None_ = 0  # 'None' is a keyword in Python; use None_ but keep attribute alias below
    Max = 3

# Provide alias to keep external name parity with the C# enum member "None"
setattr(OodleLZ_Verbosity, "None", OodleLZ_Verbosity.None_)


class OodleLZ_FuzzSafe(IntEnum):
    No = 0
    Yes = 1


class OodleLZ_Decode_ThreadPhase(IntFlag):
    ThreadPhase1 = 0x1
    ThreadPhase2 = 0x2
    Unthreaded = ThreadPhase1 | ThreadPhase2


class OodleLZ_CheckCRC(IntEnum):
    No = 0
    Yes = 1


class OodleLZ_OodleCompressionLevel(IntEnum):
    HyperFast4 = -4
    HyperFast3 = -3
    HyperFast2 = -2
    HyperFast1 = -1
    None_ = 0
    SuperFast = 1
    VeryFast = 2
    Fast = 3
    Normal = 4
    Optimal1 = 5
    Optimal2 = 6
    Optimal3 = 7
    Optimal4 = 8
    Optimal5 = 9
    Min = HyperFast4
    Max = Optimal5

# Alias for parity with C#
setattr(OodleLZ_OodleCompressionLevel, "None", OodleLZ_OodleCompressionLevel.None_)


class OodleLZ_OodleFormat(IntEnum):
    Invalid = -1
    LZH = 0
    LZHLW = 1
    LZNIB = 2
    None_ = 3
    LZB16 = 4
    LZBLW = 5
    LZA = 6
    LZNA = 7
    Kraken = 8
    Mermaid = 9
    BitKnit = 10
    Selkie = 11
    Hydra = 12
    Leviathan = 13

# Alias for parity with C#
setattr(OodleLZ_OodleFormat, "None", OodleLZ_OodleFormat.None_)


# ----- DLL loading -----

def _load_oodle(lib_path: str | None = None) -> ctypes.CDLL:
    """
    Try to load oo2core_9_win64.dll (64-bit). You can override path via:
      - lib_path arg
      - env var OODLE_DLL or OODLE_LIBRARY
    """
    candidates = [
        lib_path,
        os.environ.get("OODLE_DLL"),
        os.environ.get("OODLE_LIBRARY"),
        "oo2core_9_win64.dll",
    ]
    tried: list[str] = []
    for cand in candidates:
        if not cand:
            continue
        try:
            return ctypes.WinDLL(cand) if os.name == "nt" else ctypes.CDLL(cand)
        except OSError as e:
            tried.append(f"{cand}: {e}")

    name = ctypes.util.find_library("oo2core_9_win64") or ctypes.util.find_library("oo2core_9")
    if name:
        try:
            return ctypes.WinDLL(name) if os.name == "nt" else ctypes.CDLL(name)
        except OSError as e:
            tried.append(f"{name}: {e}")

    msg = "Could not load 'oo2core_9_win64.dll'. Ensure it is present and 64-bit."
    if tried:
        msg += "\nTried:\n  - " + "\n  - ".join(tried)
    raise ImportError(msg)


_oodle = _load_oodle()

# Prototype: long OodleLZ_Decompress(
#   byte* src, long srcSize, byte* dst, long dstSize,
#   OodleLZ_FuzzSafe, OodleLZ_CheckCRC, OodleLZ_Verbosity,
#   long context, long e, long callback, long callback_ctx,
#   long scratch, long scratch_size, OodleLZ_Decode_ThreadPhase)
_OodleLZ_Decompress = _oodle.OodleLZ_Decompress
_OodleLZ_Decompress.restype = ctypes.c_int64
_OodleLZ_Decompress.argtypes = [
    ctypes.c_void_p,            # src
    ctypes.c_int64,             # srcSize
    ctypes.c_void_p,            # dst
    ctypes.c_int64,             # dstSize
    ctypes.c_int,               # fuzz
    ctypes.c_int,               # crc
    ctypes.c_int,               # verbosity
    ctypes.c_int64,             # context
    ctypes.c_int64,             # e
    ctypes.c_int64,             # callback
    ctypes.c_int64,             # callback_ctx
    ctypes.c_int64,             # scratch
    ctypes.c_int64,             # scratch_size
    ctypes.c_int,               # thread_phase
]


# ----- Public API -----

def decompress(
    buffer: bytes | bytearray | memoryview,
    uncompressed_size: int,
    fuzz: OodleLZ_FuzzSafe = OodleLZ_FuzzSafe.No,
    crc: OodleLZ_CheckCRC = OodleLZ_CheckCRC.No,
    verbosity: OodleLZ_Verbosity = OodleLZ_Verbosity.None_,
    thread_phase: OodleLZ_Decode_ThreadPhase = OodleLZ_Decode_ThreadPhase.Unthreaded,
) -> bytes:
    """
    Decompresses OodleLZ-compressed data. Mirrors the C# wrapper's behavior:
      - Returns exact-size output if count == uncompressed_size
      - Returns truncated output if 0 <= count < uncompressed_size
      - Raises on error (negative or > uncompressed_size)

    Args:
        buffer: compressed bytes
        uncompressed_size: expected uncompressed byte size
        fuzz, crc, verbosity, thread_phase: same semantics as in C#

    Returns:
        bytes
    """
    if uncompressed_size < 0:
        raise ValueError("uncompressed_size must be non-negative")

    # Prepare input buffer
    if isinstance(buffer, (bytearray, memoryview)):
        src_bytes = bytes(buffer)
    else:
        src_bytes = buffer
    src_len = len(src_bytes)

    # Create C arrays
    src_arr = (ctypes.c_uint8 * src_len).from_buffer_copy(src_bytes)
    dst_arr = (ctypes.c_uint8 * uncompressed_size)()

    # Pointers as void*
    src_ptr = ctypes.c_void_p(ctypes.addressof(src_arr))
    dst_ptr = ctypes.c_void_p(ctypes.addressof(dst_arr))

    # Call Oodle
    count = _OodleLZ_Decompress(
        src_ptr, ctypes.c_int64(src_len),
        dst_ptr, ctypes.c_int64(uncompressed_size),
        int(fuzz), int(crc), int(verbosity),
        ctypes.c_int64(0), ctypes.c_int64(0), ctypes.c_int64(0), ctypes.c_int64(0),
        ctypes.c_int64(0), ctypes.c_int64(0),
        int(thread_phase),
    )

    # Interpret result like the C# code
    if count == uncompressed_size:
        return bytes(bytearray(dst_arr))
    if 0 <= count < uncompressed_size:
        return bytes(bytearray(dst_arr)[: int(count)])

    # Negative or implausibly large -> error
    raise RuntimeError("There was an error while decompressing (returned count: %r)" % (int(count),))


# C#-style name for convenience/parity
Decompress = decompress


__all__ = [
    "decompress", "Decompress",
    "OodleLZ_Verbosity",
    "OodleLZ_FuzzSafe",
    "OodleLZ_Decode_ThreadPhase",
    "OodleLZ_CheckCRC",
    "OodleLZ_OodleCompressionLevel",
    "OodleLZ_OodleFormat",
]
