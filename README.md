# CapSignature – RNA Cap Classifier

Machine-learning-based classification of RNA 5' cap modifications from Oxford Nanopore
direct-RNA sequencing signals.

## About

RNAs with defined 5' ends – `m7G` cap, `NAD` cap, `FAD` cap, 5' triphosphate (`PPP`) and
5' monophosphate (`P`) – were sequenced with Oxford Nanopore direct-RNA sequencing
(RNA004 chemistry). The cap passes through the pore as part of the molecule and should leave
a characteristic trace in the raw ionic-current signal. The goal of this project is to learn
that "signature" with machine learning and predict the cap type of individual reads.

This repository is part of a bachelor thesis. The raw data (pod5 signals, basecalls,
alignments) is not part of the repository.

## Setup

Requires [uv](https://docs.astral.sh/uv/). The project uses the newest Python 3.14 release
that uv provides (`.python-version`).

```bash
uv sync
uv run pre-commit install
```

## Data

The data is not part of the repository. All work happens on the server sauron; the data
folders there are configured in [`config/data_paths.toml`](config/data_paths.toml) and
resolved by `capsignature.config`. `capsig-data` keeps checksum manifests and makes
verified copies (e.g. on a backup disk). See [`docs/data_access.md`](docs/data_access.md).

## Development

- Lint: `uv run ruff check .` – also runs as a pre-commit hook and in CI.
- Tests: `uv run pytest` – also run in CI.
- Every module, class and function needs a Google-style docstring.
- Commit messages follow `Area: What was done`.

## License

Apache License 2.0 – see [LICENSE](LICENSE) and [CITATION.cff](CITATION.cff).
