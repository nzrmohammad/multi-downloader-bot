"""Safe archive extraction (zip-slip & zip-bomb guarded) and filename prefix/suffix helpers."""
from __future__ import annotations

import re
import tarfile
import zipfile
from pathlib import Path

_SAFE_AFFIX_RE = re.compile(r"[^\w\-. ]+", re.UNICODE)


def apply_filename_affixes(
    file_path: Path,
    *,
    prefix: str = "",
    suffix: str = "",
    max_stem_len: int = 100,
) -> Path:
    """Rename `file_path` safely with optional sanitized prefix/suffix while keeping its extension."""
    clean_pre = _SAFE_AFFIX_RE.sub("", (prefix or "").strip()).strip()[:24]
    clean_suf = _SAFE_AFFIX_RE.sub("", (suffix or "").strip()).strip()[:24]
    if (not clean_pre and not clean_suf) or not file_path.exists():
        return file_path

    stem = file_path.stem[: max(10, max_stem_len - len(clean_pre) - len(clean_suf))]
    new_name = f"{clean_pre}{stem}{clean_suf}{file_path.suffix}"
    target = file_path.with_name(new_name)
    if target == file_path:
        return file_path
    try:
        file_path.rename(target)
        return target
    except OSError:
        return file_path


def _is_within_dir(base: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def safe_extract_archive(
    archive_path: Path,
    dest_dir: Path,
    *,
    max_files: int = 100,
    max_total_bytes: int = 512 * 1024 * 1024,
) -> list[Path]:
    """Safely extract `.zip` or `.tar*` archives rejecting traversal, symlinks, and oversized payloads."""
    if not archive_path.is_file():
        raise FileNotFoundError(f"Archive not found: {archive_path}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    total_bytes = 0

    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            if len(infos) > max_files:
                raise ValueError(f"Archive exceeds maximum file count ({max_files}).")
            for info in infos:
                # Reject Unix symlinks stored inside zip external_attr
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("Archive contains disallowed symlink entry.")
                rel = Path(info.filename)
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValueError("Archive contains unsafe path entry.")
                out_path = (dest_dir / rel).resolve()
                if not _is_within_dir(dest_dir, out_path):
                    raise ValueError("Archive entry escapes destination directory.")
                out_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, out_path.open("wb") as dst:
                    while chunk := src.read(65536):
                        total_bytes += len(chunk)
                        if total_bytes > max_total_bytes:
                            dst.close()
                            out_path.unlink(missing_ok=True)
                            raise ValueError("Extracted archive exceeds maximum allowed size.")
                        dst.write(chunk)
                extracted.append(out_path)
        return extracted

    if tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, "r:*") as tf:
            members = [m for m in tf.getmembers() if m.isfile()]
            if len(members) > max_files:
                raise ValueError(f"Archive exceeds maximum file count ({max_files}).")
            for member in members:
                if member.issym() or member.islnk():
                    raise ValueError("Archive contains disallowed link entry.")
                rel = Path(member.name)
                if rel.is_absolute() or ".." in rel.parts:
                    raise ValueError("Archive contains unsafe path entry.")
                out_path = (dest_dir / rel).resolve()
                if not _is_within_dir(dest_dir, out_path):
                    raise ValueError("Archive entry escapes destination directory.")
                total_bytes += max(0, int(member.size))
                if total_bytes > max_total_bytes:
                    raise ValueError("Extracted archive exceeds maximum allowed size.")
                out_path.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is not None:
                    with src, out_path.open("wb") as dst:
                        while chunk := src.read(65536):
                            dst.write(chunk)
                    extracted.append(out_path)
        return extracted

    raise ValueError("Unsupported archive format (expected .zip or .tar*).")
