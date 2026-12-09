"""Shared test fixtures: a temporary data layout with a matching configuration."""

from pathlib import Path

import pytest

from capsignature.config import DataPaths, get_paths, load_config


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    """Create fake ``raw`` and ``derived`` trees for ``run4``.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        The base directory holding ``raw``, ``derived``, ``manifests`` and ``backup``.
    """
    pod5 = tmp_path / "rna_cap_raw" / "raw" / "run4" / "pod5"
    pod5.mkdir(parents=True)
    (pod5 / "reads_0.pod5").write_bytes(b"signal-0")
    (pod5 / "reads_1.pod5").write_bytes(b"signal-1")
    run_dir = tmp_path / "derived" / "run4"
    (run_dir / "basecalls").mkdir(parents=True)
    (run_dir / "mapping").mkdir()
    (run_dir / "basecalls" / "run4_sup_v6.bam").write_bytes(b"basecalls")
    (run_dir / "basecalls" / "sequencing_summary.txt").write_text("summary\n")
    (run_dir / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"mapped")
    return tmp_path


@pytest.fixture
def config_file(data_root: Path) -> Path:
    """Write a configuration that points to the fake data.

    Args:
        data_root: Base directory created by the ``data_root`` fixture.

    Returns:
        Path of the written TOML file.
    """
    path = data_root / "data_paths.toml"
    path.write_text(
        f"""
[paths]
raw = "{data_root / "rna_cap_raw"}"
derived = "{data_root / "derived"}"
manifests = "{data_root / "manifests"}"
backup = "{data_root / "backup"}"

[runs.run4]
pod5_dir = "raw/run4/pod5"
basecalls = "run4/basecalls/run4_sup_v6.bam"
summary = "run4/basecalls/sequencing_summary.txt"
mapped = "run4/mapping/run4_sup_v6.mapped.bam"
"""
    )
    return path


@pytest.fixture
def paths(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> DataPaths:
    """Make the test configuration the active one.

    Args:
        config_file: Path written by the ``config_file`` fixture.
        monkeypatch: Pytest helper to set environment variables for one test.

    Returns:
        The configured data folders.
    """
    monkeypatch.setenv("CAPSIG_CONFIG", str(config_file))
    return get_paths(load_config())
