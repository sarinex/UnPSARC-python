# Usage:
#   Unpack: python un_psarc.py <psarc path> [destination folder]
#   Pack  : python un_psarc.py <content folder> [archive filename to create]

from __future__ import annotations

import os
import sys
import shutil
import subprocess
from typing import Optional, List

from archive import Archive
from helpers.commend_helper import CommendHelper


archiveExtension = ".psarc"
oodleExist = False  # kept for parity with C#, not required by the rest of the Python port


def print_usage() -> None:
    print("Usage:")
    print("Unpack: python main.py <psarc path> [destination folder]")
    print(" Pack : python main.py <content folder> [archive filename to create]")
    print("\nPress any key to exit")
    try:
        sys.stdin.read(1)
    except Exception:
        pass


def check_for_oodle() -> bool:
    """
    C# checked for oo2core_9_win64.dll next to the exe.
    In Python, prefer importing our project wrapper (compression.oodle);
    if that fails, fall back to probing for the DLL next to this script.
    """
    try:
        from compression import oodle as _oodle  # type: ignore
        return True
    except Exception:
        pass

    # Optional fallback: try a top-level module via importlib (avoid static analyzer errors)
    try:
        import importlib
        importlib.import_module("oodle")
        return True
    except Exception:
        pass

    here = os.path.dirname(os.path.abspath(__file__))
    dll_path = os.path.join(here, "oo2core_9_win64.dll")
    return os.path.exists(dll_path)


def pack_archive_file(content_folder_path: str, output_filename: str) -> None:
    """
    Writes Filenames.txt, then invokes an external PSARC packer if available:
      - env PSARC_PACKER points to an executable
      - ./r.exe next to content folder
      - 'psarc' found on PATH
    Expected arguments (mirroring C#):
      create -a --skip-missing-files --inputfile=filenames.txt --output="<output>" -N -y
    """
    # Build Filenames.txt (relative paths with forward slashes)
    filenames_txt = os.path.join(content_folder_path, "Filenames.txt")
    with open(filenames_txt, "w", encoding="utf-8") as f:
        f.write(make_file_name_table(content_folder_path))

    # locate packer
    packer = (
        os.environ.get("PSARC_PACKER")
        or (os.path.join(content_folder_path, "r.exe") if os.name == "nt" and os.path.exists(os.path.join(content_folder_path, "r.exe")) else None)
        or shutil.which("psarc")
    )

    if not packer:
        print("ERROR: No PSARC packer found.")
        print("Set PSARC_PACKER to your packer executable, place r.exe in the content folder (Windows),")
        print("or install a 'psarc' CLI available on PATH.")
        # clean up Filenames.txt to match C# behavior of removing temp files
        try:
            os.remove(filenames_txt)
        except Exception:
            pass
        return

    args: List[str] = [
        packer,
        "create",
        "-a",
        "--skip-missing-files",
        "--inputfile=filenames.txt",
        f'--output={output_filename}',
        "-N",
        "-y",
    ]

    # Run in the content folder (like C# WorkingDirectory)
    try:
        proc = subprocess.Popen(
            args,
            cwd=content_folder_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except FileNotFoundError:
        print(f"ERROR: packer not executable or not found: {packer}")
        try:
            os.remove(filenames_txt)
        except Exception:
            pass
        return

    # Stream output (like C# async handlers)
    assert proc.stdout is not None and proc.stderr is not None
    for line in proc.stdout:
        if line:
            print(line.rstrip())
    err_text = proc.stderr.read().strip()
    if err_text:
        print(err_text, file=sys.stderr)

    proc.wait()

    # clean up
    try:
        if os.name == "nt":  # mirror C#: delete r.exe if it existed there
            r_exe = os.path.join(content_folder_path, "r.exe")
            if os.path.exists(r_exe):
                os.remove(r_exe)
    except Exception:
        pass

    try:
        os.remove(filenames_txt)
    except Exception:
        pass


def make_file_name_table(content_folder_path: str) -> str:
    files: List[str] = []
    for root, _, filenames in os.walk(content_folder_path):
        for name in filenames:
            if name == "Filenames.txt":
                continue
            full = os.path.join(root, name)
            rel = full.replace(content_folder_path + os.path.sep, "").replace(os.path.sep, "/")
            files.append(rel)
    return "\n".join(files)


def unpack_archive_file(input_path: str, output_directory: str) -> None:
    print(f"Unpacking {os.path.basename(input_path)}...")
    with open(input_path, "rb") as R:
        Archive.Unpack(R, output_directory)


def main(argv: List[str]) -> None:
    global oodleExist

    print("UnPSARC (Archive Tool For PlayStation Archive files 'PSARC')")
    print("By NoobInCoding")
    print("https://github.com/rm-NoobInCoding/UnPSARC")
    print("")

    if len(argv) < 1:
        print_usage()
        return

    oodleExist = check_for_oodle()

    input_path = argv[0]
    is_file = os.path.isfile(input_path)
    is_directory = os.path.isdir(input_path)
    output_name: Optional[str] = None

    if len(argv) > 1:
        candidate = argv[1]
        if (CommendHelper.IsFullPath(candidate) and CommendHelper.IsValidPath(candidate)) or (not CommendHelper.IsFullPath(candidate)):
            output_name = candidate
        else:
            print("Output directory is not a valid path! Make sure your path is in quotation marks.")
            print_usage()
            return

    if is_file and not is_directory:
        if os.path.splitext(input_path)[1].lower() == archiveExtension:
            if output_name is None:
                temp_dir = os.path.dirname(input_path)
                if temp_dir == "":
                    temp_dir = os.path.dirname(os.path.abspath(__file__))
                custom_output_directory = os.path.splitext(os.path.basename(input_path))[0]
                if not os.path.exists(custom_output_directory):
                    os.makedirs(custom_output_directory, exist_ok=True)
                unpack_archive_file(input_path, os.path.join(temp_dir, custom_output_directory))
            else:
                unpack_archive_file(input_path, output_name)

    elif is_directory and not is_file:
        if output_name is None:
            out_name = os.path.splitext(os.path.basename(input_path))[0] + ".psarc"
            print(f"Packing {input_path} to {out_name}")
            pack_archive_file(input_path, os.path.join("..", out_name))
        else:
            if not CommendHelper.IsFullPath(output_name):
                if output_name.startswith(os.path.sep):
                    output_name = output_name[1:]
                output_name = os.path.join(os.getcwd(), output_name)
            print(f"Packing {input_path} to {output_name}")
            pack_archive_file(input_path, output_name)
    else:
        print("Input path argument is not a valid file/directory, or does not exist! (Make sure your path is in quotation marks)")
        print_usage()


if __name__ == "__main__":
    main(sys.argv[1:])
