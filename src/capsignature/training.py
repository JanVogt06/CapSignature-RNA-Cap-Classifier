"""Train a cap classifier and use it on signal windows.

All signal windows are kept in one tensor (on the GPU if there is one). Training, validation
and test reads are given as row numbers into this tensor, so no data is copied.

The RNAs differ a lot in their number of reads: run 3 alone has 18 million, the smallest RNA
of run 1a has 4 thousand. Every read of an epoch is therefore drawn from a weighted
distribution in which every cap type, and every RNA within a cap type, has the same chance.
The model sees a balanced data set, and over the epochs it still sees all reads.
"""

import copy
import time
from collections.abc import Sequence

import numpy as np
import pandas as pd
import torch
from torch import Tensor, nn


def sample_weights(rna_of_read: Sequence[int], cap_of_rna: Sequence[str]) -> np.ndarray:
    """Weight the reads so that every cap and every RNA of a cap are equally likely.

    Args:
        rna_of_read: Index of the RNA of every read.
        cap_of_rna: Cap type of every RNA, indexed by the RNA index.

    Returns:
        One weight per read; the weights have a mean of 1.
    """
    rna_of_read = np.asarray(rna_of_read)
    cap_of_rna = np.asarray(cap_of_rna)
    rnas, reads_per_rna = np.unique(rna_of_read, return_counts=True)
    caps, rnas_per_cap = np.unique(cap_of_rna[rnas], return_counts=True)
    rna_weight = np.zeros(len(cap_of_rna))
    for rna, count in zip(rnas, reads_per_rna, strict=True):
        cap_rnas = rnas_per_cap[np.searchsorted(caps, cap_of_rna[rna])]
        rna_weight[rna] = 1 / (len(caps) * cap_rnas * count)
    weights = rna_weight[rna_of_read]
    return weights / weights.mean()


def draw_reads(rows: Tensor, weights: Tensor, count: int, generator: torch.Generator) -> Tensor:
    """Draw reads at random, in proportion to their weight.

    Args:
        rows: Rows that may be drawn.
        weights: Weight of every row, in the order of ``rows``.
        count: Number of reads to draw (with replacement).
        generator: Source of the random numbers.

    Returns:
        The drawn rows.
    """
    limits = weights.double().cumsum(0)
    # Double precision: float32 random numbers have only 2**24 steps, so with millions of
    # rows only every n-th row of a low weight could ever be drawn.
    drawn = torch.rand(count, device=rows.device, generator=generator, dtype=torch.float64)
    return rows[torch.searchsorted(limits, drawn * limits[-1]).clamp(max=len(rows) - 1)]


def train_model(
    model: nn.Module,
    signals: Tensor,
    labels: Tensor,
    weights: Tensor,
    train_rows: Tensor,
    val_rows: Tensor,
    epoch_reads: int = 1_000_000,
    batch_size: int = 1024,
    learning_rate: float = 1e-3,
    weight_decay: float = 1e-2,
    max_epochs: int = 100,
    patience: int = 5,
    seed: int = 0,
) -> pd.DataFrame:
    """Train the model until the validation loss stops improving.

    Every epoch draws ``epoch_reads`` reads from the training rows with the given weights.
    The learning rate is halved after every two epochs without improvement, and training
    stops after ``patience`` epochs without improvement. At the end the model holds the
    weights of its best epoch. The initial weights are not touched: seed the random numbers
    before the model is created.

    Args:
        model: The network; it is moved to the device of ``signals``.
        signals: All signal windows, shape (reads, length).
        labels: Class of every read.
        weights: Weight of every read.
        train_rows: Rows the training reads are drawn from.
        val_rows: Rows used to decide when to stop.
        epoch_reads: Number of reads per epoch.
        batch_size: Reads per training step.
        learning_rate: Starting learning rate of AdamW.
        weight_decay: Weight decay of AdamW.
        max_epochs: Highest number of epochs.
        patience: Epochs without improvement before training stops.
        seed: Seed for the drawn reads and for dropout.

    Returns:
        One row per epoch with the mean training loss, the validation loss, the learning rate
        and the duration in seconds.

    Raises:
        ValueError: If the validation loss was never a finite number.
    """
    device = signals.device
    torch.manual_seed(seed)
    generator = torch.Generator(device=device).manual_seed(seed)
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=weight_decay)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, factor=0.5, patience=1)
    best_loss, best_state, waited, history = float("inf"), None, 0, []
    for epoch in range(1, max_epochs + 1):
        start = time.time()
        model.train()
        drawn = draw_reads(train_rows, weights[train_rows], epoch_reads, generator)
        total = torch.zeros((), device=device)
        for batch in drawn.split(batch_size):
            with torch.autocast(device.type, dtype=torch.bfloat16):
                scores = model(signals[batch].float())
            loss = nn.functional.cross_entropy(scores.float(), labels[batch])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += loss.detach() * len(batch)
        val_loss = evaluate_loss(model, signals, labels, weights, val_rows)
        scheduler.step(val_loss)
        history.append({
            "epoch": epoch, "train loss": total.item() / len(drawn), "val loss": val_loss,
            "learning rate": optimizer.param_groups[0]["lr"], "seconds": time.time() - start,
        })
        if val_loss < best_loss:
            best_loss, best_state, waited = val_loss, copy.deepcopy(model.state_dict()), 0
        else:
            waited += 1
            if waited >= patience:
                break
    if best_state is None:
        raise ValueError("the validation loss was never finite, check the input for NaN")
    model.load_state_dict(best_state)
    return pd.DataFrame(history)


@torch.no_grad()
def evaluate_loss(
    model: nn.Module, signals: Tensor, labels: Tensor, weights: Tensor, rows: Tensor,
    batch_size: int = 8192,
) -> float:
    """Compute the weighted cross-entropy of the model on some reads.

    Args:
        model: The trained network.
        signals: All signal windows.
        labels: Class of every read.
        weights: Weight of every read.
        rows: Rows to evaluate.
        batch_size: Reads per step.

    Returns:
        The weighted mean loss.
    """
    model.eval()
    total, weight = 0.0, 0.0
    for batch in rows.split(batch_size):
        with torch.autocast(signals.device.type, dtype=torch.bfloat16):
            scores = model(signals[batch].float())
        losses = nn.functional.cross_entropy(scores.float(), labels[batch], reduction="none")
        total += (losses * weights[batch]).sum().item()
        weight += weights[batch].sum().item()
    return total / weight


@torch.no_grad()
def predict(model: nn.Module, signals: Tensor, rows: Tensor, batch_size: int = 8192) -> np.ndarray:
    """Predict the class of some reads.

    Args:
        model: The trained network.
        signals: All signal windows.
        rows: Rows to classify.
        batch_size: Reads per step.

    Returns:
        The predicted class of every row, in the order of ``rows``.
    """
    model.eval()
    parts = []
    for batch in rows.split(batch_size):
        with torch.autocast(signals.device.type, dtype=torch.bfloat16):
            parts.append(model(signals[batch].float()).argmax(dim=1).cpu())
    return torch.cat(parts).numpy()


def accuracy_per_rna(
    predicted: np.ndarray, labels: Tensor, rows: Tensor, rna_of_read: np.ndarray,
) -> pd.DataFrame:
    """Count how often the model is right, separately for every RNA.

    Args:
        predicted: Predicted class of every row, in the order of ``rows``.
        labels: True class of every read.
        rows: The evaluated rows.
        rna_of_read: Index of the RNA of every read.

    Returns:
        One row per RNA with the number of reads and the share that was classified correctly.
    """
    table = pd.DataFrame({
        "rna": rna_of_read[rows.cpu().numpy()],
        "correct": predicted == labels[rows].cpu().numpy(),
    })
    return table.groupby("rna")["correct"].agg(reads="size", accuracy="mean")
