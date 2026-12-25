"""Tests for :mod:`capsignature.reads` with small BAM and pod5 files made on the fly."""

import array
import datetime
import uuid
from pathlib import Path

import numpy as np
import pod5
import pysam
import pytest

from capsignature.reads import (
    collect_end_durations,
    collect_read_stats,
    collect_reads,
    load_signal_ends,
    read_timing,
)

CONTIG = "seq"
READ_IDS = [str(uuid.UUID(int=number)) for number in range(1, 4)]
LENGTHS = [50, 8, 30]


@pytest.fixture
def bam_path(tmp_path: Path) -> Path:
    """Write an indexed BAM with one good read and one read per exclusion reason.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        Path of the BAM file.
    """
    path = tmp_path / "reads.bam"
    header = {"HD": {"VN": "1.6", "SO": "coordinate"}, "SQ": [{"SN": CONTIG, "LN": 40}]}
    cases = [("good", 0, 60, 8, False), ("reverse", 16, 60, 8, False),
             ("supplementary", 2048, 60, 8, False), ("low_mapq", 0, 19, 8, False),
             ("split", 0, 60, 8, True), ("ends_before_body", 0, 60, 0, False)]
    with pysam.AlignmentFile(str(path), "wb", header=header) as bam:
        for name, flag, mapq, start, split in sorted(cases, key=lambda case: case[3]):
            read = pysam.AlignedSegment(bam.header)
            read.query_name, read.flag, read.mapping_quality = name, flag, mapq
            read.reference_id, read.reference_start = 0, start
            read.query_sequence = "ACGTACGT"
            read.cigartuples = [(0, 8)]
            read.set_tags([("fn", "a.pod5"), ("ts", 100), ("ns", 145), ("sm", 81.0),
                           ("sd", 17.0), ("sv", "pa"), ("qs", 12.0), ("pt", 9)])
            read.set_tag("mv", array.array("b", [6, 1, 0, 1]))
            if split:
                read.set_tag("pi", "parent")
            bam.write(read)
    pysam.index(str(path))
    return path


@pytest.fixture
def pod5_path(tmp_path: Path) -> Path:
    """Write a pod5 file with three reads whose raw signal counts up from 0.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        Path of the pod5 file.
    """
    now = datetime.datetime.now(datetime.UTC)
    run_info = pod5.RunInfo(
        acquisition_id="run", acquisition_start_time=now, adc_max=4095, adc_min=-4096,
        context_tags={}, experiment_name="", flow_cell_id="", flow_cell_product_code="",
        protocol_name="", protocol_run_id="", protocol_start_time=now, sample_id="",
        sample_rate=4000, sequencing_kit="", sequencer_position="", sequencer_position_type="",
        software="", system_name="", system_type="", tracking_id={},
    )
    path = tmp_path / "reads.pod5"
    with pod5.Writer(path) as writer:
        for number, (read_id, length) in enumerate(zip(READ_IDS, LENGTHS, strict=True)):
            writer.add_read(pod5.Read(
                read_id=uuid.UUID(read_id), pore=pod5.Pore(number + 1, 1, "not_set"),
                calibration=pod5.Calibration(offset=0.0, scale=2.0), read_number=number,
                start_sample=1000 * number, median_before=190.0 + number,
                end_reason=pod5.EndReason(pod5.EndReasonEnum.SIGNAL_POSITIVE, False),
                run_info=run_info, signal=np.arange(length, dtype=np.int16),
            ))
    return path


def test_collect_reads_keeps_only_reliable_reads(bam_path: Path):
    """Only the primary, forward, well mapped, unsplit read over the body start is kept."""
    reads = collect_reads(bam_path, CONTIG, body_start=10)
    assert reads["read_id"].tolist() == ["good"]
    read = reads.iloc[0]
    assert read["bases_before"] == 2
    assert (read["ts"], read["ns"], read["polya_start"]) == (100, 145, -1)
    np.testing.assert_array_equal(read["mv"], [6, 1, 0, 1])


def test_collect_end_durations(bam_path: Path):
    """The time runs from the anchor base to the read end, only for reliable reads."""
    # The good read starts at position 8. Its two signal bases start at samples 100 and 112,
    # the later one is the first base of the read.
    assert collect_end_durations(bam_path, CONTIG, anchor=8).tolist() == [145 - 112]
    assert collect_end_durations(bam_path, CONTIG, anchor=9).tolist() == [145 - 100]


def test_collect_end_durations_needs_aligned_anchor(bam_path: Path):
    """Reads whose alignment starts after the anchor base are left out."""
    # Only "ends_before_body" covers position 1, the good read starts at position 8.
    assert collect_end_durations(bam_path, CONTIG, anchor=1).tolist() == [145 - 100]


def test_collect_read_stats_covers_all_primary_reads(bam_path: Path):
    """Every primary record is listed; the reverse read has no 5' completeness."""
    stats = collect_read_stats(bam_path, CONTIG, body_start=10)
    assert len(stats) == 5  # all but the supplementary record
    assert stats["polya"].tolist() == [9] * 5
    assert stats["missing"].isna().sum() == 2  # reverse, and ends before the body
    assert set(stats["missing"].dropna()) == {8}


def test_load_signal_ends_follows_requested_order(pod5_path: Path):
    """Rows follow the given ids, are end-aligned in pA and padded with NaN."""
    order = [READ_IDS[2], READ_IDS[1]]
    ends, lengths, open_pore = load_signal_ends(pod5_path, order, window=10)
    np.testing.assert_allclose(ends[0], 2.0 * np.arange(20, 30))
    assert np.isnan(ends[1, :2]).all()
    np.testing.assert_allclose(ends[1, 2:], 2.0 * np.arange(8))
    assert lengths.tolist() == [30, 8]
    assert open_pore.tolist() == [192.0, 191.0]


def test_load_signal_ends_reports_missing_reads(pod5_path: Path):
    """A read id that is not in the file is an error, not a silent gap."""
    with pytest.raises(ValueError, match="1 reads not found"):
        load_signal_ends(pod5_path, [READ_IDS[0], str(uuid.UUID(int=99))], window=10)


def test_read_timing(pod5_path: Path):
    """Channel, number, start and length of every read are listed."""
    table = read_timing(pod5_path)
    assert table["channel"].tolist() == [1, 2, 3]
    assert table["read_number"].tolist() == [0, 1, 2]
    assert table["start"].tolist() == [0, 1000, 2000]
    assert table["length"].tolist() == LENGTHS
