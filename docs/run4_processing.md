# Run 4: basecalling and mapping

How the raw data of sequencing run 4 was turned into basecalled and mapped reads.
All steps were run on the server `sauron` (Lehrstuhl RNA Bioinformatics and High-Throughput
Sequencing Analysis, Jena) on 2026-12-08.

## Input

| Item | Value |
|---|---|
| Run | `CAP_20260605_Hoefer4_R1_FBB12096_WG` (flow cell FBB12096, MinION Mk1D, MinKNOW 25.09) |
| Chemistry | SQK-RNA004, FLO-MIN004RA (direct RNA, 130 nt/s, 4 kHz) |
| Raw signal | 67 pod5 files, 67.3 GB (`.../raw/CAP_20260605_Hoefer4_R1_FBB12096_WG/CAP_20260605_Hoefer4_R1_FBB12096_WG/20260605_1434_MD-100443_FBB12096_6ac3de55/pod5/`) |
| Raw data root | `/data/fass5/reads/ont/rna_cap_rp4_hoefer_js` (read-only) |
| Reference | [`references/run4.fa`](../references/run4.fa), see [`references/README.md`](../references/README.md) |

The run folder also contains fast5 files. They are a redundant copy of the same reads and are
not used.

## Software

Installed in user space under `/data/fass5/students/ba_jan_vogt/software`:

| Tool | Version | Source |
|---|---|---|
| dorado | 2.2.0+645d4e4 (CUDA 12.8, libtorch 2.9.0) | ONT binary tarball `dorado-2.2.0-linux-x64.tar.gz` |
| basecalling model | `rna004_sup@v6.0.0` | downloaded automatically by dorado |
| minimap2 | 2.31-r1302 | bioconda (conda env `capsig`) |
| samtools | 1.25 | bioconda (conda env `capsig`) |
| conda | Anaconda3-2026.07-1 | repo.anaconda.com |

Hardware: 1× NVIDIA H100 NVL (94 GB, driver 550.163.01), 512 CPU cores.

Environment setup (`/data/fass5/students/ba_jan_vogt/env.sh`):

```bash
BASE=/data/fass5/students/ba_jan_vogt
source "$BASE/software/anaconda3/bin/activate" capsig
export PATH="$BASE/software/dorado-2.2.0-linux-x64/bin:$PATH"
export DORADO_MODELS_DIRECTORY="$BASE/models"
export UV_CACHE_DIR="$BASE/cache/uv"
export UV_PYTHON_INSTALL_DIR="$BASE/cache/uv-python"
```

## Commands

Paths are abbreviated: `RAW` is the pod5 folder above, `OUT` is
`/data/fass5/students/ba_jan_vogt/data/run4`, `REPO` is the clone of this repository.

### 1. Basecalling

```bash
dorado basecaller sup --emit-moves --estimate-poly-a RAW/ > OUT/basecalls/run4_sup_v6.bam
```

- `sup`: most accurate model; dorado selected `rna004_sup@v6.0.0` from the pod5 metadata.
- `--emit-moves`: stores the move table (`mv` tag), i.e. which signal samples belong to which
  base. Needed later to locate the 5' end (and the cap) in the raw signal.
- `--estimate-poly-a`: estimates the poly(A) tail length (`pt` tag).
- Output is unaligned BAM. RNA is written with `T` instead of `U`. dorado trims adapter and
  primer by default (`tm:adapter,primer` in the read group).

Runtime: 44 min 45 s on the H100 (1.87 × 10⁷ samples/s).

### 2. Sequencing summary

```bash
dorado summary OUT/basecalls/run4_sup_v6.bam > OUT/basecalls/sequencing_summary.txt
```

One row per read (length, mean q-score, duration, poly(A) length, …). Runtime: ~2 min.

### 3. Mapping

```bash
samtools fastq -T '*' OUT/basecalls/run4_sup_v6.bam \
  | minimap2 -y -ax map-ont -k 14 --secondary=no -t 64 REPO/references/run4.fa - \
  | samtools sort -@ 16 -o OUT/mapping/run4_sup_v6.mapped.bam - \
  && samtools index OUT/mapping/run4_sup_v6.mapped.bam
```

- `samtools fastq -T '*'` + `minimap2 -y`: carry all dorado tags (`mv`, `ns`, `ts`, `sm`, `sd`,
  `pt`, …) over into the mapped BAM.
- `-k 14`: smaller k-mer size for the short (110 nt) constructs.
- `--secondary=no`: at most one primary alignment per read.
- Unmapped reads are kept in the output (no `-F 4` filter) so they can be counted.

Runtime: ~2.5 min. The single-threaded `samtools fastq` is the bottleneck; more minimap2
threads do not speed it up.

## Output

In `/data/fass5/students/ba_jan_vogt/data/run4/`:

| File | Size | Content |
|---|---|---|
| `basecalls/run4_sup_v6.bam` | 2.0 GB | unaligned basecalls with all dorado tags |
| `basecalls/sequencing_summary.txt` | 2.4 GB | per-read summary table |
| `mapping/run4_sup_v6.mapped.bam` (+ `.bai`) | 2.1 GB | sorted, indexed alignments incl. unmapped reads |

A copy of these files is stored on the NAS in `Bachelorarbeit/Projekt/data/derived/run4/`
(same sub-folders), next to the raw data folder `Bachelorarbeit/Projekt/data/rna_cap_rp4_hoefer_js/`.
It was transferred via the Mac with `rsync -avhP` (server → Mac → NAS); file sizes were checked
to be identical.

## Results (first QC)

- dorado log: 7,400,107 reads basecalled, 63,118 filtered. The BAM and the summary contain
  7,404,298 records (difference not yet explained). Poly(A) called for 6.40 M reads, mean
  tail length 10 nt.
- 92 % of reads are 100–199 nt long (sample of 300 k reads), matching the 110 nt constructs.
- Mapping: 86.9 % of primary reads mapped, 13.1 % unmapped, 47,127 supplementary alignments.

| Reference | Primary reads | MAPQ ≥ 20 |
|---|---|---|
| `seq1_NAD-A_9N` | 1,321,785 | 91.5 % |
| `seq4_PPP-A_9N` | 1,937,642 | 97.3 % |
| `seq3_P-A_9N` | 1,246,677 | 94.9 % |
| `seq5_m7G-A_9N` | 1,922,402 | 93.6 % |
| `Enolase_control` | 4,055 | 98.8 % |

5' completeness: number of read bases before the construct body (reference position 11).
A complete read has ≈ 10 (`A` + 9N).

| Bases before body | NAD | PPP | P | m7G |
|---|---|---|---|---|
| ≥ 13 | 0.7 % | 0.8 % | 0.9 % | 0.9 % |
| 8–12 | 0.6 % | 1.4 % | 0.4 % | 0.5 % |
| 5–7 | 11.0 % | 9.5 % | 3.9 % | 8.3 % |
| 1–4 | 71.1 % | 63.0 % | 83.3 % | 76.9 % |
| −10–0 | 13.6 % | 24.4 % | 9.1 % | 11.6 % |
| < −10 | 2.9 % | 0.8 % | 2.5 % | 1.8 % |

In most reads the last ~6–9 nucleotides at the 5' end are missing from the basecalls. Whether
they (and the cap) are still present in the raw signal after the last basecalled base is the
next open question.
