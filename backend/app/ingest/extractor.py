"""
backend/app/ingest/extractor.py
===============================
Secure archive validation, path traversal defense, and safe ZIP extraction.
Computes canonical tree hashes for repo integrity verification and trusted execution.
"""

from __future__ import annotations

import hashlib
import io
import os
import stat
import zipfile
from pathlib import Path
from typing import BinaryIO

from backend.app.limits import JobLimits, DEFAULT_LIMITS


class ExtractionError(Exception):
    """Raised when an uploaded archive violates security or resource limits."""
    pass


def canonical_tree_hash(root_dir: Path) -> str:
    """Compute a deterministic, canonical SHA-256 tree hash of a directory.

    Files are sorted lexicographically by relative POSIX path.
    All regular files (including hidden, cache, and metadata files) are hashed
    so any file addition or modification alters the hash.
    """
    hasher = hashlib.sha256()

    all_files: list[tuple[str, Path]] = []
    for dirpath, _, filenames in os.walk(root_dir):
        for fn in filenames:
            full_path = Path(dirpath) / fn
            if full_path.is_file():
                rel_path = full_path.relative_to(root_dir).as_posix()
                all_files.append((rel_path, full_path))

    # Sort lexicographically
    all_files.sort(key=lambda x: x[0])

    for rel_path, full_path in all_files:
        try:
            content = full_path.read_bytes()
        except OSError:
            continue
        file_hash = hashlib.sha256(content).hexdigest()
        hasher.update(f"{rel_path}\0{file_hash}\0".encode("utf-8"))

    return hasher.hexdigest()


def safe_extract_zip(
    zip_bytes_or_fp: bytes | BinaryIO,
    target_dir: Path,
    limits: JobLimits = DEFAULT_LIMITS,
) -> list[str]:
    """Validate and safely extract a ZIP archive into target_dir.

    Enforces:
    1. Size bounds (compressed and uncompressed).
    2. File count and nesting depth bounds.
    3. No path traversal (no '..', no absolute paths).
    4. No symlinks, FIFO, or devices.
    5. Extension allowlist.
    6. Extraction strictly confined to target_dir.

    Returns the list of extracted relative file paths.
    """
    if isinstance(zip_bytes_or_fp, bytes):
        if len(zip_bytes_or_fp) > limits.max_upload_size_bytes:
            raise ExtractionError(
                f"Archive exceeds maximum compressed size: {len(zip_bytes_or_fp)} > {limits.max_upload_size_bytes} bytes"
            )
        fp = io.BytesIO(zip_bytes_or_fp)
    else:
        fp = zip_bytes_or_fp

    try:
        zf = zipfile.ZipFile(fp, "r")
    except zipfile.BadZipFile as exc:
        raise ExtractionError(f"Malformed or invalid ZIP archive: {exc}")

    target_dir = target_dir.resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    infolist = zf.infolist()

    # File count check
    if len(infolist) > limits.max_files:
        raise ExtractionError(
            f"Archive contains too many entries: {len(infolist)} > {limits.max_files}"
        )

    total_uncompressed = 0
    extracted_rel_paths: list[str] = []
    seen_paths: set[str] = set()
    seen_paths_lower: set[str] = set()  # For case-collision detection

    for info in infolist:
        orig_name = info.filename

        # Reject path traversal and absolute paths
        if ".." in orig_name.split("/") or ".." in orig_name.split("\\"):
            raise ExtractionError(f"Illegal path traversal entry in archive: {orig_name}")
        if orig_name.startswith("/") or orig_name.startswith("\\"):
            raise ExtractionError(f"Illegal absolute path entry in archive: {orig_name}")
        if len(orig_name) >= 2 and orig_name[1] == ":" and orig_name[0].isalpha():
            raise ExtractionError(f"Illegal drive-letter path in archive: {orig_name}")

        # Normalize relative path
        norm_path = Path(orig_name.replace("\\", "/"))

        # Reject cache, metadata, compiled bytecode, and sensitive system files
        banned_sensitive_names = {".env", ".bashrc", ".bash_profile", ".profile", ".zshrc", ".ssh", ".aws", ".gitconfig", ".netrc"}
        for part in norm_path.parts:
            part_lower = part.lower()
            if part_lower in {"__pycache__", ".pytest_cache", ".git", ".venv"} or part_lower.endswith(".egg-info"):
                raise ExtractionError(f"Prohibited cache or metadata entry in archive: {orig_name}")
            if part_lower in banned_sensitive_names:
                raise ExtractionError(f"Prohibited sensitive configuration entry in archive: {orig_name}")
        if norm_path.suffix.lower() in {".pyc", ".pyo", ".pyd"}:
            raise ExtractionError(f"Prohibited compiled bytecode file in archive: {orig_name}")

        depth = len(norm_path.parts)
        if depth > limits.max_nesting_depth:
            raise ExtractionError(
                f"Nesting depth exceeds maximum allowed ({limits.max_nesting_depth}): {orig_name}"
            )

        # Check for symlinks in external attributes
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ExtractionError(f"Symlinks are prohibited in archives: {orig_name}")
        if stat.S_ISFIFO(mode) or stat.S_ISCHR(mode) or stat.S_ISBLK(mode):
            raise ExtractionError(f"Special files are prohibited in archives: {orig_name}")

        # Zip bomb defense: guard against extreme compression ratios on non-trivial files
        if info.compress_size > 0 and info.file_size > 10240:
            compression_ratio = info.file_size / info.compress_size
            if compression_ratio > 100:
                raise ExtractionError(
                    f"Suspicious compression ratio ({compression_ratio:.1f}x) in '{orig_name}' (potential decompression bomb)"
                )

        # Skip directories themselves
        if info.is_dir() or orig_name.endswith("/"):
            continue


        posix_rel = norm_path.as_posix()
        if posix_rel in seen_paths:
            raise ExtractionError(f"Duplicate file entry in archive: {orig_name}")
        seen_paths.add(posix_rel)

        # Case-collision detection: two entries that differ only in case are
        # indistinguishable on case-insensitive filesystems (macOS HFS+, Windows NTFS).
        posix_rel_lower = posix_rel.lower()
        if posix_rel_lower in seen_paths_lower:
            raise ExtractionError(
                f"Case-collision file entry in archive: '{orig_name}' collides with an existing entry on case-insensitive filesystems"
            )
        seen_paths_lower.add(posix_rel_lower)


        # Single file size check from header as preliminary filter
        if info.file_size > limits.max_file_size_bytes:
            raise ExtractionError(
                f"File '{orig_name}' exceeds single file limit: {info.file_size} > {limits.max_file_size_bytes} bytes"
            )

        # Extension allowlist check
        ext = norm_path.suffix.lower()
        if ext not in limits.allowed_extensions:
            # Allow hidden config/project files like .gitignore or license
            name_lower = norm_path.name.lower()
            if name_lower not in {"license", "notice", ".gitignore", "dockerfile", "makefile"}:
                raise ExtractionError(
                    f"File '{orig_name}' has disallowed extension '{ext}'. Allowed: {sorted(limits.allowed_extensions)}"
                )

        dest_path = (target_dir / norm_path).resolve()

        # Strict containment verification
        try:
            dest_path.relative_to(target_dir)
        except ValueError:
            raise ExtractionError(f"Entry resolves outside target directory: {orig_name}")

        dest_path.parent.mkdir(parents=True, exist_ok=True)

        # Stream decompression in chunks to guard against zip decompression bombs
        file_bytes_written = 0
        chunk_size = 65536
        with zf.open(info, "r") as src, open(dest_path, "wb") as dst:
            while True:
                chunk = src.read(chunk_size)
                if not chunk:
                    break
                file_bytes_written += len(chunk)
                total_uncompressed += len(chunk)

                if file_bytes_written > limits.max_file_size_bytes:
                    raise ExtractionError(
                        f"File '{orig_name}' uncompressed size exceeds limit: {file_bytes_written} > {limits.max_file_size_bytes} bytes"
                    )
                if total_uncompressed > limits.max_extracted_size_bytes:
                    raise ExtractionError(
                        f"Archive uncompressed size exceeds limit: {total_uncompressed} > {limits.max_extracted_size_bytes} bytes"
                    )
                dst.write(chunk)

        try:
            os.chmod(dest_path, 0o644)
        except OSError:
            pass

        extracted_rel_paths.append(posix_rel)


    if not extracted_rel_paths:
        raise ExtractionError("Archive contains no valid files")

    return extracted_rel_paths


def detect_repository_root(target_dir: Path) -> Path:
    """Detect the effective repository root inside an extracted directory.

    If the archive unpacked into a single top-level directory (e.g. GitHub archive
    'repo-main/' or a zipped project folder) containing project contents, returns
    that subdirectory as the true repository root.
    Otherwise returns target_dir unchanged.
    """
    target_dir = target_dir.resolve()
    if not target_dir.is_dir():
        return target_dir

    ignored = {"__MACOSX", ".DS_Store", "Thumbs.db"}
    entries = [p for p in target_dir.iterdir() if p.name not in ignored]

    # If there is exactly one subdirectory and no files at this level
    if len(entries) == 1 and entries[0].is_dir():
        sub_entries = [p for p in entries[0].iterdir() if p.name not in ignored]
        if sub_entries:
            return entries[0]

    return target_dir

