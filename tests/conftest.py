"""Shared test fixtures: a temporary data tree with a matching configuration."""

from pathlib import Path

import pytest

from capsignature.config import load_config


@pytest.fixture
def data_tree(tmp_path: Path) -> Path:
    """Create a small fake derived data tree for ``run4``.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        The base directory containing the ``raw`` and ``derived`` roots.
    """
    raw = tmp_path / "raw_root"
    derived = tmp_path / "derived_root"
    (raw / "raw" / "pod5").mkdir(parents=True)
    run_dir = derived / "run4"
    (run_dir / "basecalls").mkdir(parents=True)
    (run_dir / "mapping").mkdir()
    (run_dir / "basecalls" / "run4_sup_v6.bam").write_bytes(b"basecalls")
    (run_dir / "basecalls" / "sequencing_summary.txt").write_text("summary\n")
    (run_dir / "mapping" / "run4_sup_v6.mapped.bam").write_bytes(b"mapped")
    return tmp_path


@pytest.fixture
def config_file(data_tree: Path) -> Path:
    """Write a configuration with one unreachable and one reachable profile.

    Args:
        data_tree: Base directory created by the ``data_tree`` fixture.

    Returns:
        Path of the written TOML file.
    """
    path = data_tree / "data_paths.toml"
    path.write_text(
        f"""
profile_order = ["unreachable", "sauron"]

[profiles.unreachable]
raw = "{data_tree / "missing_raw"}"
derived = "{data_tree / "missing_derived"}"

[profiles.sauron]
raw = "{data_tree / "raw_root"}"
derived = "{data_tree / "derived_root"}"

[runs.run4]
pod5_dir = "raw/pod5"
basecalls = "run4/basecalls/run4_sup_v6.bam"
summary = "run4/basecalls/sequencing_summary.txt"
mapped = "run4/mapping/run4_sup_v6.mapped.bam"
"""
    )
    return path


@pytest.fixture
def use_config(config_file: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    """Make the test configuration the active one and clear any profile override.

    Args:
        config_file: Path written by the ``config_file`` fixture.
        monkeypatch: Pytest helper to set environment variables for one test.

    Returns:
        The parsed test configuration.
    """
    monkeypatch.setenv("CAPSIG_CONFIG", str(config_file))
    monkeypatch.delenv("CAPSIG_DATA_PROFILE", raising=False)
    return load_config()
