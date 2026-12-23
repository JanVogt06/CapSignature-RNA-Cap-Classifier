"""Checksum manifests of data folders.

A manifest lists every file of a folder tree with its size, modification time and SHA-256
checksum. It is used to prove that a copy (e.g. the backup) is identical to the original,
byte for byte. Manifests are plain tab-separated text files.
"""

import hashlib
import os
import socket
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from capsignature.progress import ProgressBar

_CHUNK_SIZE = 8 * 1024 * 1024
_HEADER = "path\tsize\tmtime_ns\tsha256"
_UNREADABLE_PREFIX = "# unreadable (not included): "


@dataclass(frozen=True)
class ManifestEntry:
    """One file listed in a manifest.

    Attributes:
        path: Path relative to the tree root, with ``/`` as separator.
        size: File size in bytes.
        mtime_ns: Modification time in nanoseconds, used to skip re-hashing unchanged files.
        sha256: Hex-encoded SHA-256 checksum of the file content.
    """

    path: str
    size: int
    mtime_ns: int
    sha256: str


@dataclass
class FileListing:
    """Files found below a tree root.

    Attributes:
        readable: Relative paths of files that can be read.
        unreadable: Relative paths of files without read permission. They cannot be hashed
            or copied and are reported separately.
    """

    readable: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)


@dataclass
class VerificationResult:
    """Outcome of comparing a folder tree with a manifest.

    Attributes:
        checked: Number of files that were compared.
        missing: Files listed in the manifest but not present in the tree.
        extra: Readable files present in the tree but not listed in the manifest.
        size_mismatch: Files whose size differs from the manifest.
        checksum_mismatch: Files whose content differs from the manifest.
    """

    checked: int = 0
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    size_mismatch: list[str] = field(default_factory=list)
    checksum_mismatch: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Whether the tree matches the manifest exactly.

        Returns:
            ``True`` if no file is missing, extra or different.
        """
        return not (self.missing or self.extra or self.size_mismatch or self.checksum_mismatch)


def is_ignored(relative: Path) -> bool:
    """Decide whether a file is left out of manifests and backups.

    Hidden files and macOS metadata (``.DS_Store``, ``._*`` AppleDouble files) are not part
    of the data.

    Args:
        relative: Path of the file relative to the tree root.

    Returns:
        ``True`` if the file is ignored.
    """
    return any(part.startswith(".") for part in relative.parts)


def is_excluded(relative: str, exclude: Sequence[str]) -> bool:
    """Decide whether a path belongs to an excluded folder or file.

    Args:
        relative: Path relative to the tree root, with ``/`` as separator.
        exclude: Excluded folders or files relative to the tree root.

    Returns:
        ``True`` if the path is one of the excluded paths or lies below one of them.
    """
    return any(relative == path or relative.startswith(f"{path}/") for path in exclude)


def list_files(root: Path, exclude: Sequence[str] = ()) -> FileListing:
    """List all data files below a tree root.

    Args:
        root: Root folder of the tree.
        exclude: Folders or files relative to ``root`` to leave out.

    Returns:
        Sorted relative paths, split into readable and unreadable files.

    Raises:
        FileNotFoundError: If ``root`` does not exist.
    """
    if not root.is_dir():
        raise FileNotFoundError(f"Folder not found: {root}")
    listing = FileListing()
    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if is_ignored(relative) or is_excluded(relative.as_posix(), exclude):
            continue
        if not path.is_file():
            continue
        target = listing.readable if os.access(path, os.R_OK) else listing.unreadable
        target.append(relative.as_posix())
    listing.readable.sort()
    listing.unreadable.sort()
    return listing


def file_sha256(path: Path, on_read: Callable[[int], None] | None = None) -> str:
    """Compute the SHA-256 checksum of a file.

    Args:
        path: File to read.
        on_read: Called with the number of bytes after every block, to show the progress.

    Returns:
        The hex-encoded checksum.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK_SIZE):
            digest.update(chunk)
            if on_read is not None:
                on_read(len(chunk))
    return digest.hexdigest()


def _checksums(root: Path, files: Sequence[str], workers: int) -> dict[str, str]:
    """Compute checksums of several files in parallel and show the overall progress.

    Args:
        root: Folder the relative paths refer to.
        files: Relative paths of the files.
        workers: Number of files read at the same time.

    Returns:
        Mapping from relative path to SHA-256 checksum.
    """
    progress = ProgressBar(sum((root / p).stat().st_size for p in files), len(files))

    def digest(relative: str) -> tuple[str, str]:
        """Hash one file and update the progress bar.

        Args:
            relative: Relative path of the file.

        Returns:
            The relative path and its checksum.
        """
        checksum = file_sha256(root / relative, progress.advance)
        progress.finish_file()
        return relative, checksum

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(digest, files))


def build_manifest(
    root: Path,
    previous: Mapping[str, ManifestEntry] | None = None,
    workers: int = 8,
    exclude: Sequence[str] = (),
) -> tuple[list[ManifestEntry], list[str]]:
    """Create manifest entries for every readable file below a tree root.

    Files whose size and modification time are unchanged compared to ``previous`` keep their
    old checksum and are not read again.

    Args:
        root: Root folder of the tree.
        previous: Entries of an older manifest, keyed by relative path.
        workers: Number of files hashed at the same time.
        exclude: Folders or files relative to ``root`` to leave out.

    Returns:
        The entries sorted by path, and the relative paths of unreadable files.
    """
    previous = previous or {}
    listing = list_files(root, exclude)
    stats = {p: (root / p).stat() for p in listing.readable}
    reused = {
        p: previous[p].sha256
        for p, st in stats.items()
        if p in previous
        and previous[p].size == st.st_size
        and previous[p].mtime_ns == st.st_mtime_ns
    }
    to_hash = [p for p in listing.readable if p not in reused]
    print(f"  {len(reused)} files unchanged, {len(to_hash)} files to hash", flush=True)
    checksums = reused | _checksums(root, to_hash, workers)
    entries = [
        ManifestEntry(
            path=p,
            size=stats[p].st_size,
            mtime_ns=stats[p].st_mtime_ns,
            sha256=checksums[p],
        )
        for p in listing.readable
    ]
    return entries, listing.unreadable


def write_manifest(
    manifest_path: Path, root: Path, entries: Sequence[ManifestEntry], unreadable: Sequence[str]
) -> None:
    """Write a manifest file.

    Args:
        manifest_path: Where to write the manifest.
        root: Root folder the entries were built from (recorded in the header).
        entries: Entries to write, typically from :func:`build_manifest`.
        unreadable: Relative paths of files that could not be read (recorded as comments).
    """
    created = datetime.now(UTC).isoformat(timespec="seconds")
    lines = [f"# capsignature manifest of {root}, created {created} on {socket.gethostname()}"]
    lines += [f"{_UNREADABLE_PREFIX}{p}" for p in unreadable]
    lines.append(_HEADER)
    lines += [f"{e.path}\t{e.size}\t{e.mtime_ns}\t{e.sha256}" for e in entries]
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_manifest(manifest_path: Path) -> dict[str, ManifestEntry]:
    """Read a manifest file.

    Args:
        manifest_path: Path of a manifest written by :func:`write_manifest`.

    Returns:
        The entries keyed by relative path.

    Raises:
        FileNotFoundError: If the manifest does not exist.
        ValueError: If the file is not a valid manifest.
    """
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    lines = [
        line
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    if not lines or lines[0] != _HEADER:
        raise ValueError(f"Not a valid manifest (missing header): {manifest_path}")
    entries = {}
    for number, line in enumerate(lines[1:], start=2):
        parts = line.split("\t")
        if len(parts) != 4:
            raise ValueError(f"Invalid manifest line {number} in {manifest_path}: {line!r}")
        entry = ManifestEntry(
            path=parts[0], size=int(parts[1]), mtime_ns=int(parts[2]), sha256=parts[3]
        )
        entries[entry.path] = entry
    return entries


def read_unreadable(manifest_path: Path) -> list[str]:
    """Read the files a manifest marks as unreadable.

    Args:
        manifest_path: Path of a manifest written by :func:`write_manifest`.

    Returns:
        Relative paths of the files that could not be read when the manifest was written.

    Raises:
        FileNotFoundError: If the manifest does not exist.
    """
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")
    return [
        line.removeprefix(_UNREADABLE_PREFIX)
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line.startswith(_UNREADABLE_PREFIX)
    ]


def verify_tree(
    root: Path,
    entries: Mapping[str, ManifestEntry],
    quick: bool = False,
    workers: int = 8,
    exclude: Sequence[str] = (),
) -> VerificationResult:
    """Compare a folder tree with manifest entries.

    Args:
        root: Root folder of the tree to check (the original or a copy).
        entries: Manifest entries keyed by relative path.
        quick: Only compare file lists and sizes, skip the checksums.
        workers: Number of files hashed at the same time.
        exclude: Folders or files relative to ``root`` that are not compared, neither in the
            tree nor in the manifest.

    Returns:
        The differences between the tree and the manifest.
    """
    present = set(list_files(root, exclude).readable)
    entries = {p: entry for p, entry in entries.items() if not is_excluded(p, exclude)}
    result = VerificationResult(
        missing=sorted(set(entries) - present),
        extra=sorted(present - set(entries)),
    )
    common = sorted(set(entries) & present)
    result.size_mismatch = [p for p in common if (root / p).stat().st_size != entries[p].size]
    result.checked = len(common)
    if not quick:
        to_hash = [p for p in common if p not in result.size_mismatch]
        checksums = _checksums(root, to_hash, workers)
        result.checksum_mismatch = [p for p in to_hash if checksums[p] != entries[p].sha256]
    return result
