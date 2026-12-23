"""One overall progress bar for work on many files, measured in bytes."""

import sys
import threading
import time
from typing import TextIO

_BAR_WIDTH = 24
_REFRESH_SECONDS = 0.2


class ProgressBar:
    """Progress of all files together, safe to update from several threads.

    In a terminal one line is redrawn in place. If the output goes to a file or a pipe, a
    plain line is printed for every 10 % instead.
    """

    def __init__(self, total_bytes: int, total_files: int, stream: TextIO | None = None) -> None:
        """Create the bar; nothing is printed before the first update.

        Args:
            total_bytes: Size of all files together.
            total_files: Number of files.
            stream: Where to print. ``None`` uses the current standard output.
        """
        self.total_bytes = total_bytes
        self.total_files = total_files
        self.done_bytes = 0
        self.done_files = 0
        self._stream = stream or sys.stdout
        self._in_place = self._stream.isatty()
        self._start = time.monotonic()
        self._last_draw = 0.0
        self._last_step = 0
        self._lock = threading.Lock()

    def advance(self, count: int) -> None:
        """Report that more bytes were processed.

        Args:
            count: Number of bytes processed since the last call.
        """
        with self._lock:
            self.done_bytes += count
            self._refresh()

    def finish_file(self) -> None:
        """Report that one file is complete."""
        with self._lock:
            self.done_files += 1
            self._refresh(force=self.done_files == self.total_files)

    def line(self) -> str:
        """Format the current state.

        Returns:
            Bar, percentage, amount of data, number of files, speed and remaining time.
        """
        fraction = min(self.done_bytes / self.total_bytes, 1.0) if self.total_bytes else 1.0
        filled = int(fraction * _BAR_WIDTH)
        speed = self.done_bytes / max(time.monotonic() - self._start, 1e-9)
        left = max(self.total_bytes - self.done_bytes, 0) / speed if speed else 0.0
        return (
            f"  [{'#' * filled}{'.' * (_BAR_WIDTH - filled)}] {fraction:4.0%}"
            f"  {self.done_bytes / 1e9:.1f}/{self.total_bytes / 1e9:.1f} GB"
            f"  {self.done_files}/{self.total_files} files"
            f"  {speed / 1e6:.0f} MB/s  {left // 60:.0f}:{left % 60:02.0f} left"
        )

    def _refresh(self, force: bool = False) -> None:
        """Print the current state if it is time to do so.

        Args:
            force: Print in any case and end the line, used for the final state.
        """
        if self._in_place:
            now = time.monotonic()
            if force or now - self._last_draw >= _REFRESH_SECONDS:
                self._last_draw = now
                end = "\n" if force else ""
                print(f"\r{self.line()}\x1b[K", end=end, file=self._stream, flush=True)
            return
        step = 10 * self.done_bytes // self.total_bytes if self.total_bytes else 10
        if force or step > self._last_step:
            self._last_step = step
            print(self.line(), file=self._stream, flush=True)
