from __future__ import annotations

import io
from typing import List, Optional


class HugeMemoryStream:
    """
    A paged, seekable, growable in-memory stream.
    Mirrors the original C# behavior closely:
      - PAGE_SIZE = 1,024,000 bytes
      - grows in ALLOC_STEP page slots
      - keeps separate 'allocated' capacity vs logical length
      - validates Position set like the C# property
    """

    PAGE_SIZE = 1_024_000
    ALLOC_STEP = 1024

    # --- .NET-like capability flags (informational) ---
    CanRead = True
    CanSeek = True
    CanWrite = True

    def __init__(self) -> None:
        self._stream_buffers: List[Optional[bytearray]] = []   # pages (bytearray or None)
        self._page_count: int = 0
        self._allocated_bytes: int = 0

        self._position: int = 0
        self._length: int = 0

    # --- properties to mimic C# API ---
    @property
    def Length(self) -> int:
        return self._length

    @property
    def Position(self) -> int:
        return self._position

    @Position.setter
    def Position(self, value: int) -> None:
        if value > self._length:
            raise ValueError("Position > Length")
        if value < 0:
            raise ValueError("Position < 0")
        self._position = value

    # Pythonic equivalents
    def tell(self) -> int:
        return self._position

    # --- internals (mirror C# helpers) ---
    def _get_page_count(self, length: int) -> int:
        page_count = length // self.PAGE_SIZE + 1
        if length % self.PAGE_SIZE == 0:
            page_count -= 1
        return page_count

    def _extend_pages(self) -> None:
        if not self._stream_buffers:
            self._stream_buffers = [None] * self.ALLOC_STEP
        else:
            self._stream_buffers.extend([None] * self.ALLOC_STEP)
        self._page_count = len(self._stream_buffers)

    def _alloc_space_if_needed(self, value: int) -> None:
        if value < 0:
            raise ValueError("AllocSpaceIfNeeded < 0")
        if value == 0:
            return

        current_page_count = self._get_page_count(self._allocated_bytes)
        needed_page_count = self._get_page_count(value)

        while current_page_count < needed_page_count:
            if current_page_count == self._page_count:
                self._extend_pages()
            self._stream_buffers[current_page_count] = bytearray(self.PAGE_SIZE)
            current_page_count += 1

        self._allocated_bytes = current_page_count * self.PAGE_SIZE

        # Like C#: ensure length is at least current value; clamp position if needed
        value = max(value, self._length)
        self._length = value
        if self._position > self._length:
            self._position = self._length

    # --- stream API ---
    def flush(self) -> None:  # no-op
        return

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            new_pos = offset
        elif whence == io.SEEK_CUR:
            new_pos = self._position + offset
        elif whence == io.SEEK_END:
            new_pos = self._length - offset
        else:
            raise ValueError("Invalid whence")

        # mirror C# Position setter checks
        self.Position = new_pos
        return self._position

    def set_length(self, value: int) -> None:
        """Pythonic alias."""
        self.SetLength(value)

    def SetLength(self, value: int) -> None:
        if value < 0:
            raise ValueError("SetLength < 0")

        if value == 0:
            self._stream_buffers = []
            self._allocated_bytes = 0
            self._position = 0
            self._length = 0
            self._page_count = 0
            return

        current_page_count = self._get_page_count(self._allocated_bytes)
        needed_page_count = self._get_page_count(value)

        # free unused pages if shrinking
        while current_page_count > needed_page_count:
            current_page_count -= 1
            self._stream_buffers[current_page_count] = None

        self._alloc_space_if_needed(value)

        self._length = value
        if self._position > self._length:
            self._position = self._length

    # Write bytes (Python: returns number of bytes written)
    def write(self, data: bytes | bytearray | memoryview) -> int:
        mv = memoryview(data)
        count = len(mv)

        current_page = self._position // self.PAGE_SIZE
        current_offset = self._position % self.PAGE_SIZE
        current_length = self.PAGE_SIZE - current_offset

        # ensure capacity (and set length) for write region
        self._alloc_space_if_needed(self._position + count)

        written = 0
        idx = 0
        while count:
            if current_length > count:
                current_length = count

            page = self._stream_buffers[current_page]
            if page is None:
                # Shouldn't happen due to _alloc_space_if_needed, but be safe.
                page = self._stream_buffers[current_page] = bytearray(self.PAGE_SIZE)

            page[current_offset:current_offset + current_length] = mv[idx:idx + current_length]

            idx += current_length
            self._position += current_length
            written += current_length
            count -= current_length

            current_page += 1
            current_offset = 0
            current_length = self.PAGE_SIZE

        return written

    # C#-style helper used elsewhere in the ported code
    def WriteBytes(self, data: bytes | bytearray | memoryview) -> None:
        self.write(data)

    # Read (Python): return up to n bytes; n < 0 => read to end
    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self._length - self._position

        # clamp to available bytes
        remaining = self._length - self._position
        if n > remaining:
            n = remaining
        if n <= 0:
            return b""

        current_page = self._position // self.PAGE_SIZE
        current_offset = self._position % self.PAGE_SIZE
        current_length = self.PAGE_SIZE - current_offset

        out = bytearray(n)
        out_idx = 0
        to_read = n

        start_pos = self._position

        while to_read and self._position < self._length:
            if current_length > to_read:
                current_length = to_read

            page = self._stream_buffers[current_page]
            if page is None:
                # reading uninitialized area should be zeros (consistent with typical memory semantics)
                out[out_idx:out_idx + current_length] = b"\x00" * current_length
            else:
                out[out_idx:out_idx + current_length] = page[current_offset:current_offset + current_length]

            out_idx += current_length
            self._position += current_length
            to_read -= current_length

            current_page += 1
            current_offset = 0
            current_length = self.PAGE_SIZE

        return bytes(out)

    # Optional: C#-like Read into preallocated buffer (buffer, offset, count) -> bytes read
    def Read(self, buffer: bytearray, offset: int, count: int) -> int:
        data = self.read(count)
        end = offset + len(data)
        buffer[offset:end] = data
        return len(data)

    # Convenience
    def ToByteArray(self) -> bytes:
        pos = self._position
        try:
            self.seek(0, io.SEEK_SET)
            return self.read(self._length)
        finally:
            self._position = pos  # restore

    # Nice to have
    def getvalue(self) -> bytes:
        return self.ToByteArray()
