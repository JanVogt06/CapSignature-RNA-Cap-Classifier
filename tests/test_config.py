"""Tests for the data path configuration."""

from pathlib import Path

import pytest

from capsignature.config import DEFAULT_CONFIG_PATH, DataPaths, get_run_paths, load_config


def test_repository_config_points_to_sauron() -> None:
    """The real configuration file parses and uses the server paths."""
    config = load_config(DEFAULT_CONFIG_PATH)
    assert set(config["paths"]) == {"raw", "derived", "manifests"}
    assert all(value.startswith("/data/fass5/") for value in config["paths"].values())
    assert config["remote"]["host"] == "sauron"
    assert set(config["runs"]["run4"]) == {"pod5_dir", "basecalls", "summary", "mapped"}


def test_all_runs_use_the_same_layout() -> None:
    """Every configured run stores its files in ``<run>/basecalls`` and ``<run>/mapping``."""
    config = load_config(DEFAULT_CONFIG_PATH)
    assert set(config["runs"]) == {"run1a", "run1b", "run2", "run3", "run4"}
    for name, run in config["runs"].items():
        assert run["basecalls"] == f"{name}/basecalls/{name}_sup_v6.bam"
        assert run["summary"] == f"{name}/basecalls/sequencing_summary.txt"
        assert run["mapped"] == f"{name}/mapping/{name}_sup_v6.mapped.bam"


def test_run_paths_are_resolved(paths: DataPaths, data_root: Path) -> None:
    """Relative run paths are joined with the right folders.

    Args:
        paths: Active test configuration.
        data_root: Base directory of the fake data.
    """
    run4 = get_run_paths("run4")
    assert run4.mapped == data_root / "derived/run4/mapping/run4_sup_v6.mapped.bam"
    assert run4.pod5_dir == data_root / "rna_cap_raw/raw/run4/pod5"
    assert run4.mapped.is_file()
    assert paths.host == ""


def test_unknown_run_fails(paths: DataPaths) -> None:
    """An unknown run name raises ``KeyError``.

    Args:
        paths: Active test configuration.
    """
    with pytest.raises(KeyError, match="Unknown run"):
        get_run_paths("run9")


def test_missing_config_fails(tmp_path: Path) -> None:
    """A missing configuration file raises ``FileNotFoundError``.

    Args:
        tmp_path: Temporary directory provided by pytest.
    """
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.toml")
