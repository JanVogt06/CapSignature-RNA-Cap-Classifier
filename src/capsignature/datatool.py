"""Command line tool ``capsig-data``: checksum manifests and verified copies of the data.

The data consists of two trees configured in ``config/data_paths.toml`` on the server:
``raw`` (original sequencing data, read-only) and ``derived`` (everything we produce). For
each tree a checksum manifest is kept in the ``manifests`` folder.

Typical use::

    # on sauron, after new data was produced
    capsig-data manifest all

    # on the Mac, with a backup disk attached: copy everything from sauron and check it
    capsig-data pull all --to /Volumes/Backup/capsignature

    # check a copy again later (read-only)
    capsig-data verify all --copy /Volumes/Backup/capsignature

A copy has this layout (the raw tree keeps its original folder name)::

    <copy>/
    ├── rna_cap_rp4_hoefer_js/
    ├── derived/
    └── manifests/   (raw.tsv, derived.tsv)
"""

import argparse
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from capsignature.config import DataPaths, get_paths
from capsignature.manifest import (
    VerificationResult,
    build_manifest,
    read_manifest,
    read_unreadable,
    verify_tree,
    write_manifest,
)

TREES = ("raw", "derived")
"""Names of the data trees, as used in the configuration."""

MANIFEST_DIR = "manifests"
"""Name of the manifest folder inside a copy."""


def source_root(paths: DataPaths, tree: str) -> Path:
    """Return the folder of a data tree on the server.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.

    Returns:
        The root folder of the tree.
    """
    return paths.raw if tree == "raw" else paths.derived


def excluded(paths: DataPaths, tree: str) -> tuple[str, ...]:
    """Return the parts of a data tree that are left out of manifests and copies.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.

    Returns:
        Folders or files relative to the tree root.
    """
    return paths.raw_exclude if tree == "raw" else ()


def copy_root(paths: DataPaths, tree: str, copy: Path) -> Path:
    """Return the folder of a data tree inside a copy.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.
        copy: Root folder of the copy.

    Returns:
        ``<copy>/<raw folder name>`` for raw data, ``<copy>/derived`` for derived data.
    """
    return copy / (paths.raw.name if tree == "raw" else "derived")


def manifest_file(manifest_dir: Path, tree: str) -> Path:
    """Return the manifest file of a tree inside a manifest folder.

    Args:
        manifest_dir: Folder holding the manifests.
        tree: ``"raw"`` or ``"derived"``.

    Returns:
        Path of the manifest file.
    """
    return manifest_dir / f"{tree}.tsv"


def remote(paths: DataPaths, path: Path) -> str:
    """Format a server path as an rsync source.

    Args:
        paths: Configured data folders (provides the SSH host).
        path: Folder on the server.

    Returns:
        ``host:/path/`` or, without a host, the local ``/path/``.
    """
    return f"{paths.host}:{path}/" if paths.host else f"{path}/"


def update_manifest(paths: DataPaths, tree: str, rehash: bool, workers: int) -> None:
    """Rewrite the manifest of a tree on the server, re-hashing only changed files.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.
        rehash: Hash every file again instead of reusing unchanged checksums.
        workers: Number of files hashed at the same time.
    """
    root = source_root(paths, tree)
    target = manifest_file(paths.manifests, tree)
    previous = {} if rehash or not target.exists() else read_manifest(target)
    print(f"Manifest of {tree}: {root}", flush=True)
    entries, unreadable = build_manifest(
        root, previous=previous, workers=workers, exclude=excluded(paths, tree)
    )
    write_manifest(target, root, entries, unreadable)
    total = sum(e.size for e in entries)
    print(f"  wrote {target} ({len(entries)} files, {total / 1e9:.1f} GB)")
    for path in unreadable:
        print(f"  WARNING: no read permission, not covered: {path}")


def rsync(
    source: str,
    destination: Path,
    excludes: Sequence[str],
    dry_run: bool,
    checksum: bool = False,
) -> None:
    """Mirror a folder with rsync, deleting files that no longer exist in the source.

    If rsync fails, ``subprocess.CalledProcessError`` propagates.

    Args:
        source: rsync source, ending with ``/`` (local path or ``host:/path/``).
        destination: Local destination folder.
        excludes: rsync exclude patterns.
        dry_run: Only show what rsync would do; nothing is created or copied.
        checksum: Compare files by content instead of size and modification time. Used for
            the small manifest files, which can change without changing their size.

    Raises:
        FileNotFoundError: If rsync is not installed.
    """
    if shutil.which("rsync") is None:
        raise FileNotFoundError("rsync is not installed.")
    options = ["-a", "--delete", "--human-readable", "--info=stats1,progress2"]
    options.append("--no-inc-recursive")  # list all files first, so the percentage is correct
    options += [f"--exclude={pattern}" for pattern in excludes]
    if checksum:
        options.append("--checksum")
    if dry_run:
        options.append("--dry-run")
    else:
        destination.mkdir(parents=True, exist_ok=True)
    print(f"Copying {source} -> {destination}", flush=True)
    subprocess.run(["rsync", *options, source, f"{destination}/"], check=True)


def pull(paths: DataPaths, trees: Sequence[str], copy: Path, dry_run: bool) -> None:
    """Mirror the manifests and data trees from the server into a local copy.

    The manifests are copied first, so the data can be checked against exactly the
    manifests that were current on the server.

    Args:
        paths: Configured data folders.
        trees: Trees to copy.
        copy: Root folder of the local copy (e.g. on a backup disk).
        dry_run: Only show what would be copied.
    """
    manifest_dir = copy / MANIFEST_DIR
    rsync(remote(paths, paths.manifests), manifest_dir, (), dry_run, checksum=True)
    for tree in trees:
        if dry_run and not manifest_file(manifest_dir, tree).exists():
            unreadable = []
        else:
            unreadable = read_unreadable(manifest_file(manifest_dir, tree))
        excludes = [".*", *(f"/{path}" for path in (*excluded(paths, tree), *unreadable))]
        source = remote(paths, source_root(paths, tree))
        rsync(source, copy_root(paths, tree, copy), excludes, dry_run)


def report(tree: str, result: VerificationResult, quick: bool) -> None:
    """Print the outcome of a verification.

    Args:
        tree: Name of the verified tree.
        result: Outcome of :func:`capsignature.manifest.verify_tree`.
        quick: Whether only sizes were compared.
    """
    for label, entries in (
        ("missing", result.missing),
        ("extra", result.extra),
        ("size differs", result.size_mismatch),
        ("content differs", result.checksum_mismatch),
    ):
        for path in entries:
            print(f"  {label:15s} {path}")
    mode = "sizes only" if quick else "sizes and checksums"
    status = "OK" if result.ok else "DIFFERENT"
    print(f"{status}: {tree}, {result.checked} files compared ({mode})", flush=True)


def verify(
    paths: DataPaths, trees: Sequence[str], copy: Path | None, quick: bool, workers: int
) -> bool:
    """Check data trees against their manifests.

    Args:
        paths: Configured data folders.
        trees: Trees to check.
        copy: Root folder of a copy to check. If ``None``, the originals on the server are
            checked against the server's manifests.
        quick: Only compare file lists and sizes.
        workers: Number of files hashed at the same time.

    Returns:
        ``True`` if every tree matches its manifest.
    """
    all_ok = True
    for tree in trees:
        if copy is None:
            root, manifest = source_root(paths, tree), manifest_file(paths.manifests, tree)
        else:
            root = copy_root(paths, tree, copy)
            manifest = manifest_file(copy / MANIFEST_DIR, tree)
        print(f"Verifying {root} against {manifest}", flush=True)
        result = verify_tree(
            root, read_manifest(manifest), quick, workers, exclude=excluded(paths, tree)
        )
        report(tree, result, quick)
        all_ok &= result.ok
    return all_ok


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line.

    Args:
        argv: Arguments without the program name. ``None`` uses ``sys.argv``.

    Returns:
        The parsed arguments.
    """
    parser = argparse.ArgumentParser(
        prog="capsig-data", description="Checksum manifests and verified copies of the data."
    )
    parser.add_argument("--workers", type=int, default=8, help="files hashed in parallel")
    sub = parser.add_subparsers(dest="command", required=True)

    manifest = sub.add_parser("manifest", help="(re)write the manifests (run on the server)")
    pull_cmd = sub.add_parser("pull", help="copy data from the server and verify the copy")
    verify_cmd = sub.add_parser("verify", help="check data against the manifests (read-only)")
    for cmd in (manifest, pull_cmd, verify_cmd):
        cmd.add_argument("tree", choices=[*TREES, "all"], help="which data tree")
    manifest.add_argument(
        "--rehash", action="store_true", help="hash all files, also unchanged ones"
    )
    pull_cmd.add_argument("--to", type=Path, required=True, help="root folder of the copy")
    pull_cmd.add_argument("--dry-run", action="store_true", help="only show what would be copied")
    verify_cmd.add_argument(
        "--copy", type=Path, help="root folder of a copy to check (default: the server data)"
    )
    for cmd in (pull_cmd, verify_cmd):
        cmd.add_argument("--quick", action="store_true", help="compare file lists and sizes only")
    return parser.parse_args(argv)


def run(args: argparse.Namespace, paths: DataPaths) -> int:
    """Execute a parsed command.

    Args:
        args: Parsed command line arguments.
        paths: Configured data folders.

    Returns:
        Exit code: 0 on success, 1 if a verification found differences.
    """
    trees = TREES if args.tree == "all" else (args.tree,)
    if args.command == "manifest":
        for tree in trees:
            update_manifest(paths, tree, args.rehash, args.workers)
        return 0
    if args.command == "pull":
        pull(paths, trees, args.to, args.dry_run)
        if args.dry_run:
            return 0
        return 0 if verify(paths, trees, args.to, args.quick, args.workers) else 1
    return 0 if verify(paths, trees, args.copy, args.quick, args.workers) else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``capsig-data`` command line tool.

    Args:
        argv: Arguments without the program name. ``None`` uses ``sys.argv``.

    Returns:
        Exit code: 0 on success, 1 if a verification found differences, 2 on errors.
    """
    args = _parse_args(argv)
    try:
        return run(args, get_paths())
    except (FileNotFoundError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
