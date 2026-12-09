"""Tests for the ``capsig-data`` command line tool."""

import shutil
from pathlib import Path

import pytest

from capsignature.config import DataPaths
from capsignature.datatool import check_backup_location, main

pytestmark = pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync not installed")


def test_backup_copies_and_verifies_both_trees(paths: DataPaths) -> None:
    """A backup creates manifests, mirrors both trees and verifies them.

    Args:
        paths: Active test configuration.
    """
    assert main(["backup", "all"]) == 0
    assert (paths.manifests / "raw.tsv").is_file()
    assert (paths.backup / "manifests" / "derived.tsv").is_file()
    copied = paths.backup / "derived" / "run4" / "mapping" / "run4_sup_v6.mapped.bam"
    assert copied.read_bytes() == b"mapped"
    assert (paths.backup / "rna_cap_raw" / "raw" / "run4" / "pod5" / "reads_1.pod5").is_file()
    assert main(["verify", "all"]) == 0


def test_verify_detects_a_changed_backup(paths: DataPaths) -> None:
    """Changing a file in the backup makes verification fail.

    Args:
        paths: Active test configuration.
    """
    assert main(["backup", "derived"]) == 0
    (paths.backup / "derived" / "run4" / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(
        b"MAPPED"
    )
    assert main(["verify", "derived"]) == 1
    assert main(["verify", "derived", "--quick"]) == 0


def test_backup_mirrors_deleted_files(paths: DataPaths) -> None:
    """Files removed from the source are removed from the backup as well.

    Args:
        paths: Active test configuration.
    """
    assert main(["backup", "derived"]) == 0
    (paths.derived / "run4" / "basecalls" / "sequencing_summary.txt").unlink()
    assert main(["backup", "derived"]) == 0
    assert not (paths.backup / "derived" / "run4" / "basecalls" / "sequencing_summary.txt").exists()


def test_verify_other_copy_with_root(paths: DataPaths, tmp_path: Path) -> None:
    """``--root`` checks any copy of a tree against its manifest.

    Args:
        paths: Active test configuration.
        tmp_path: Temporary directory provided by pytest.
    """
    assert main(["manifest", "derived"]) == 0
    copy = tmp_path / "elsewhere"
    shutil.copytree(paths.derived, copy)
    assert main(["verify", "derived", "--root", str(copy)]) == 0
    assert main(["verify", "all", "--root", str(copy)]) == 2


def test_dry_run_copies_nothing(paths: DataPaths) -> None:
    """A dry run writes the manifest but copies no data.

    Args:
        paths: Active test configuration.
    """
    assert main(["backup", "raw", "--dry-run"]) == 0
    assert not (paths.backup / "rna_cap_raw").exists()


def test_overlapping_backup_is_refused(paths: DataPaths) -> None:
    """The backup folder must not lie inside a data folder.

    Args:
        paths: Active test configuration.
    """
    bad = DataPaths(
        raw=paths.raw,
        derived=paths.derived,
        manifests=paths.manifests,
        backup=paths.derived / "backup",
    )
    with pytest.raises(ValueError, match="overlaps"):
        check_backup_location(bad)
