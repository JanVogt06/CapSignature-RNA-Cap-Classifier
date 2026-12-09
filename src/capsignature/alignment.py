"""Helpers to interpret read alignments against the construct references.

The functions work on plain CIGAR tuples (as returned by ``pysam.AlignedSegment.cigartuples``)
so they can be tested without BAM files.
"""

from collections.abc import Sequence

# CIGAR operation codes as used by pysam / the SAM specification.
_CONSUMES_BOTH = {0, 7, 8}  # M, =, X
_CONSUMES_QUERY = {1, 4}  # I, S
_CONSUMES_REF = {2, 3}  # D, N


def query_bases_before(
    cigartuples: Sequence[tuple[int, int]], reference_start: int, target: int
) -> int | None:
    """Count the read bases that lie before a reference position.

    Used to measure how far a read reaches towards the 5' end of a construct: with
    ``target`` = first position of the construct body, a complete read has as many bases
    before it as the reference has before the body (e.g. 10 = ``A`` + 9N).

    Soft-clipped bases count as read bases. If the target position is deleted in the read,
    the bases before the next aligned read base are counted. If the alignment starts after
    the target, the result is negative: the number of read bases before the first aligned
    base minus the reference bases between target and alignment start.

    Args:
        cigartuples: CIGAR as ``(operation, length)`` tuples in pysam's encoding.
        reference_start: 0-based reference position of the first aligned base.
        target: 0-based reference position to measure against.

    Returns:
        The number of read bases before ``target`` (may be negative), or ``None`` if the
        alignment ends before ``target``.

    Raises:
        ValueError: If the CIGAR contains an unknown operation code.
    """
    query_pos = 0
    ref_pos = reference_start
    leading = None  # read bases before the first aligned base
    for op, length in cigartuples:
        if op in _CONSUMES_BOTH:
            if leading is None:
                leading = query_pos
                if target < ref_pos:
                    return leading - (ref_pos - target)
            if ref_pos <= target < ref_pos + length:
                return query_pos + (target - ref_pos)
            query_pos += length
            ref_pos += length
        elif op in _CONSUMES_QUERY:
            query_pos += length
        elif op in _CONSUMES_REF:
            if ref_pos <= target < ref_pos + length:
                return query_pos
            ref_pos += length
        elif op not in {5, 6}:  # H and P consume nothing
            raise ValueError(f"Unknown CIGAR operation code: {op}")
    return None


def bin_bases_before(value: int) -> str:
    """Assign a 5'-completeness value to a coarse, human-readable bin.

    Args:
        value: Read bases before the construct body, see :func:`query_bases_before`.

    Returns:
        One of ``">= 13"``, ``"8-12"``, ``"5-7"``, ``"1-4"``, ``"-10-0"``, ``"< -10"``.
    """
    if value >= 13:
        return ">= 13"
    if value >= 8:
        return "8-12"
    if value >= 5:
        return "5-7"
    if value >= 1:
        return "1-4"
    if value >= -10:
        return "-10-0"
    return "< -10"


BASES_BEFORE_BINS = [">= 13", "8-12", "5-7", "1-4", "-10-0", "< -10"]
"""Bin labels of :func:`bin_bases_before`, ordered from complete to truncated."""
