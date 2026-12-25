"""Load reads of a run in bulk: BAM records, raw signal ends and pore timing.

Every function handles one independent piece of a run (one construct or one pod5 file) and
lives at module level, so the pieces can be processed in parallel with
:class:`concurrent.futures.ProcessPoolExecutor`.
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd
import pod5
import pysam

from capsignature.alignment import query_bases_before
from capsignature.signal import base_starts


def _is_reliable(read: pysam.AlignedSegment, min_mapq: int) -> bool:
    """Check whether a record has a reliable cap label and its own signal.

    Args:
        read: BAM record with the dorado tags.
        min_mapq: Lowest mapping quality to keep.

    Returns:
        True for primary forward-strand alignments with a mapping quality of at least
        ``min_mapq`` that are not a part of a split read (``pi`` tag).
    """
    return not (read.is_secondary or read.is_supplementary or read.is_reverse
                or read.mapping_quality < min_mapq or read.has_tag("pi"))


def collect_reads(
    bam_path: Path, contig: str, body_start: int, min_mapq: int = 20
) -> pd.DataFrame:
    """Collect all reads that are clearly assigned to one construct.

    Kept are primary forward-strand alignments with a mapping quality of at least
    ``min_mapq`` that reach the construct body. Parts of split reads (``pi`` tag) are left
    out, because their signal positions refer to the unsplit parent read.

    Args:
        bam_path: Indexed BAM with the dorado tags.
        contig: Name of the construct in the reference.
        body_start: 0-based reference position of the first base of the construct body.
        min_mapq: Lowest mapping quality to keep.

    Returns:
        One row per read with the read id, the pod5 file, the dorado signal tags (``ts``,
        ``ns``, ``mv``, ``sm``, ``sd``, ``sv``), start and end of the poly(A) tail in the
        signal (-1 if not found), the sequence and the number of bases before the body.
    """
    rows = []
    with pysam.AlignmentFile(str(bam_path), threads=8) as bam:
        for read in bam.fetch(contig):
            if not _is_reliable(read, min_mapq):
                continue
            bases_before = query_bases_before(read.cigartuples, read.reference_start, body_start)
            if bases_before is None:
                continue
            polya = read.get_tag("pa") if read.has_tag("pa") else (-1, -1, -1)
            rows.append((
                read.query_name, contig, read.get_tag("fn"), read.get_tag("ts"),
                read.get_tag("ns"), np.array(read.get_tag("mv"), dtype=np.int8),
                read.get_tag("sm"), read.get_tag("sd"), read.get_tag("sv"),
                polya[1], polya[2], read.query_sequence, bases_before,
            ))
    return pd.DataFrame(rows, columns=[
        "read_id", "contig", "file", "ts", "ns", "mv", "sm", "sd", "sv",
        "polya_start", "polya_end", "sequence", "bases_before",
    ])


def collect_end_durations(
    bam_path: Path, contig: str, anchor: int, min_mapq: int = 20
) -> np.ndarray:
    """Measure how long the last part of each RNA takes, from a fixed base to the read end.

    The same reads as in :func:`collect_reads` are used, as long as the anchor base lies
    inside the alignment.

    Args:
        bam_path: Indexed BAM with the dorado tags.
        contig: Name of the construct in the reference.
        anchor: 0-based reference position of the base where the measurement starts.
        min_mapq: Lowest mapping quality to keep.

    Returns:
        Number of signal samples from the start of the anchor base to the end of the read,
        one value per read.
    """
    durations = []
    with pysam.AlignmentFile(str(bam_path), threads=8) as bam:
        for read in bam.fetch(contig):
            if not _is_reliable(read, min_mapq) or read.reference_start > anchor:
                continue
            index = query_bases_before(read.cigartuples, read.reference_start, anchor)
            if index is None:
                continue
            starts = base_starts(read.get_tag("mv"), read.get_tag("ts"))
            # The signal runs 3' to 5', the read sequence 5' to 3'.
            durations.append(read.get_tag("ns") - starts[len(starts) - 1 - index])
    return np.array(durations, dtype=np.int64)


def collect_read_stats(bam_path: Path, contig: str, body_start: int) -> pd.DataFrame:
    """Collect quality measures of all primary records of one reference sequence.

    Args:
        bam_path: Indexed BAM with the dorado tags.
        contig: Name of the reference sequence, or ``"*"`` for the unmapped reads.
        body_start: 0-based reference position of the first base of the construct body.

    Returns:
        One row per primary record with the mapping quality, the read length, the mean
        q-score, the poly(A) length (NaN if not found) and the number of nucleotides missing
        at the 5' end (0 = complete, NaN for unmapped or reverse-strand reads).
    """
    rows = []
    with pysam.AlignmentFile(str(bam_path), threads=8) as bam:
        for read in bam.fetch(contig):
            if read.is_secondary or read.is_supplementary:
                continue
            before = None
            if not (read.is_unmapped or read.is_reverse):
                before = query_bases_before(read.cigartuples, read.reference_start, body_start)
            polya = read.get_tag("pt") if read.has_tag("pt") else -1
            rows.append((
                read.mapping_quality, read.query_length, read.get_tag("qs"),
                polya if polya > 0 else np.nan,
                np.nan if before is None else body_start - before,
            ))
    return pd.DataFrame(rows, columns=["mapq", "length", "qscore", "polya", "missing"])


def load_signal_ends(
    pod5_path: Path, read_ids: Sequence[str], window: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Load the last samples of the raw signal of many reads from one pod5 file.

    Args:
        pod5_path: File that contains the reads (only read, never changed).
        read_ids: Reads to load.
        window: Number of samples to keep from the end of each read.

    Returns:
        Three arrays in the order of ``read_ids``: the signal ends in pA (one row per read,
        aligned at the read end, NaN in front of reads shorter than ``window``), the signal
        lengths in samples, and the open-pore current measured before each read.

    Raises:
        ValueError: If a read is missing in the file.
    """
    ends = np.full((len(read_ids), window), np.nan, dtype=np.float32)
    lengths = np.zeros(len(read_ids), dtype=np.int64)
    open_pore = np.zeros(len(read_ids), dtype=np.float32)
    row_of = {read_id: row for row, read_id in enumerate(read_ids)}
    with pod5.Reader(pod5_path) as reader:
        for record in reader.reads(selection=list(read_ids), missing_ok=True):
            row = row_of[str(record.read_id)]
            tail = record.signal_pa[-window:]
            ends[row, window - len(tail):] = tail
            lengths[row] = record.num_samples
            open_pore[row] = record.median_before
    if (lengths == 0).any():
        raise ValueError(f"{(lengths == 0).sum()} reads not found in {pod5_path}")
    return ends, lengths, open_pore


def read_timing(pod5_path: Path) -> pd.DataFrame:
    """List when and in which pore channel every read of a pod5 file was measured.

    Args:
        pod5_path: File to read (never changed).

    Returns:
        One row per read with ``channel``, ``read_number``, ``start`` (sample index since the
        start of the run) and ``length`` (samples).
    """
    with pod5.Reader(pod5_path) as reader:
        rows = [
            (record.pore.channel, record.read_number, record.start_sample, record.num_samples)
            for record in reader.reads()
        ]
    return pd.DataFrame(rows, columns=["channel", "read_number", "start", "length"])
