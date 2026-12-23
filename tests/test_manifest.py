"""Tests for checksum manifests."""

import hashlib
import os
from pathlib import Path

import pytest

from capsignature.manifest import (
    build_manifest,
    file_sha256,
    list_files,
    read_manifest,
    verify_tree,
    write_manifest,
)


@pytest.fixture
def tree(data_root: Path) -> Path:
    """Return the fake derived tree.

    Args:
        data_root: Base directory of the fake data.

    Returns:
        Root of the derived tree.
    """
    return data_root / "derived"


def test_sha256_matches_hashlib(tree: Path) -> None:
    """The streamed checksum equals a direct hashlib checksum.

    Args:
        tree: Fake derived tree.
    """
    path = tree / "run4" / "mapping" / "run4_sup_v6.mapped.bam"
    assert file_sha256(path) == hashlib.sha256(b"mapped").hexdigest()


def test_round_trip_and_clean_verify(tree: Path, tmp_path: Path) -> None:
    """A written manifest reads back identically and verifies without differences.

    Args:
        tree: Fake derived tree.
        tmp_path: Temporary directory provided by pytest.
    """
    entries, unreadable = build_manifest(tree)
    target = tmp_path / "manifests" / "derived.tsv"
    write_manifest(target, tree, entries, unreadable)
    read_back = read_manifest(target)
    assert list(read_back.values()) == entries
    assert list(read_back) == [
        "run4/basecalls/run4_sup_v6.bam",
        "run4/basecalls/sequencing_summary.txt",
        "run4/mapping/run4_sup_v6.mapped.bam",
    ]
    result = verify_tree(tree, read_back)
    assert result.ok
    assert result.checked == 3


def test_unchanged_files_are_not_rehashed(tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Checksums of files with unchanged size and mtime are reused.

    Args:
        tree: Fake derived tree.
        monkeypatch: Pytest helper to replace the hash function.
    """
    entries, _ = build_manifest(tree)
    previous = {e.path: e for e in entries}
    hashed = []
    monkeypatch.setattr(
        "capsignature.manifest.file_sha256", lambda path, _: hashed.append(path) or "x"
    )
    changed = tree / "run4" / "mapping" / "run4_sup_v6.mapped.bam"
    changed.write_bytes(b"remapped")
    new_entries, _ = build_manifest(tree, previous=previous)
    assert hashed == [changed]
    assert {e.path: e.sha256 for e in new_entries}["run4/basecalls/run4_sup_v6.bam"] == (
        previous["run4/basecalls/run4_sup_v6.bam"].sha256
    )


def test_hidden_files_are_ignored(tree: Path) -> None:
    """Hidden and AppleDouble files are not listed.

    Args:
        tree: Fake derived tree.
    """
    (tree / ".DS_Store").write_bytes(b"x")
    (tree / "run4" / "._run4_sup_v6.bam").write_bytes(b"x")
    assert all(not Path(p).name.startswith(".") for p in list_files(tree).readable)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read every file")
def test_unreadable_files_are_reported(tree: Path) -> None:
    """Files without read permission are listed separately and not hashed.

    Args:
        tree: Fake derived tree.
    """
    secret = tree / "run4" / "secret.sh"
    secret.write_text("x")
    secret.chmod(0)
    entries, unreadable = build_manifest(tree)
    assert unreadable == ["run4/secret.sh"]
    assert "run4/secret.sh" not in {e.path for e in entries}


def test_differences_are_reported(tree: Path) -> None:
    """Missing, extra, resized and changed files are all detected.

    Args:
        tree: Fake derived tree.
    """
    entries = {e.path: e for e in build_manifest(tree)[0]}
    (tree / "run4" / "basecalls" / "sequencing_summary.txt").unlink()
    (tree / "run4" / "mapping" / "new.bam").write_bytes(b"new")
    (tree / "run4" / "basecalls" / "run4_sup_v6.bam").write_bytes(b"basecalls-longer")
    (tree / "run4" / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"MAPPED")  # same size

    result = verify_tree(tree, entries)
    assert not result.ok
    assert result.missing == ["run4/basecalls/sequencing_summary.txt"]
    assert result.extra == ["run4/mapping/new.bam"]
    assert result.size_mismatch == ["run4/basecalls/run4_sup_v6.bam"]
    assert result.checksum_mismatch == ["run4/mapping/run4_sup_v6.mapped.bam"]
    assert verify_tree(tree, entries, quick=True).checksum_mismatch == []
