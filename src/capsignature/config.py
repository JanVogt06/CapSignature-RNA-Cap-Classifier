"""Access to the data folders configured in ``config/data_paths.toml``.

All work happens on the server sauron, so the configuration holds one set of absolute
paths. Notebooks and tools use this module instead of hard-coded paths.

Example:
    >>> from capsignature.config import get_run_paths
    >>> run4 = get_run_paths("run4")
    >>> run4.mapped  # absolute path of the mapped BAM
"""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_ENV_VAR = "CAPSIG_CONFIG"
"""Environment variable that points to an alternative configuration file."""

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "data_paths.toml"
"""Location of the configuration file inside the repository."""


@dataclass(frozen=True)
class DataPaths:
    """Top-level data folders.

    Attributes:
        raw: Original sequencing data of all runs (read-only).
        derived: Everything produced from the raw data.
        manifests: Checksum manifests of ``raw`` and ``derived``.
        host: SSH host on which the folders above exist, used to copy them from another
            machine. Empty if the folders are local.
        raw_exclude: Folders or files relative to ``raw`` that are left out of manifests and
            copies.
    """

    raw: Path
    derived: Path
    manifests: Path
    host: str
    raw_exclude: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunPaths:
    """Absolute paths to the files of one sequencing run.

    Attributes:
        run: Name of the run, e.g. ``"run4"``.
        pod5_dir: Folder with the raw pod5 signal files (read-only).
        basecalls: Unaligned dorado BAM with all basecaller tags.
        summary: Sequencing summary table written by ``dorado summary``.
        mapped: Sorted and indexed minimap2 BAM including unmapped reads.
    """

    run: str
    pod5_dir: Path
    basecalls: Path
    summary: Path
    mapped: Path


def load_config(config_path: Path | None = None) -> dict:
    """Read the data path configuration.

    Args:
        config_path: Path to a TOML file. If ``None``, the file named by the environment
            variable ``CAPSIG_CONFIG`` is used, or the repository default
            ``config/data_paths.toml``.

    Returns:
        The parsed configuration as a dictionary.

    Raises:
        FileNotFoundError: If the configuration file does not exist.
    """
    if config_path is None:
        config_path = Path(os.environ.get(CONFIG_ENV_VAR, DEFAULT_CONFIG_PATH))
    if not config_path.is_file():
        raise FileNotFoundError(f"Data path configuration not found: {config_path}")
    with config_path.open("rb") as handle:
        return tomllib.load(handle)


def get_paths(config: dict | None = None) -> DataPaths:
    """Return the top-level data folders.

    Args:
        config: Parsed configuration. If ``None``, it is loaded with :func:`load_config`.

    Returns:
        The configured folders, with ``~`` expanded, and the SSH host they live on.
    """
    if config is None:
        config = load_config()
    paths = config["paths"]
    return DataPaths(
        raw=Path(paths["raw"]).expanduser(),
        derived=Path(paths["derived"]).expanduser(),
        manifests=Path(paths["manifests"]).expanduser(),
        host=config.get("remote", {}).get("host", ""),
        raw_exclude=tuple(config.get("copy", {}).get("raw_exclude", ())),
    )


def get_run_paths(run: str, config: dict | None = None) -> RunPaths:
    """Resolve the file paths of a sequencing run.

    Args:
        run: Name of the run as defined in ``[runs.<name>]``, e.g. ``"run4"``.
        config: Parsed configuration. If ``None``, it is loaded with :func:`load_config`.

    Returns:
        Absolute paths to the run's files.

    Raises:
        KeyError: If the run is not defined in the configuration.
    """
    if config is None:
        config = load_config()
    runs = config["runs"]
    if run not in runs:
        raise KeyError(f"Unknown run {run!r}. Known runs: {sorted(runs)}")
    paths = get_paths(config)
    entry = runs[run]
    return RunPaths(
        run=run,
        pod5_dir=paths.raw / entry["pod5_dir"],
        basecalls=paths.derived / entry["basecalls"],
        summary=paths.derived / entry["summary"],
        mapped=paths.derived / entry["mapped"],
    )
