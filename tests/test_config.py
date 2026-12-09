"""Tests for the data path configuration."""

from pathlib import Path

import pytest

from capsignature.config import DEFAULT_CONFIG_PATH, get_data_roots, get_run_paths, load_config


def test_repository_config_defines_run4() -> None:
    """The real configuration file parses and lists the expected profiles and run."""
    config = load_config(DEFAULT_CONFIG_PATH)
    assert config["profile_order"] == ["nas", "sauron_mount", "sauron"]
    assert set(config["runs"]["run4"]) == {"pod5_dir", "basecalls", "summary", "mapped"}


def test_auto_detect_skips_unreachable_profile(use_config: dict, data_tree: Path) -> None:
    """The first reachable profile is chosen.

    Args:
        use_config: Active test configuration.
        data_tree: Base directory of the fake data.
    """
    roots = get_data_roots()
    assert roots.profile == "sauron"
    assert roots.derived == data_tree / "derived_root"


def test_run_paths_are_resolved(use_config: dict, data_tree: Path) -> None:
    """Relative run paths are joined with the right roots.

    Args:
        use_config: Active test configuration.
        data_tree: Base directory of the fake data.
    """
    run4 = get_run_paths("run4")
    assert run4.mapped == data_tree / "derived_root/run4/mapping/run4_sup_v6.mapped.bam"
    assert run4.pod5_dir == data_tree / "raw_root/raw/pod5"
    assert run4.mapped.is_file()


def test_forced_unreachable_profile_fails(
    use_config: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Forcing a profile whose folders are missing raises a clear error.

    Args:
        use_config: Active test configuration.
        monkeypatch: Pytest helper to set environment variables.
    """
    monkeypatch.setenv("CAPSIG_DATA_PROFILE", "unreachable")
    with pytest.raises(FileNotFoundError, match="not reachable"):
        get_data_roots()


def test_unknown_run_and_profile_fail(use_config: dict) -> None:
    """Unknown names raise ``KeyError``.

    Args:
        use_config: Active test configuration.
    """
    with pytest.raises(KeyError, match="Unknown run"):
        get_run_paths("run9")
    with pytest.raises(KeyError, match="Unknown data profile"):
        get_data_roots(profile="laptop")
