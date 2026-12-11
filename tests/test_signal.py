"""Tests for :mod:`capsignature.signal`."""

import numpy as np
import pytest

from capsignature.signal import base_starts, move_table_end, samples_after_last_base

# Stride 6, three bases starting in blocks 0, 2 and 5 of a 7-block table.
MOVES = [6, 1, 0, 1, 0, 0, 1, 0]


def test_base_starts_uses_stride_and_offset():
    """Each 1 in the table marks a base start, shifted by the trimmed samples."""
    np.testing.assert_array_equal(base_starts(MOVES, 100), [100, 112, 130])


def test_move_table_end():
    """The table covers stride * number of blocks samples after the offset."""
    assert move_table_end(MOVES, 100) == 100 + 6 * 7


def test_samples_after_last_base():
    """Samples from the last base start to the read end."""
    assert samples_after_last_base(MOVES, 100, 145) == 15


def test_invalid_stride_raises():
    """An empty tag or a non-positive stride is rejected."""
    with pytest.raises(ValueError, match="stride"):
        base_starts([], 0)
    with pytest.raises(ValueError, match="stride"):
        move_table_end([0, 1], 0)


def test_no_base_raises():
    """A table without any 1 has no last base."""
    with pytest.raises(ValueError, match="no base"):
        samples_after_last_base([6, 0, 0], 0, 20)
