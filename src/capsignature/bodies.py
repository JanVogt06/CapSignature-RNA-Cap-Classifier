"""Compare RNAs that carry the same cap on different bodies.

Every RNA consists of the first base, a start region and the body, a long fixed sequence.
If a signal property depends on the cap, two bodies with the same cap must be similar.
"""

import re
from collections.abc import Mapping, Sequence
from itertools import combinations, permutations
from pathlib import Path

import numpy as np
import pandas as pd
import pysam

LONG_RNA = 150  # RNAs with more nucleotides are the long ones of run 1


def list_rnas(references: Mapping[str, Path], body_start: Mapping[str, int]) -> pd.DataFrame:
    """List all RNAs with a cap from the references of several runs.

    Args:
        references: Reference FASTA of every run (only read, no index is written).
        body_start: 0-based position of the first body base in every run.

    Returns:
        One row per run and RNA with ``run``, ``contig``, ``cap``, ``body`` (same name in all
        runs), ``start region`` (``9N`` if random) and ``RNA`` (long or short). FAD is left
        out, because there are practically no FAD reads.
    """
    rows = []
    for run, path in references.items():
        with pysam.FastxFile(str(path)) as fasta:
            for entry in fasta:
                cap = re.search(r"NAD|PPP|m7G|P(?=-)", entry.name)
                if cap is None:
                    continue
                start = entry.sequence[1:body_start[run]]
                rows.append({
                    "run": run, "contig": entry.name, "cap": cap.group(),
                    "body": re.search(r"seq\d|\d\d(-\d\d){3}", entry.name).group(),
                    "start region": "9N" if "N" in start else start,
                    "RNA": "long" if len(entry.sequence) > LONG_RNA else "short",
                })
    return pd.DataFrame(rows)


def kind_of_rna(bodies: pd.Series, trained: pd.Series) -> pd.Series:
    """Say for every RNA whether a model has seen it, only its body, or neither.

    Args:
        bodies: Body of every RNA (the ``body`` column of :func:`list_rnas`).
        trained: True for every RNA the model was trained on, with the same index.

    Returns:
        ``known`` for trained RNAs, ``known body, other run`` for RNAs whose body was trained
        on in another run, and ``unknown`` for all others, with the same index.
    """
    body_known = bodies.isin(bodies[trained])
    return pd.Series(np.select([trained, body_known], ["known", "known body, other run"],
                               "unknown"), index=bodies.index)


def same_cap_test(values: Sequence[float], caps: Sequence[str]) -> tuple[float, float, float]:
    """Test whether bodies with the same cap are more similar than expected by chance.

    The caps are assigned to the bodies in every possible way. For each assignment the
    difference between two bodies with the same cap is averaged over all such pairs.

    Args:
        values: One measured value per body.
        caps: Cap type of every body.

    Returns:
        The mean same-cap difference of the real caps, its average over all assignments,
        and the share of assignments whose difference is at most as large as the real one.
    """
    assignments = np.array([caps, *set(permutations(caps))])  # row 0: the real caps
    pairs = list(combinations(range(len(values)), 2))
    same = np.array([assignments[:, i] == assignments[:, j] for i, j in pairs])
    difference = np.array([abs(values[i] - values[j]) for i, j in pairs])
    means = (same * difference[:, None]).sum(axis=0) / same.sum(axis=0)
    real, shuffled = means[0], means[1:]
    return float(real), float(shuffled.mean()), float((shuffled <= real + 1e-6).mean())
