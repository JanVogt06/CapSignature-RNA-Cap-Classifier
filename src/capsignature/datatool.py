"""Command line tool ``capsig-data``: manifests and verified backups of the data.

The data consists of two trees configured in ``config/data_paths.toml``: ``raw`` (original
sequencing data, read-only) and ``derived`` (everything we produce). For each tree a
checksum manifest is kept in the ``manifests`` folder. ``backup`` copies a tree to the backup
folder and then checks the copy against the manifest, so original and backup are proven to be
identical. Inside the backup, raw data keeps its original folder name and derived data is
stored as ``derived``, next to ``manifests``.

Usage::

    capsig-data manifest all      # (re)write manifests of raw and derived
    capsig-data backup all        # update manifests, copy to the backup, verify the copy
    capsig-data verify all        # check the backup against the manifests
    capsig-data verify derived --root /some/other/copy/derived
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
    verify_tree,
    write_manifest,
)

TREES = ("raw", "derived")
"""Names of the data trees, as used in the configuration."""

RSYNC_EXCLUDES = (".*",)
"""Patterns never copied to the backup (hidden files and macOS metadata)."""


def tree_root(paths: DataPaths, tree: str) -> Path:
    """Return the source folder of a data tree.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.

    Returns:
        The root folder of the tree.
    """
    return paths.raw if tree == "raw" else paths.derived


def backup_dir(paths: DataPaths, tree: str) -> Path:
    """Return where a tree is stored inside the backup folder.

    The raw tree keeps its original folder name, the derived tree is stored as ``derived``.
    This matches the layout of the NAS copy (``.../Projekt/data/``).

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.

    Returns:
        The folder of the tree inside the backup.
    """
    return paths.backup / (paths.raw.name if tree == "raw" else "derived")


def manifest_path(paths: DataPaths, tree: str) -> Path:
    """Return where the manifest of a tree is stored.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.

    Returns:
        Path of the manifest file.
    """
    return paths.manifests / f"{tree}.tsv"


def check_backup_location(paths: DataPaths) -> None:
    """Make sure the backup folder cannot overwrite or contain the source data.

    Args:
        paths: Configured data folders.

    Raises:
        ValueError: If the backup folder overlaps with ``raw``, ``derived`` or ``manifests``.
    """
    backup = paths.backup.resolve()
    for source in (paths.raw, paths.derived, paths.manifests):
        source = source.resolve()
        if backup == source or backup.is_relative_to(source) or source.is_relative_to(backup):
            raise ValueError(f"Backup folder {backup} overlaps with data folder {source}.")


def update_manifest(paths: DataPaths, tree: str, rehash: bool, workers: int) -> list[str]:
    """Rewrite the manifest of a tree, re-hashing only changed files.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.
        rehash: Hash every file again instead of reusing unchanged checksums.
        workers: Number of files hashed at the same time.

    Returns:
        Relative paths of files that could not be read and are therefore not covered.
    """
    root = tree_root(paths, tree)
    target = manifest_path(paths, tree)
    previous = {} if rehash or not target.exists() else read_manifest(target)
    print(f"Manifest of {tree}: {root}", flush=True)
    entries, unreadable = build_manifest(root, previous=previous, workers=workers)
    write_manifest(target, root, entries, unreadable)
    total = sum(e.size for e in entries)
    print(f"  wrote {target} ({len(entries)} files, {total / 1e9:.1f} GB)")
    for path in unreadable:
        print(f"  WARNING: no read permission, not covered: {path}")
    return unreadable


def copy_tree(paths: DataPaths, tree: str, unreadable: Sequence[str], dry_run: bool) -> None:
    """Mirror a tree and its manifest into the backup folder with rsync.

    The backup becomes an exact mirror: files deleted from the source are deleted from the
    backup too. If rsync fails, ``subprocess.CalledProcessError`` propagates.

    Args:
        paths: Configured data folders.
        tree: ``"raw"`` or ``"derived"``.
        unreadable: Relative paths that cannot be read and are skipped.
        dry_run: Only show what rsync would do; nothing is created or copied.

    Raises:
        FileNotFoundError: If rsync is not installed.
    """
    if shutil.which("rsync") is None:
        raise FileNotFoundError("rsync is not installed.")
    common = ["--dry-run"] if dry_run else []
    options = ["-a", "--delete", "--human-readable", "--info=stats1,progress2", *common]
    options += [f"--exclude={pattern}" for pattern in RSYNC_EXCLUDES]
    options += [f"--exclude=/{path}" for path in unreadable]
    destination = backup_dir(paths, tree)
    manifests_destination = paths.backup / "manifests"
    if not dry_run:
        destination.mkdir(parents=True, exist_ok=True)
        manifests_destination.mkdir(parents=True, exist_ok=True)
    print(f"Copying {tree} to {destination}", flush=True)
    source = tree_root(paths, tree)
    subprocess.run(["rsync", *options, f"{source}/", f"{destination}/"], check=True)
    manifest = manifest_path(paths, tree)
    subprocess.run(["rsync", "-a", *common, str(manifest), f"{manifests_destination}/"], check=True)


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


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line.

    Args:
        argv: Arguments without the program name. ``None`` uses ``sys.argv``.

    Returns:
        The parsed arguments.
    """
    parser = argparse.ArgumentParser(
        prog="capsig-data", description="Checksum manifests and verified backups of the data."
    )
    parser.add_argument("--workers", type=int, default=8, help="files hashed in parallel")
    sub = parser.add_subparsers(dest="command", required=True)

    manifest = sub.add_parser("manifest", help="(re)write the manifests of the data trees")
    backup = sub.add_parser("backup", help="update manifests, copy to backup, verify the copy")
    verify = sub.add_parser("verify", help="check a copy against the manifests (read-only)")
    for cmd in (manifest, backup, verify):
        cmd.add_argument("tree", choices=[*TREES, "all"], help="which data tree")
    for cmd in (manifest, backup):
        cmd.add_argument(
            "--rehash", action="store_true", help="hash all files, also unchanged ones"
        )
    backup.add_argument("--dry-run", action="store_true", help="only show what would be copied")
    for cmd in (backup, verify):
        cmd.add_argument("--quick", action="store_true", help="compare file lists and sizes only")
    verify.add_argument(
        "--root",
        type=Path,
        help="folder of the copy to check (default: the tree inside the backup folder); "
        "only with a single tree",
    )
    return parser.parse_args(argv)


def run(args: argparse.Namespace, paths: DataPaths) -> int:
    """Execute a parsed command.

    Args:
        args: Parsed command line arguments.
        paths: Configured data folders.

    Returns:
        Exit code: 0 on success, 1 if a verification found differences.

    Raises:
        ValueError: If ``--root`` is combined with ``all``.
    """
    trees = TREES if args.tree == "all" else (args.tree,)
    if getattr(args, "root", None) is not None and len(trees) > 1:
        raise ValueError("--root can only be used with a single tree (raw or derived).")
    if args.command == "backup":
        check_backup_location(paths)

    all_ok = True
    for tree in trees:
        if args.command in ("manifest", "backup"):
            unreadable = update_manifest(paths, tree, args.rehash, args.workers)
        if args.command == "manifest":
            continue
        if args.command == "backup":
            copy_tree(paths, tree, unreadable, args.dry_run)
            if args.dry_run:
                continue
        root = args.root if getattr(args, "root", None) else backup_dir(paths, tree)
        print(f"Verifying {root}", flush=True)
        entries = read_manifest(manifest_path(paths, tree))
        result = verify_tree(root, entries, quick=args.quick, workers=args.workers)
        report(tree, result, args.quick)
        all_ok &= result.ok
    return 0 if all_ok else 1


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
