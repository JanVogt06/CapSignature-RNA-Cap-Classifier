"""One-dimensional ResNets that classify the cap from the end of the raw signal.

The networks follow the ResNet family of He et al. (2016) with depths 18, 34, 50, 101 and
152, but use 1D convolutions on the signal instead of 2D convolutions on an image. The first
layer does not shorten the signal, because the input is only a few hundred samples long.
"""

from torch import Tensor, nn


class BasicBlock(nn.Module):
    """Two convolutions with a shortcut, used by ResNet-18 and ResNet-34."""

    expansion = 1

    def __init__(self, in_channels: int, channels: int, stride: int) -> None:
        """Create the block.

        Args:
            in_channels: Number of input channels.
            channels: Number of channels inside the block (= output channels).
            stride: Step of the first convolution; 2 halves the signal length.
        """
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv1d(in_channels, channels, 3, stride, padding=1, bias=False),
            nn.BatchNorm1d(channels),
            nn.ReLU(inplace=True),
            nn.Conv1d(channels, channels, 3, padding=1, bias=False),
            nn.BatchNorm1d(channels),
        )
        self.shortcut = _shortcut(in_channels, channels, stride)
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x: Tensor) -> Tensor:
        """Apply the block.

        Args:
            x: Input of shape (batch, in_channels, length).

        Returns:
            Output of shape (batch, channels, length / stride).
        """
        return self.relu(self.body(x) + self.shortcut(x))


class Bottleneck(nn.Module):
    """Three convolutions (1, 3, 1) with a shortcut, used by ResNet-50, -101 and -152."""

    expansion = 4

    def __init__(self, in_channels: int, channels: int, stride: int) -> None:
        """Create the block.

        Args:
            in_channels: Number of input channels.
            channels: Number of channels in the middle; the output has four times as many.
            stride: Step of the middle convolution; 2 halves the signal length.
        """
        super().__init__()
        out_channels = channels * self.expansion
        self.body = nn.Sequential(
            nn.Conv1d(in_channels, channels, 1, bias=False),
            nn.BatchNorm1d(channels),
            nn.ReLU(inplace=True),
            nn.Conv1d(channels, channels, 3, stride, padding=1, bias=False),
            nn.BatchNorm1d(channels),
            nn.ReLU(inplace=True),
            nn.Conv1d(channels, out_channels, 1, bias=False),
            nn.BatchNorm1d(out_channels),
        )
        self.shortcut = _shortcut(in_channels, out_channels, stride)
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x: Tensor) -> Tensor:
        """Apply the block.

        Args:
            x: Input of shape (batch, in_channels, length).

        Returns:
            Output of shape (batch, 4 * channels, length / stride).
        """
        return self.relu(self.body(x) + self.shortcut(x))


def _shortcut(in_channels: int, out_channels: int, stride: int) -> nn.Module:
    """Build the shortcut of a block.

    Args:
        in_channels: Channels entering the block.
        out_channels: Channels leaving the block.
        stride: Step of the block.

    Returns:
        The identity if the shape stays the same, otherwise a 1x1 convolution that matches it.
    """
    if stride == 1 and in_channels == out_channels:
        return nn.Identity()
    return nn.Sequential(
        nn.Conv1d(in_channels, out_channels, 1, stride, bias=False),
        nn.BatchNorm1d(out_channels),
    )


LAYOUTS = {
    18: (BasicBlock, (2, 2, 2, 2)),
    34: (BasicBlock, (3, 4, 6, 3)),
    50: (Bottleneck, (3, 4, 6, 3)),
    101: (Bottleneck, (3, 4, 23, 3)),
    152: (Bottleneck, (3, 8, 36, 3)),
}
"""Block type and number of blocks in the four stages for every ResNet depth."""


class ResNet1d(nn.Module):
    """A 1D ResNet that turns one signal window into scores for every class."""

    def __init__(self, depth: int, classes: int, dropout: float = 0.3) -> None:
        """Create the network.

        Args:
            depth: Number of layers, one of 18, 34, 50, 101 or 152.
            classes: Number of output classes.
            dropout: Share of features set to zero before the last layer during training.

        Raises:
            ValueError: If ``depth`` is not one of the known depths.
        """
        super().__init__()
        if depth not in LAYOUTS:
            raise ValueError(f"unknown depth {depth}, choose one of {sorted(LAYOUTS)}")
        block, counts = LAYOUTS[depth]
        layers: list[nn.Module] = [
            nn.Conv1d(1, 64, 7, padding=3, bias=False),
            nn.BatchNorm1d(64),
            nn.ReLU(inplace=True),
        ]
        in_channels = 64
        for stage, (channels, count) in enumerate(zip((64, 128, 256, 512), counts, strict=True)):
            for index in range(count):
                stride = 2 if stage > 0 and index == 0 else 1
                layers.append(block(in_channels, channels, stride))
                in_channels = channels * block.expansion
        self.features = nn.Sequential(*layers)
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool1d(1),
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(in_channels, classes),
        )

    def forward(self, x: Tensor) -> Tensor:
        """Compute the class scores.

        Args:
            x: Signal windows of shape (batch, length) or (batch, 1, length).

        Returns:
            Scores (logits) of shape (batch, classes).
        """
        if x.dim() == 2:
            x = x.unsqueeze(1)
        return self.head(self.features(x))
