"""Machine-independent access to the data folders.

The data exists in the same layout on several machines (the NAS at home, the server
sauron, and sauron mounted on the Mac). ``config/data_paths.toml`` lists one profile per
location. This module picks the right profile and turns the relative file paths of a
sequencing run into absolute paths, so notebooks never contain machine-specific paths.

Example:
    >>> from capsignature.config import get_run_paths
    >>> run4 = get_run_paths("run4")
    >>> run4.mapped  # absolute path on the current machine
"""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

PROFILE_ENV_VAR = "CAPSIG_DATA_PROFILE"
"""Environment variable that forces a specific data profile."""

CONFIG_ENV_VAR = "CAPSIG_CONFIG"
"""Environment variable that points to an alternative configuration file."""

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "data_paths.toml"
"""Location of the configuration file inside the repository."""


@dataclass(frozen=True)
class DataRoots:
    """Root folders of the data on one machine.

    Attributes:
        profile: Name of the profile these roots belong to.
        raw: Folder with the original sequencing data (read-only).
        derived: Folder with everything produced from the raw data.
    """

    profile: str
    raw: Path
    derived: Path


@dataclass(frozen=True)
class RunPaths:
    """Absolute paths to the files of one sequencing run.

    Attributes:
        run: Name of the run, e.g. ``"run4"``.
        roots: The data roots the paths were resolved against.
        pod5_dir: Folder with the raw pod5 signal files (read-only).
        basecalls: Unaligned dorado BAM with all basecaller tags.
        summary: Sequencing summary table written by ``dorado summary``.
        mapped: Sorted and indexed minimap2 BAM including unmapped reads.
    """

    run: str
    roots: DataRoots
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


def _profile_roots(config: dict, profile: str) -> DataRoots:
    """Build the data roots of one profile.

    Args:
        config: Parsed configuration from :func:`load_config`.
        profile: Name of the profile.

    Returns:
        The raw and derived root folders of the profile, with ``~`` expanded.

    Raises:
        KeyError: If the profile is not defined in the configuration.
    """
    profiles = config["profiles"]
    if profile not in profiles:
        raise KeyError(f"Unknown data profile {profile!r}. Known profiles: {sorted(profiles)}")
    entry = profiles[profile]
    return DataRoots(
        profile=profile,
        raw=Path(entry["raw"]).expanduser(),
        derived=Path(entry["derived"]).expanduser(),
    )


def get_data_roots(profile: str | None = None, config: dict | None = None) -> DataRoots:
    """Find the data roots for the current machine.

    The profile is chosen in this order: the ``profile`` argument, the environment variable
    ``CAPSIG_DATA_PROFILE``, and finally the first profile in ``profile_order`` whose raw and
    derived folders both exist.

    Args:
        profile: Name of a profile to use. If ``None``, the profile is chosen automatically.
        config: Parsed configuration. If ``None``, it is loaded with :func:`load_config`.

    Returns:
        The data roots of the chosen profile.

    Raises:
        FileNotFoundError: If the chosen profile's folders do not exist, or if no profile is
            reachable on this machine.
    """
    if config is None:
        config = load_config()
    profile = profile or os.environ.get(PROFILE_ENV_VAR)

    if profile is not None:
        roots = _profile_roots(config, profile)
        if not (roots.raw.is_dir() and roots.derived.is_dir()):
            raise FileNotFoundError(
                f"Data profile {profile!r} is not reachable: {roots.raw} or {roots.derived} "
                "does not exist. Is the NAS or the sauron mount connected?"
            )
        return roots

    for name in config["profile_order"]:
        roots = _profile_roots(config, name)
        if roots.raw.is_dir() and roots.derived.is_dir():
            return roots
    raise FileNotFoundError(
        "No data profile is reachable. Connect the NAS or mount sauron "
        f"(tried: {', '.join(config['profile_order'])})."
    )


def get_run_paths(run: str, profile: str | None = None, config: dict | None = None) -> RunPaths:
    """Resolve the file paths of a sequencing run on the current machine.

    Args:
        run: Name of the run as defined in ``[runs.<name>]``, e.g. ``"run4"``.
        profile: Name of a profile to use. If ``None``, the profile is chosen automatically
            (see :func:`get_data_roots`).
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
    roots = get_data_roots(profile=profile, config=config)
    entry = runs[run]
    return RunPaths(
        run=run,
        roots=roots,
        pod5_dir=roots.raw / entry["pod5_dir"],
        basecalls=roots.derived / entry["basecalls"],
        summary=roots.derived / entry["summary"],
        mapped=roots.derived / entry["mapped"],
    )
