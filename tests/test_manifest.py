"""Tests for checksum manifests."""

import hashlib
from pathlib import Path

import pytest

from capsignature.manifest import (
    MANIFEST_NAME,
    build_manifest,
    file_sha256,
    main,
    read_manifest,
    verify_manifest,
    write_manifest,
)


@pytest.fixture
def run_dir(data_tree: Path) -> Path:
    """Return the fake ``run4`` folder.

    Args:
        data_tree: Base directory of the fake data.

    Returns:
        The run folder inside the derived root.
    """
    return data_tree / "derived_root" / "run4"


def test_sha256_matches_hashlib(run_dir: Path) -> None:
    """The streamed checksum equals a direct hashlib checksum.

    Args:
        run_dir: Fake run folder.
    """
    path = run_dir / "mapping" / "run4_sup_v6.mapped.bam"
    assert file_sha256(path) == hashlib.sha256(b"mapped").hexdigest()


def test_round_trip_and_clean_verify(run_dir: Path) -> None:
    """A written manifest reads back identically and verifies without differences.

    Args:
        run_dir: Fake run folder.
    """
    entries = build_manifest(run_dir)
    write_manifest(run_dir, entries)
    assert read_manifest(run_dir / MANIFEST_NAME) == entries
    assert [e.path for e in entries] == [
        "basecalls/run4_sup_v6.bam",
        "basecalls/sequencing_summary.txt",
        "mapping/run4_sup_v6.mapped.bam",
    ]
    result = verify_manifest(run_dir)
    assert result.ok
    assert result.checked == 3


def test_macos_metadata_is_ignored(run_dir: Path) -> None:
    """Hidden and AppleDouble files do not count as extra files.

    Args:
        run_dir: Fake run folder.
    """
    write_manifest(run_dir, build_manifest(run_dir))
    (run_dir / ".DS_Store").write_bytes(b"x")
    (run_dir / "mapping" / "._run4_sup_v6.mapped.bam").write_bytes(b"x")
    assert verify_manifest(run_dir).ok


def test_differences_are_reported(run_dir: Path) -> None:
    """Missing, extra, resized and changed files are all detected.

    Args:
        run_dir: Fake run folder.
    """
    write_manifest(run_dir, build_manifest(run_dir))
    (run_dir / "basecalls" / "sequencing_summary.txt").unlink()
    (run_dir / "mapping" / "new.bam").write_bytes(b"new")
    (run_dir / "basecalls" / "run4_sup_v6.bam").write_bytes(b"basecalls-longer")
    (run_dir / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"MAPPED")  # same size

    result = verify_manifest(run_dir)
    assert not result.ok
    assert result.missing == ["basecalls/sequencing_summary.txt"]
    assert result.extra == ["mapping/new.bam"]
    assert result.size_mismatch == ["basecalls/run4_sup_v6.bam"]
    assert result.checksum_mismatch == ["mapping/run4_sup_v6.mapped.bam"]

    quick = verify_manifest(run_dir, quick=True)
    assert quick.checksum_mismatch == []


def test_existing_manifest_is_not_overwritten(run_dir: Path) -> None:
    """Writing twice fails unless overwriting is requested.

    Args:
        run_dir: Fake run folder.
    """
    entries = build_manifest(run_dir)
    write_manifest(run_dir, entries)
    with pytest.raises(FileExistsError):
        write_manifest(run_dir, entries)
    write_manifest(run_dir, entries, overwrite=True)


def test_cli_create_and_verify(use_config: dict, run_dir: Path) -> None:
    """The command line tool creates a manifest on sauron and verifies it.

    Args:
        use_config: Active test configuration (auto-detects the ``sauron`` profile).
        run_dir: Fake run folder.
    """
    assert main(["create", "run4"]) == 0
    assert (run_dir / MANIFEST_NAME).is_file()
    assert main(["verify", "run4"]) == 0
    (run_dir / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"MAPPED")
    assert main(["verify", "run4"]) == 1


def test_cli_refuses_create_outside_sauron(use_config: dict, config_file: Path) -> None:
    """Manifests can only be created on the profile where the data originates.

    Args:
        use_config: Active test configuration.
        config_file: The test configuration file, renamed here to a ``nas`` profile.
    """
    text = config_file.read_text()
    text = text.replace("profiles.sauron]", "profiles.nas]").replace('"sauron"]', '"nas"]')
    config_file.write_text(text)
    assert main(["create", "run4"]) == 2
