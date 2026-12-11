"""Helpers to connect basecalled bases with the raw nanopore signal.

dorado stores in each BAM record where the basecalled part of the signal starts (``ts`` tag)
and a *move table* (``mv`` tag). The move table is a list of 0/1 values, one per block of
``stride`` signal samples: a 1 marks the block in which a new base starts. The first entry of
the ``mv`` tag is the stride itself.

For direct RNA the molecule enters the pore with its 3' end first, so the signal (and the
move table) runs from 3' to 5', while the read sequence in the BAM is written 5' to 3'.
The last base in signal order is therefore the first base of the read sequence.
"""

from collections.abc import Sequence

import numpy as np


def base_starts(move_tag: Sequence[int], trimmed_samples: int) -> np.ndarray:
    """Return the signal position at which each basecalled base starts.

    Args:
        move_tag: Content of the ``mv`` tag: the stride followed by the 0/1 move table.
        trimmed_samples: Content of the ``ts`` tag: number of signal samples before the
            basecalled part (adapter).

    Returns:
        Sample index of the start of every base, in signal order (3' to 5' for RNA).

    Raises:
        ValueError: If the tag is empty or the stride is not positive.
    """
    moves = np.asarray(move_tag, dtype=np.int64)
    if moves.size == 0 or moves[0] <= 0:
        raise ValueError("Move tag must start with a positive stride.")
    stride = moves[0]
    return trimmed_samples + stride * np.flatnonzero(moves[1:])


def move_table_end(move_tag: Sequence[int], trimmed_samples: int) -> int:
    """Return the signal position right after the last block of the move table.

    Args:
        move_tag: Content of the ``mv`` tag: the stride followed by the 0/1 move table.
        trimmed_samples: Content of the ``ts`` tag.

    Returns:
        Sample index where the part of the signal covered by the move table ends.

    Raises:
        ValueError: If the tag is empty or the stride is not positive.
    """
    moves = np.asarray(move_tag, dtype=np.int64)
    if moves.size == 0 or moves[0] <= 0:
        raise ValueError("Move tag must start with a positive stride.")
    return int(trimmed_samples + moves[0] * (moves.size - 1))


def samples_after_last_base(
    move_tag: Sequence[int], trimmed_samples: int, num_samples: int
) -> int:
    """Count the signal samples from the start of the last basecalled base to the read end.

    For RNA the last base in signal order is the most 5' base that was basecalled, so this
    is the part of the signal in which the 5' end (and the cap) must be found, together with
    the last basecalled base itself.

    Args:
        move_tag: Content of the ``mv`` tag.
        trimmed_samples: Content of the ``ts`` tag.
        num_samples: Content of the ``ns`` tag: total number of samples of the read.

    Returns:
        Number of samples from the start of the last base to the end of the signal.

    Raises:
        ValueError: If the move table contains no base.
    """
    starts = base_starts(move_tag, trimmed_samples)
    if starts.size == 0:
        raise ValueError("Move table contains no base.")
    return int(num_samples - starts[-1])
