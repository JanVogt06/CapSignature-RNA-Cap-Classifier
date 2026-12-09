# Data access

The data is kept in the **same layout** in two places:

| Place | Raw data (read-only) | Derived data |
|---|---|---|
| NAS (at home) | `/Volumes/personal_folder/Studium/Bachelorarbeit/Projekt/data/rna_cap_rp4_hoefer_js` | `/Volumes/personal_folder/Studium/Bachelorarbeit/Projekt/data/derived` |
| Server sauron | `/data/fass5/reads/ont/rna_cap_rp4_hoefer_js` | `/data/fass5/students/ba_jan_vogt/data` |

Below these two roots every file has the same relative path, e.g.
`<derived>/run4/mapping/run4_sup_v6.mapped.bam`.

## Configuration

[`config/data_paths.toml`](../config/data_paths.toml) defines one profile per location:

| Profile | Used when |
|---|---|
| `nas` | working on the Mac at home with the NAS connected |
| `sauron_mount` | working on the Mac elsewhere, with sauron mounted at `~/mnt/sauron` |
| `sauron` | code runs directly on sauron |

Code and notebooks never contain machine-specific paths. They ask the config module:

```python
from capsignature.config import get_run_paths

run4 = get_run_paths("run4")
run4.mapped      # mapped BAM
run4.basecalls   # unaligned dorado BAM
run4.summary     # sequencing summary
run4.pod5_dir    # raw pod5 folder (read-only)
run4.roots.profile  # which profile was chosen
```

The profile is chosen automatically: the first profile in `profile_order` whose raw and
derived folders exist. To force one, set the environment variable before starting Python or
Jupyter:

```bash
export CAPSIG_DATA_PROFILE=sauron_mount
```

New runs or files are added in the `[runs.*]` section of the TOML file, once for all
machines.

## Mounting sauron on the Mac

Away from home the Mac reads the data from sauron through an SSH file system mount.
It uses [FUSE-T](https://www.fuse-t.org/) (no kernel extension needed) and `sshfs`.

One-time installation:

```bash
brew tap macos-fuse-t/homebrew-cask
brew install --cask fuse-t fuse-t-sshfs
mkdir -p ~/mnt/sauron
```

Mount (read-only, so nothing on the server can be changed by accident) and unmount:

```bash
sshfs -o ro sauron:/data/fass5 ~/mnt/sauron
umount ~/mnt/sauron
```

## Keeping both places in sync

- Raw data is never changed, so it is identical on both sides.
- Derived data is always produced on sauron first and then copied to the NAS, via the Mac
  (the Mac cannot reach the server and the NAS at the same time):

  ```bash
  rsync -avhP sauron:/data/fass5/students/ba_jan_vogt/data/<run> ~/capsig_transfer/
  rsync -avhP ~/capsig_transfer/<run> /Volumes/personal_folder/Studium/Bachelorarbeit/Projekt/data/derived/
  ```

- After copying, file sizes on both sides are compared.
