from __future__ import annotations

import ntpath
from typing import Optional


# Approximation of .NET's Path.GetInvalidPathChars():
#   - control chars 0..31 plus: " < > | ? *
_INVALID_WIN_PATH_CHARS = {chr(i) for i in range(32)} | set('"<>|?*')


def _has_invalid_path_chars(p: str) -> bool:
    return any(ch in _INVALID_WIN_PATH_CHARS for ch in p)


def _get_path_root(p: str) -> str:
    """
    Windows-like root extraction mirroring Path.GetPathRoot:
      - "C:\\foo"         -> "C:\\"
      - "\\\\srv\\sh\\a"  -> "\\\\srv\\sh\\"
      - "\\foo\\bar"      -> "\\"
      - "foo\\bar"        -> ""
    """
    # UNC or drive?
    if p.startswith("\\\\"):
        # ntpath.splitdrive handles UNC: ('\\\\srv\\share', '\\rest')
        drive, _ = ntpath.splitdrive(p)
        return (drive + "\\") if drive else "\\\\"
    drive, _ = ntpath.splitdrive(p)
    if drive:
        return drive + "\\"
    return "\\" if p.startswith("\\") else ""


class CommendHelper:
    @staticmethod
    def IsFullPath(path: Optional[str]) -> bool:
        """
        C# equivalent:
          !IsNullOrWhiteSpace(path)
          && path.IndexOfAny(GetInvalidPathChars()) == -1
          && Path.IsPathRooted(path)
          && !Path.GetPathRoot(path).Equals("\\", Ordinal)
        """
        if path is None:
            return False
        if path.strip() == "":
            return False
        if _has_invalid_path_chars(path):
            return False
        if not ntpath.isabs(path):  # Windows-style rooted check
            return False
        # must not be ONLY "\" as the root (e.g., "\folder" is not considered "full" here)
        return _get_path_root(path) != "\\"

    @staticmethod
    def IsValidPath(path: Optional[str], allowRelativePaths: bool = False) -> bool:
        """
        Mirrors the original logic:

        try {
            string fullPath = Path.GetFullPath(path);
            if (allowRelativePaths)
                isValid = Path.IsPathRooted(path);
            else {
                string root = Path.GetPathRoot(path);
                isValid = string.IsNullOrEmpty(root.Trim('\\','/')) == false;
            }
        } catch { isValid = false; }
        """
        try:
            if path is None or path.strip() == "":
                return False
            if _has_invalid_path_chars(path):
                return False

            # Simulate Path.GetFullPath() validation (ntpath.abspath never throws, we pre-validated)
            _ = ntpath.abspath(path)

            if allowRelativePaths:
                # Note: This matches the original (slightly counterintuitive) behavior.
                return ntpath.isabs(path)
            else:
                root = _get_path_root(path)
                trimmed = root.strip("\\/")
                return trimmed != ""
        except Exception:
            return False


__all__ = ["CommendHelper"]
