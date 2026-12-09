"""Checksum manifests that keep the derived data identical on sauron and the NAS.

Derived data is always produced on sauron and then copied to the NAS. Because the Mac can
never reach both places at the same time, the two copies cannot be compared directly.
Instead, a manifest (``MANIFEST.tsv``) listing every file with its size and SHA-256
checksum is written next to the data on sauron and copied along with it. Any copy can then
be checked against the manifest on its own.

Command line usage::

    capsig-manifest create run4    # on sauron, after new data was produced
    capsig-manifest verify run4    # anywhere, e.g. at home against the NAS
"""

import argparse
import hashlib
import socket
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from capsignature.config import get_data_roots

MANIFEST_NAME = "MANIFEST.tsv"
"""File name of the manifest inside a run folder."""

SOURCE_PROFILE = "sauron"
"""The only profile on which manifests may be created: derived data originates there."""

_CHUNK_SIZE = 8 * 1024 * 1024
_HEADER = "path\tsize\tsha256"


@dataclass(frozen=True)
class ManifestEntry:
    """One file listed in a manifest.

    Attributes:
        path: Path relative to the run folder, with ``/`` as separator.
        size: File size in bytes.
        sha256: Hex-encoded SHA-256 checksum of the file content.
    """

    path: str
    size: int
    sha256: str


@dataclass
class VerificationResult:
    """Outcome of comparing a folder with its manifest.

    Attributes:
        checked: Number of files that were compared.
        missing: Files listed in the manifest but not present in the folder.
        extra: Files present in the folder but not listed in the manifest.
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
        """Whether the folder matches the manifest exactly.

        Returns:
            ``True`` if no file is missing, extra or different.
        """
        return not (self.missing or self.extra or self.size_mismatch or self.checksum_mismatch)


def _is_ignored(relative: Path) -> bool:
    """Decide whether a file is left out of manifests.

    Hidden files and macOS metadata (``.DS_Store``, ``._*`` AppleDouble files) appear on the
    NAS but are not part of the data, and the manifest does not list itself.

    Args:
        relative: Path of the file relative to the run folder.

    Returns:
        ``True`` if the file is ignored.
    """
    return relative.as_posix() == MANIFEST_NAME or any(
        part.startswith(".") for part in relative.parts
    )


def list_files(run_dir: Path) -> list[str]:
    """List all data files of a run folder.

    Args:
        run_dir: Folder of one run in the derived data tree.

    Returns:
        Sorted paths relative to ``run_dir``, with ``/`` as separator.
    """
    files = []
    for path in run_dir.rglob("*"):
        relative = path.relative_to(run_dir)
        if path.is_file() and not _is_ignored(relative):
            files.append(relative.as_posix())
    return sorted(files)


def file_sha256(path: Path) -> str:
    """Compute the SHA-256 checksum of a file.

    Args:
        path: File to read.

    Returns:
        The hex-encoded checksum.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _checksums(run_dir: Path, files: Sequence[str], workers: int) -> dict[str, str]:
    """Compute checksums of several files in parallel and report progress.

    Args:
        run_dir: Folder the relative paths refer to.
        files: Relative paths of the files.
        workers: Number of files read at the same time.

    Returns:
        Mapping from relative path to SHA-256 checksum.
    """

    def digest(relative: str) -> tuple[str, str]:
        """Hash one file and print it when done.

        Args:
            relative: Path relative to ``run_dir``.

        Returns:
            The relative path and its checksum.
        """
        checksum = file_sha256(run_dir / relative)
        print(f"  hashed  {relative}", flush=True)
        return relative, checksum

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return dict(pool.map(digest, files))


def build_manifest(run_dir: Path, workers: int = 4) -> list[ManifestEntry]:
    """Create manifest entries for every data file of a run folder.

    Args:
        run_dir: Folder of one run in the derived data tree.
        workers: Number of files hashed at the same time.

    Returns:
        One entry per file, sorted by path.

    Raises:
        FileNotFoundError: If ``run_dir`` does not exist.
    """
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Run folder not found: {run_dir}")
    files = list_files(run_dir)
    checksums = _checksums(run_dir, files, workers)
    return [
        ManifestEntry(path=f, size=(run_dir / f).stat().st_size, sha256=checksums[f])
        for f in files
    ]


def write_manifest(
    run_dir: Path, entries: Sequence[ManifestEntry], overwrite: bool = False
) -> Path:
    """Write a manifest file into a run folder.

    Args:
        run_dir: Folder of one run in the derived data tree.
        entries: Entries to write, typically from :func:`build_manifest`.
        overwrite: Replace an existing manifest instead of failing.

    Returns:
        Path of the written manifest.

    Raises:
        FileExistsError: If a manifest exists and ``overwrite`` is ``False``.
    """
    manifest_path = run_dir / MANIFEST_NAME
    if manifest_path.exists() and not overwrite:
        raise FileExistsError(f"{manifest_path} exists. Use --overwrite to replace it.")
    created = datetime.now(UTC).isoformat(timespec="seconds")
    lines = [f"# capsignature manifest, created {created} on {socket.gethostname()}", _HEADER]
    lines += [f"{e.path}\t{e.size}\t{e.sha256}" for e in entries]
    manifest_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest_path


def read_manifest(manifest_path: Path) -> list[ManifestEntry]:
    """Read a manifest file.

    Args:
        manifest_path: Path of a ``MANIFEST.tsv`` file.

    Returns:
        The entries listed in the manifest.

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
    entries = []
    for number, line in enumerate(lines[1:], start=2):
        parts = line.split("\t")
        if len(parts) != 3:
            raise ValueError(f"Invalid manifest line {number} in {manifest_path}: {line!r}")
        entries.append(ManifestEntry(path=parts[0], size=int(parts[1]), sha256=parts[2]))
    return entries


def verify_manifest(run_dir: Path, quick: bool = False, workers: int = 4) -> VerificationResult:
    """Compare a run folder with the manifest stored inside it.

    Args:
        run_dir: Folder of one run in the derived data tree.
        quick: Only compare file lists and sizes, skip the checksums.
        workers: Number of files hashed at the same time.

    Returns:
        The differences between the folder and its manifest.
    """
    entries = {e.path: e for e in read_manifest(run_dir / MANIFEST_NAME)}
    present = set(list_files(run_dir))
    result = VerificationResult(
        missing=sorted(set(entries) - present),
        extra=sorted(present - set(entries)),
    )
    common = sorted(set(entries) & present)
    result.size_mismatch = [p for p in common if (run_dir / p).stat().st_size != entries[p].size]
    result.checked = len(common)
    if not quick:
        to_hash = [p for p in common if p not in result.size_mismatch]
        checksums = _checksums(run_dir, to_hash, workers)
        result.checksum_mismatch = [p for p in to_hash if checksums[p] != entries[p].sha256]
    return result


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line.

    Args:
        argv: Arguments without the program name. ``None`` uses ``sys.argv``.

    Returns:
        The parsed arguments.
    """
    parser = argparse.ArgumentParser(
        prog="capsig-manifest",
        description="Create or verify checksum manifests of derived data.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("create", "write MANIFEST.tsv for a run (on sauron only)"),
        ("verify", "check a run folder against its MANIFEST.tsv (read-only)"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("run", help="run folder name below the derived root, e.g. run4")
        cmd.add_argument("--profile", help="data profile to use instead of auto-detection")
        cmd.add_argument("--workers", type=int, default=4, help="files hashed in parallel")
    sub.choices["create"].add_argument(
        "--overwrite", action="store_true", help="replace an existing manifest"
    )
    sub.choices["verify"].add_argument(
        "--quick", action="store_true", help="compare file lists and sizes only"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``capsig-manifest`` command line tool.

    Args:
        argv: Arguments without the program name. ``None`` uses ``sys.argv``.

    Returns:
        Exit code: 0 on success, 1 if verification found differences, 2 on usage errors.
    """
    args = _parse_args(argv)
    try:
        return _run(args)
    except (FileNotFoundError, FileExistsError, KeyError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    """Execute the parsed ``create`` or ``verify`` command.

    Args:
        args: Parsed command line arguments.

    Returns:
        Exit code: 0 on success, 1 if verification found differences, 2 if creating a
        manifest is not allowed on the current profile.
    """
    roots = get_data_roots(profile=args.profile)
    run_dir = roots.derived / args.run
    print(f"Profile: {roots.profile}\nRun folder: {run_dir}", flush=True)

    if args.command == "create":
        if roots.profile != SOURCE_PROFILE:
            print(
                f"Refusing to create a manifest on profile {roots.profile!r}. Manifests are "
                f"created on {SOURCE_PROFILE!r}, where the derived data is produced.",
                file=sys.stderr,
            )
            return 2
        entries = build_manifest(run_dir, workers=args.workers)
        path = write_manifest(run_dir, entries, overwrite=args.overwrite)
        total = sum(e.size for e in entries)
        print(f"Wrote {path} ({len(entries)} files, {total / 1e9:.2f} GB)")
        return 0

    result = verify_manifest(run_dir, quick=args.quick, workers=args.workers)
    for label, paths in (
        ("missing", result.missing),
        ("extra", result.extra),
        ("size differs", result.size_mismatch),
        ("content differs", result.checksum_mismatch),
    ):
        for path in paths:
            print(f"  {label:15s} {path}")
    mode = "sizes only" if args.quick else "sizes and checksums"
    status = "OK" if result.ok else "DIFFERENT"
    print(f"{status}: {result.checked} files compared ({mode})")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
