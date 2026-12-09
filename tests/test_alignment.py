"""Tests for :mod:`capsignature.alignment`."""

import pytest

from capsignature.alignment import BASES_BEFORE_BINS, bin_bases_before, query_bases_before

M, I, D, S, H = 0, 1, 2, 4, 5  # noqa: E741 - CIGAR letters


def test_full_length_read_counts_bases_before_target():
    """A read aligned from position 0 has exactly ``target`` bases before it."""
    assert query_bases_before([(M, 110)], 0, 10) == 10


def test_soft_clip_counts_as_read_bases():
    """Soft-clipped bases at the start are part of the read."""
    assert query_bases_before([(S, 3), (M, 100)], 5, 10) == 8


def test_alignment_starting_after_target_is_negative():
    """A read starting behind the target gets a negative value."""
    assert query_bases_before([(M, 90)], 20, 10) == -10
    assert query_bases_before([(S, 2), (M, 90)], 15, 10) == -3


def test_insertion_and_deletion_before_target():
    """Insertions add read bases, deletions remove them."""
    assert query_bases_before([(M, 4), (I, 2), (M, 100)], 0, 10) == 12
    assert query_bases_before([(M, 4), (D, 2), (M, 100)], 0, 10) == 8


def test_target_inside_deletion_uses_next_read_base():
    """A deleted target position counts the bases before the next aligned base."""
    assert query_bases_before([(M, 9), (D, 3), (M, 100)], 0, 10) == 9


def test_alignment_ending_before_target_returns_none():
    """Alignments that never reach the target give ``None``."""
    assert query_bases_before([(M, 5)], 0, 10) is None


def test_hard_clip_is_ignored():
    """Hard clips are not part of the stored read sequence."""
    assert query_bases_before([(H, 5), (M, 100)], 0, 10) == 10


def test_unknown_operation_raises():
    """Invalid CIGAR codes are rejected."""
    with pytest.raises(ValueError, match="Unknown CIGAR"):
        query_bases_before([(42, 1)], 0, 10)


@pytest.mark.parametrize(
    ("value", "label"),
    [(20, ">= 13"), (13, ">= 13"), (12, "8-12"), (5, "5-7"), (1, "1-4"), (0, "-10-0"),
     (-10, "-10-0"), (-11, "< -10")],
)
def test_bins(value, label):
    """Bin boundaries match the documented labels."""
    assert bin_bases_before(value) == label
    assert label in BASES_BEFORE_BINS
