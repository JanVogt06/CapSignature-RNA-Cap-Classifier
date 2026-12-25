"""Tests for :mod:`capsignature.model` and :mod:`capsignature.training`."""

import numpy as np
import pytest
import torch

from capsignature.model import LAYOUTS, ResNet1d
from capsignature.training import (
    accuracy_per_rna,
    draw_reads,
    predict,
    sample_weights,
    train_model,
)


@pytest.mark.parametrize("depth", sorted(LAYOUTS))
def test_resnet_gives_one_score_per_class(depth: int):
    """Every depth turns a batch of windows into a score per class."""
    model = ResNet1d(depth, classes=4).eval()
    with torch.no_grad():
        assert model(torch.randn(2, 300)).shape == (2, 4)


def test_deeper_resnets_have_more_parameters():
    """The number of parameters grows with the depth."""
    sizes = [sum(p.numel() for p in ResNet1d(depth, 4).parameters()) for depth in sorted(LAYOUTS)]
    assert sizes == sorted(sizes)


def test_unknown_depth_is_refused():
    """Only the five standard depths exist."""
    with pytest.raises(ValueError, match="unknown depth"):
        ResNet1d(20, 4)


def test_sample_weights_balance_caps_and_rnas():
    """Each cap gets the same total weight, split equally between its RNAs."""
    rna_of_read = [0, 0, 0, 1, 2, 2]
    weights = sample_weights(rna_of_read, ["a", "a", "b"])
    totals = [weights[np.array(rna_of_read) == rna].sum() for rna in range(3)]
    assert totals[0] == pytest.approx(totals[1])
    assert totals[2] == pytest.approx(totals[0] + totals[1])
    assert weights.mean() == pytest.approx(1)


def test_training_learns_a_simple_difference():
    """Two classes that differ in their level are told apart after a short training."""
    torch.manual_seed(0)
    labels = torch.arange(400) % 2
    signals = torch.randn(400, 64) * 0.3 + labels[:, None].float()
    weights = torch.ones(400)
    rows = torch.arange(400)
    model = ResNet1d(18, classes=2)
    history = train_model(model, signals, labels, weights, rows[:300], rows[300:],
                          epoch_reads=600, batch_size=64, max_epochs=3)
    assert len(history) <= 3
    assert (predict(model, signals, rows[300:]) == labels[300:].numpy()).mean() > 0.9


def test_accuracy_per_rna_counts_every_rna():
    """Reads are grouped by their RNA, not by their class."""
    labels = torch.tensor([0, 0, 1, 1])
    table = accuracy_per_rna(np.array([0, 1, 1, 1]), labels, torch.arange(4),
                             np.array([0, 0, 1, 1]))
    assert table["reads"].tolist() == [2, 2]
    assert table["accuracy"].tolist() == [0.5, 1.0]


def test_draw_reads_follows_the_weights():
    """A row with ten times the weight is drawn about ten times as often."""
    rows = torch.tensor([5, 7])
    drawn = draw_reads(rows, torch.tensor([1.0, 9.0]), 10_000,
                       torch.Generator().manual_seed(0))
    assert set(drawn.tolist()) == {5, 7}
    assert (drawn == 7).float().mean() == pytest.approx(0.9, abs=0.02)


def test_draw_reads_can_reach_neighbouring_rows_of_low_weight():
    """Rows of low weight next to a heavy row are not skipped by rounding.

    With single-precision random numbers only every tenth of these rows could be drawn, so
    two neighbouring rows would never both appear.
    """
    rows = torch.arange(2_000_001)
    weights = torch.ones(len(rows))
    weights[-1] = 1.6e8
    drawn = draw_reads(rows, weights, 2_000_000, torch.Generator().manual_seed(0)).unique()
    assert (drawn[:-1].diff() == 1).any()
