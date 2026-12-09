# Data access and backup

All work happens directly on the server `sauron`. The repository lives in
`/data/fass5/students/ba_jan_vogt/CapSignature-RNA-Cap-Classifier`; code, notebooks and
results are created there.

## Folders

[`config/data_paths.toml`](../config/data_paths.toml) holds all data locations:

| Key | Path | Content |
|---|---|---|
| `raw` | `/data/fass5/reads/ont/rna_cap_rp4_hoefer_js` | original sequencing data of all runs, **read-only** |
| `derived` | `/data/fass5/students/ba_jan_vogt/data` | everything we produce (basecalls, mappings, ...) |
| `manifests` | `/data/fass5/students/ba_jan_vogt/manifests` | checksum manifests of `raw` and `derived` |
| `backup` | `/data/fass5/029/ba_jan_vogt` | backup copy of `raw`, `derived` and `manifests` |

Code and notebooks never contain these paths. They use the config module:

```python
from capsignature.config import get_paths, get_run_paths

run4 = get_run_paths("run4")
run4.mapped      # mapped BAM
run4.basecalls   # unaligned dorado BAM
run4.summary     # sequencing summary
run4.pod5_dir    # raw pod5 folder (read-only)
get_paths().derived
```

New runs or files are added in the `[runs.*]` section of the TOML file.

## Manifests and backup: `capsig-data`

A manifest lists every file of a tree (`raw` or `derived`) with its size, modification time
and SHA-256 checksum. It proves that a copy is identical to the original, byte for byte.

```bash
cd /data/fass5/students/ba_jan_vogt/CapSignature-RNA-Cap-Classifier
source /data/fass5/students/ba_jan_vogt/env.sh

uv run capsig-data backup all     # update manifests, copy to the backup, verify the copy
uv run capsig-data verify all     # check the backup against the manifests again
uv run capsig-data manifest all   # only update the manifests
```

- Every command takes `raw`, `derived` or `all`.
- `backup` first updates the manifest. Files with unchanged size and modification time keep
  their old checksum, so only new or changed files are read again (`--rehash` reads all).
  Then it mirrors the tree with `rsync` into the backup (files deleted from the source are
  deleted from the backup too), copies the manifest to `<backup>/manifests`, and finally
  checks every file of the backup against the manifest.
- Backup layout (same as the NAS folder `Bachelorarbeit/Projekt/data/`):

  ```
  /data/fass5/029/ba_jan_vogt/
  ├── rna_cap_rp4_hoefer_js/   raw data, original folder name kept
  ├── derived/                 derived data
  └── manifests/               raw.tsv, derived.tsv
  ```
- `--dry-run` shows what `backup` would copy, `--quick` compares only file lists and sizes.
- `verify --root <folder>` checks any other copy of a tree, e.g. the NAS copy.
- Hidden files and macOS metadata (`.DS_Store`, `._*`) are ignored. Files without read
  permission cannot be copied; they are listed as warnings and in the manifest header.
- The backup folder must not overlap with a data folder; the tool refuses to run otherwise.
- The first manifest of `raw` reads all 564 GB once and takes a while; run it in `tmux`.

## The NAS

The NAS at home is only a copy for safety, with the same layout as the backup folder. It is
updated from time to time via the Mac, because the Mac cannot reach the server and the NAS at
the same time. Only `derived` and `manifests` are copied; the raw data on the NAS is never
written to (it already exists there and is checked against the manifest instead):

```bash
rsync -avhP --checksum sauron:/data/fass5/029/ba_jan_vogt/{derived,manifests} ~/capsig_transfer/
rsync -avhP --checksum ~/capsig_transfer/{derived,manifests} /Volumes/personal_folder/Studium/Bachelorarbeit/Projekt/data/
```

To check the NAS copy, run `capsig-data verify raw --root <NAS raw folder>` and
`capsig-data verify derived --root <NAS derived folder>` from a checkout of the repository
whose config points `manifests` to the copied manifests.
