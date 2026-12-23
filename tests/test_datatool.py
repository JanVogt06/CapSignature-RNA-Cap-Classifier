"""Tests for the ``capsig-data`` command line tool."""

import shutil
from pathlib import Path

import pytest

from capsignature.config import DataPaths
from capsignature.datatool import main, remote

pytestmark = pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync not installed")


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """Return a folder for the copy, like a mounted backup disk.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        A not yet existing folder.
    """
    return tmp_path / "backup_disk" / "capsignature"


def test_manifest_then_server_verify(paths: DataPaths) -> None:
    """Manifests are written for both trees and the originals verify against them.

    Args:
        paths: Active test configuration.
    """
    assert main(["manifest", "all"]) == 0
    assert (paths.manifests / "raw.tsv").is_file()
    assert (paths.manifests / "derived.tsv").is_file()
    assert main(["verify", "all"]) == 0


def test_pull_creates_layout_and_verifies(paths: DataPaths, copy: Path) -> None:
    """A pull creates the folder structure on the target and verifies every file.

    Args:
        paths: Active test configuration.
        copy: Target folder of the copy.
    """
    assert main(["manifest", "all"]) == 0
    assert main(["pull", "all", "--to", str(copy)]) == 0
    assert sorted(p.name for p in copy.iterdir()) == ["derived", "manifests", "rna_cap_raw"]
    assert (copy / "rna_cap_raw" / "raw" / "run4" / "pod5" / "reads_1.pod5").is_file()
    mapped = copy / "derived" / "run4" / "mapping" / "run4_sup_v6.mapped.bam"
    assert mapped.read_bytes() == b"mapped"
    assert main(["verify", "all", "--copy", str(copy)]) == 0


def test_verify_detects_a_changed_copy(paths: DataPaths, copy: Path) -> None:
    """Changing a file in the copy makes verification fail.

    Args:
        paths: Active test configuration.
        copy: Target folder of the copy.
    """
    assert main(["manifest", "derived"]) == 0
    assert main(["pull", "derived", "--to", str(copy)]) == 0
    (copy / "derived" / "run4" / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"MAPPED")
    assert main(["verify", "derived", "--copy", str(copy)]) == 1
    assert main(["verify", "derived", "--copy", str(copy), "--quick"]) == 0


def test_stale_manifest_is_detected(paths: DataPaths, copy: Path) -> None:
    """Data changed after the last manifest makes the pull report a difference.

    Args:
        paths: Active test configuration.
        copy: Target folder of the copy.
    """
    assert main(["manifest", "derived"]) == 0
    (paths.derived / "run4" / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"remapped")
    assert main(["pull", "derived", "--to", str(copy)]) == 1
    assert main(["manifest", "derived"]) == 0
    assert main(["pull", "derived", "--to", str(copy)]) == 0


def test_pull_mirrors_deleted_files(paths: DataPaths, copy: Path) -> None:
    """Files removed on the server are removed from the copy as well.

    Args:
        paths: Active test configuration.
        copy: Target folder of the copy.
    """
    assert main(["manifest", "derived"]) == 0
    assert main(["pull", "derived", "--to", str(copy)]) == 0
    (paths.derived / "run4" / "basecalls" / "sequencing_summary.txt").unlink()
    assert main(["manifest", "derived"]) == 0
    assert main(["pull", "derived", "--to", str(copy)]) == 0
    assert not (copy / "derived" / "run4" / "basecalls" / "sequencing_summary.txt").exists()


def test_dry_run_copies_nothing(paths: DataPaths, copy: Path) -> None:
    """A dry run creates no files on the target.

    Args:
        paths: Active test configuration.
        copy: Target folder of the copy.
    """
    assert main(["manifest", "all"]) == 0
    assert main(["pull", "all", "--to", str(copy), "--dry-run"]) == 0
    assert not copy.exists()


def test_missing_manifest_is_an_error(paths: DataPaths, copy: Path) -> None:
    """Pulling before any manifest exists fails with a clear error.

    Args:
        paths: Active test configuration.
        copy: Target folder of the copy.
    """
    assert main(["pull", "raw", "--to", str(copy)]) == 2


def test_remote_source_uses_host(paths: DataPaths) -> None:
    """With an SSH host the rsync source is ``host:/path/``.

    Args:
        paths: Active test configuration.
    """
    with_host = DataPaths(paths.raw, paths.derived, paths.manifests, host="sauron")
    assert remote(with_host, Path("/data/x")) == "sauron:/data/x/"
    assert remote(paths, Path("/data/x")) == "/data/x/"


def test_excluded_raw_folders_are_not_copied(
    paths: DataPaths, config_file: Path, copy: Path
) -> None:
    """Excluded folders are neither copied nor deleted from an older copy, nor reported.

    Args:
        paths: Active test configuration.
        config_file: Configuration file, extended with an exclude list.
        copy: Target folder of the copy.
    """
    config_file.write_text(config_file.read_text() + '\n[copy]\nraw_exclude = ["basecalls"]\n')
    for name in ("basecalls", "basecalls_info"):
        (paths.raw / name).mkdir()
        (paths.raw / name / "file.txt").write_text(name)
    old_copy = copy / "rna_cap_raw" / "basecalls" / "older.txt"
    old_copy.parent.mkdir(parents=True)
    old_copy.write_text("from an older copy")
    assert main(["manifest", "raw"]) == 0
    assert main(["pull", "raw", "--to", str(copy)]) == 0
    assert (copy / "rna_cap_raw" / "basecalls_info" / "file.txt").is_file()
    assert [p.name for p in old_copy.parent.iterdir()] == ["older.txt"]
    assert "basecalls/file.txt" not in (paths.manifests / "raw.tsv").read_text()
