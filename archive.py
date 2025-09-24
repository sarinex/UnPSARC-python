from __future__ import annotations

import os
import sys
from typing import List

from core.psarc import PSARC
from helpers.huge_memory_streams import HugeMemoryStream
from helpers.io_helpers import IOHelper
from core.tz_size import TZSize
from core.t_entry import TEntry


def _bitconverter_hex(bs: bytes) -> str:
    # C# BitConverter.ToString => "AB-CD-EF" uppercase with dashes
    return "-".join(f"{b:02X}" for b in bs)


class Archive:
    # string of 16 zero bytes in BitConverter format: "00-00-...-00"
    FNameFileHash: str = "-".join(["00"] * 16)

    @staticmethod
    def Unpack(ArchiveRaw, Folder: str) -> None:
        Reader = ArchiveRaw
        psarc = PSARC(Reader)
        psarc.Read()

        print("Files count: " + str(psarc.FilesCount))
        FailedFiles = 0

        for i in range(psarc.FilesCount):
            ThisEntry: TEntry = psarc.Entries[i]
            filenameHash = _bitconverter_hex(ThisEntry.HashNames)

            if ThisEntry.Offset == 0 or filenameHash == Archive.FNameFileHash:
                continue

            if filenameHash not in psarc.FileNames:
                print("Archive Contains a hash which is not in filenames table: " + filenameHash)
                FileName = "_Unknowns" + os.path.sep + filenameHash.replace("-", "") + ".bin"
            else:
                # Normalize separators to the host OS (C#: Replace("/", Path.DirectorySeparatorChar.ToString()))
                FileName = psarc.FileNames[filenameHash].replace("/", os.path.sep)

            if FileName.startswith(os.path.sep):
                FileName = FileName[1:]

            try:
                # TryUnpack fills a HugeMemoryStream like the C# out parameter
                Writer = Archive._TryUnpack_to_stream(
                    psarc.Reader, ThisEntry, psarc.ZSizes, psarc.BlockSize, psarc.CompressionType
                )
                outPath = os.path.join(Folder, FileName)
                # Ensure absolute path before applying Windows long-path prefix
                abs_out_path = os.path.abspath(outPath)

                IOHelper.CheckFolderExists(FileName, Folder)

                if os.name == "nt":
                    # Windows long-path handling similar to @"\\?\" + outPath
                    open_path = "\\\\?\\" + abs_out_path
                else:
                    open_path = abs_out_path

                with open(open_path, "wb") as fh:
                    # Copy all bytes (HugeMemoryStream is in-memory already)
                    fh.write(Writer.ToByteArray())

                print(f"[{i}] {FileName} Exported!")
            except Exception as ex:
                # Color output is skipped; keep message parity and pause behavior
                print(f"[{i}] {FileName} Cannot Exported! Error: {ex}")
                print("Press any key to continue unpacking")
                try:
                    sys.stdin.read(1)
                except Exception:
                    pass
                FailedFiles += 1

        print(f"Unpacking done! | {psarc.FilesCount - FailedFiles} of {psarc.FilesCount} Files Exported")

    @staticmethod
    def TryUnpack(Reader, Writer_out: HugeMemoryStream, ThisEntry: TEntry,
                  ZSizes: List[TZSize], BlockSize: int, CompressionType: str) -> None:
        """
        Exact signature analog to C# (fills provided Writer_out).
        """
        stream = Archive._TryUnpack_to_stream(Reader, ThisEntry, ZSizes, BlockSize, CompressionType)
        # Copy into provided out stream
        Writer_out.SetLength(0)
        Writer_out.WriteBytes(stream.ToByteArray())
        Writer_out.Position = 0

    @staticmethod
    def _TryUnpack_to_stream(Reader, ThisEntry: TEntry, ZSizes: List[TZSize],
                             BlockSize: int, CompressionType: str) -> HugeMemoryStream:
        RemainingSize = int(ThisEntry.UncompressedSize)
        ZSizeIndex = int(ThisEntry.ZSizeIndex)
        BlockOffset = int(ThisEntry.Offset)

        MEMORY_FILE: HugeMemoryStream = HugeMemoryStream()

        # Keep writing until we've produced the full uncompressed length
        while MEMORY_FILE.Length < ThisEntry.UncompressedSize:
            CompressedSize = int(ZSizes[ZSizeIndex].ZSize)
            ZSizeIndex += 1

            if CompressedSize == 0:
                CompressedSize = int(BlockSize)

            if CompressedSize == ThisEntry.UncompressedSize:
                # whole file stored raw
                data = IOHelper.ReadAtOffset(Reader, BlockOffset, int(ThisEntry.UncompressedSize))
                MEMORY_FILE.WriteBytes(data)
            elif RemainingSize < BlockSize or CompressedSize == BlockSize:
                # last/partial block or stored-at-blocksize
                data = IOHelper.ReadAtOffset(Reader, BlockOffset, int(RemainingSize), CompressedSize, CompressionType)
                MEMORY_FILE.WriteBytes(data)
            else:
                # regular full block
                data = IOHelper.ReadAtOffset(Reader, BlockOffset, int(BlockSize), CompressedSize, CompressionType)
                MEMORY_FILE.WriteBytes(data)

            BlockOffset += CompressedSize
            RemainingSize -= int(BlockSize)

        MEMORY_FILE.Position = 0
        return MEMORY_FILE


# Optional convenience aliases
def Unpack(ArchiveRaw, Folder: str) -> None:
    return Archive.Unpack(ArchiveRaw, Folder)


def TryUnpack(Reader, Writer_out: HugeMemoryStream, ThisEntry: TEntry,
              ZSizes: List[TZSize], BlockSize: int, CompressionType: str) -> None:
    return Archive.TryUnpack(Reader, Writer_out, ThisEntry, ZSizes, BlockSize, CompressionType)


__all__ = ["Archive", "Unpack", "TryUnpack"]
