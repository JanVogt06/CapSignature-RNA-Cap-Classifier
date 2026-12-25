"""Tests for :mod:`capsignature.bodies`."""

from pathlib import Path

import pandas as pd
import pytest

from capsignature.bodies import kind_of_rna, list_rnas, same_cap_test


def test_list_rnas_reads_names_and_start_regions(tmp_path: Path):
    """Cap, body, start region and length class come from the FASTA; FAD and controls do not."""
    fasta = tmp_path / "run.fa"
    fasta.write_text(
        ">P-G_30-30-10-30_gc\nGGCACG" + "A" * 200 + "\n>seq4_PPP-A_9N\nANNNNN" + "C" * 90
        + "\n>seq2_FAD-A\nAGCACGCC\n>Enolase_control\nACGTACGT\n")
    rnas = list_rnas({"run": fasta}, {"run": 6})
    assert rnas["cap"].tolist() == ["P", "PPP"]
    assert rnas["body"].tolist() == ["30-30-10-30", "seq4"]
    assert rnas["start region"].tolist() == ["GCACG", "9N"]
    assert rnas["RNA"].tolist() == ["long", "short"]


def test_same_cap_test_similar_pairs():
    """Equal values within a cap: only one of the three possible pairings is as good."""
    real, mean, share = same_cap_test([1.0, 1.0, 5.0, 5.0], ["a", "a", "b", "b"])
    assert real == 0
    assert mean == pytest.approx(8 / 3)
    assert share == pytest.approx(1 / 3)


def test_same_cap_test_different_pairs():
    """If the caps do not fit at all, every assignment is at least as good."""
    real, _, share = same_cap_test([1.0, 5.0, 1.0, 5.0], ["a", "a", "b", "b"])
    assert real == 4
    assert share == 1


def test_kind_of_rna_separates_known_bodies_from_unknown_ones():
    """The same body in another run is not counted as unknown."""
    bodies = pd.Series(["seq1", "seq1", "seq6"], index=[3, 4, 5])
    trained = pd.Series([True, False, False], index=[3, 4, 5])
    kinds = kind_of_rna(bodies, trained)
    assert kinds.tolist() == ["known", "known body, other run", "unknown"]
    assert kinds.index.tolist() == [3, 4, 5]
