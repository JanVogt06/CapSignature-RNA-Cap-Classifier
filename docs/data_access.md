# Data access and backup

All work happens directly on the server `sauron`. The repository lives in
`/data/fass5/students/ba_jan_vogt/CapSignature-RNA-Cap-Classifier`; code, notebooks and
results are created there.

## Folders

[`config/data_paths.toml`](../config/data_paths.toml) holds all data locations on sauron:

| Key | Path | Content |
|---|---|---|
| `raw` | `/data/fass5/reads/ont/rna_cap_rp4_hoefer_js` | original sequencing data of all runs, **read-only** |
| `derived` | `/data/fass5/students/ba_jan_vogt/data` | everything we produce (basecalls, mappings, ...) |
| `manifests` | `/data/fass5/students/ba_jan_vogt/manifests` | checksum manifests of `raw` and `derived` |

`[remote] host = "sauron"` names the SSH host these folders live on; it is used when the data
is copied from another machine.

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

## Manifests and verified copies: `capsig-data`

A manifest lists every file of a tree (`raw` or `derived`) with its size, modification time
and SHA-256 checksum. It proves that a copy is identical to the original, byte for byte.
Every command takes `raw`, `derived` or `all`.

### 1. Update the manifests (on sauron)

After new data was produced:

```bash
cd /data/fass5/students/ba_jan_vogt/CapSignature-RNA-Cap-Classifier
source /data/fass5/students/ba_jan_vogt/env.sh
uv run capsig-data manifest all
```

Files with unchanged size and modification time keep their old checksum, so only new or
changed files are read (`--rehash` reads everything). The first manifest of `raw` reads all
564 GB once and takes a while; run it in `tmux`. `uv run capsig-data verify all` checks the
data on the server against its manifests.

### 2. Copy to a backup disk (on the Mac)

Nothing is copied on the server itself. The backup disk is attached to the Mac, and the Mac
pulls the data from sauron over SSH. This needs a clone of the repository on the Mac
(`uv sync` once):

```bash
uv run capsig-data pull all --to /Volumes/<disk>/capsignature
```

`pull` first copies the manifests, then mirrors the data trees with `rsync` (files deleted on
the server are deleted in the copy too) and finally checks **every file of the copy** against
the manifests. It ends with `OK` only if the copy is identical. The target folder gets this
layout, the same as the NAS folder `Bachelorarbeit/Projekt/data/`:

```
<target>/
├── rna_cap_rp4_hoefer_js/   raw data, original folder name kept
├── derived/                 derived data
└── manifests/               raw.tsv, derived.tsv
```

**If an older copy of the raw data already exists** (e.g. on the NAS), its files can have other
time stamps than the originals, and `pull` would then transfer them again. Run this first: it
copies only files that are missing or have another size, corrects the time stamps and deletes
nothing. `pull` then only checks the raw data by checksum:

```bash
rsync -a --size-only --partial --exclude='.*' --exclude=/basecalls --exclude=/mapping --info=stats1,progress2 sauron:/data/fass5/reads/ont/rna_cap_rp4_hoefer_js/ <target>/rna_cap_rp4_hoefer_js/
```

- The folders listed in `raw_exclude` (`[copy]` in the config) are neither copied nor part of the
  manifest: `basecalls` and `mapping` of the raw folder hold older results made by others. They
  stay untouched on sauron. If they already exist in a copy, `pull` leaves them there and ignores
  them.
- `--dry-run` shows what would be copied, `--quick` compares only file lists and sizes.
- If the data on the server changed after the last `manifest`, the check reports
  differences. Then update the manifests on sauron and pull again.
- Check a copy again later (read-only): `uv run capsig-data verify all --copy <target>`.
- From the backup disk, the data can be copied on to the NAS the same way (same layout) and
  checked there with `verify --copy`.
- Hidden files and macOS metadata (`.DS_Store`, `._*`) are ignored. Files without read
  permission on the server cannot be copied; they are listed in the manifest header and left
  out.
