# Compression\Zlib.cs -> zlib_wrapper.py

from __future__ import annotations

import zlib
from typing import Union


BytesLike = Union[bytes, bytearray, memoryview]


def decompress(data: BytesLike, decompressed_size: int) -> bytes:
    """
    Decompress zlib-wrapped DEFLATE data.

    Matches C# semantics:
      - On success: return the decompressed bytes (size is *not* enforced).
      - On any error: return a zero-filled bytes object of length `decompressed_size`.

    Equivalent to the C#:
        using (var z = new InflaterInputStream(compressedStream)) { z.CopyTo(outStream); }
        catch { return new byte[decompressedSize]; }
    """
    try:
        # Stream-style inflate to handle large inputs without one giant allocation.
        # SharpZipLib's InflaterInputStream expects a zlib header (RFC 1950), which
        # matches Python's default wbits (MAX_WBITS).
        obj = zlib.decompressobj(wbits=zlib.MAX_WBITS)

        out_parts = []
        mv = memoryview(data)
        chunk = 64 * 1024
        for i in range(0, len(mv), chunk):
            out_parts.append(obj.decompress(mv[i : i + chunk]))

        out_parts.append(obj.flush())
        return b"".join(out_parts)

    except Exception:
        # Mirror the C# catch-all: return zeroed buffer of the requested size.
        # (Will raise ValueError if decompressed_size < 0, just like C# would when
        # allocating an array with a negative length.)
        return bytes(decompressed_size)


# C#-style alias for parity
Decompress = decompress

__all__ = ["decompress", "Decompress"]
