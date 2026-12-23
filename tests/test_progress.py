"""Tests for the overall progress bar."""

import io
from concurrent.futures import ThreadPoolExecutor

from capsignature.progress import ProgressBar


class Terminal(io.StringIO):
    """Text buffer that claims to be a terminal."""

    def isatty(self) -> bool:
        """Report a terminal.

        Returns:
            Always ``True``.
        """
        return True


def test_plain_output_prints_a_line_per_ten_percent() -> None:
    """Without a terminal the progress is printed at most once per 10 %, in order."""
    out = io.StringIO()
    bar = ProgressBar(total_bytes=1000, total_files=2, stream=out)
    for _ in range(1000):
        bar.advance(1)
    bar.finish_file()
    bar.finish_file()
    percent = [int(line.split("]")[1].split("%")[0]) for line in out.getvalue().splitlines()]
    assert percent == [*range(10, 101, 10), 100]
    assert "2/2 files" in out.getvalue().splitlines()[-1]


def test_terminal_output_redraws_one_line() -> None:
    """In a terminal the line is redrawn in place and ended once at the end."""
    out = Terminal()
    bar = ProgressBar(total_bytes=10, total_files=1, stream=out)
    bar.advance(5)
    bar.advance(5)
    bar.finish_file()
    assert out.getvalue().startswith("\r")
    assert out.getvalue().count("\n") == 1


def test_updates_from_several_threads_are_not_lost() -> None:
    """Parallel updates add up to the exact total."""
    bar = ProgressBar(total_bytes=80_000, total_files=1, stream=io.StringIO())
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(bar.advance, [1] * 80_000))
    assert bar.done_bytes == 80_000


def test_empty_files_count_as_complete() -> None:
    """Files without content do not cause a division by zero."""
    out = io.StringIO()
    bar = ProgressBar(total_bytes=0, total_files=1, stream=out)
    bar.finish_file()
    assert "100%" in out.getvalue()
