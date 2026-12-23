# References

## `run4.fa`

Mapping reference for sequencing run 4 (`CAP_20260605_Hoefer4_R1_FBB12096_WG`).
Sequences are written as DNA (`T` instead of `U`), matching dorado's BAM output.

| Entry             | Cap   | Length | Description                                   |
|-------------------|-------|--------|-----------------------------------------------|
| `seq1_NAD-A_9N`   | NAD   | 110    | NAD-capped construct                          |
| `seq4_PPP-A_9N`   | PPP   | 110    | 5' triphosphate (uncapped) construct          |
| `seq3_P-A_9N`     | P     | 110    | 5' monophosphate construct                    |
| `seq5_m7G-A_9N`   | m7G   | 110    | m7G-capped construct                          |
| `Enolase_control` | –     | 1314   | ONT RNA calibration strand (yeast enolase 2)  |

### How the construct sequences were derived

Source: `raw/README.txt` of the run data ("Sequenzen der 4. Sequenzierung"), which lists the
**DNA templates** used for in-vitro transcription, e.g.

```
ggaaat TAATACGACTCACTATTA NNNNNNNNN CGTGTTGCT...CCGCA
flank  T7 phi2.5 promoter  9N       construct-specific body (100 nt)
```

Only the part that is actually transcribed into RNA is kept: the flank and the promoter are
removed, and the transcript starts with the last `A` of the φ2.5 promoter (`...TATT`**`A`**).
Every transcript therefore has the layout

```
5'-[cap] A NNNNNNNNN <100 nt body> -3'
```

- The 9 `N` positions are randomized during template synthesis, so every molecule carries a
  different 9-mer. They stay as `N` placeholders so that reference coordinates are
  preserved (position 1 = first transcribed nucleotide, directly next to the cap).
- The four 100 nt bodies are unrelated random sequences (~25 % pairwise identity), so every
  read can be assigned to exactly one construct, which yields its cap label.

### Enolase control

`Enolase_control` is copied unchanged from `reference/CAP_20240829_Hoefer1_R1_FAZ61669_WG5.fa`
of the run data (identical in `reference/CAP_2025_CAP_2024_Enolase.fa`). It is included only
to count calibration-strand reads, in case the RCS was spiked into a run. It is not a cap
class.

## `run1.fa`, `run2.fa`, `run3.fa`

Mapping references for the runs 1a and 1b (`run1.fa`), 2 and 3. They are derived in the same way
as `run4.fa`: only the transcribed RNA, starting with the last base of the promoter, plus
`Enolase_control`. The entry names are the names used in `raw/README.txt`.

| File      | Constructs                          | Layout                                   | Length |
|-----------|-------------------------------------|------------------------------------------|--------|
| `run1.fa` | 8 (`..._gc`, `..._at`)              | `G`/`A` + `gcacg`/`atggt` + 200 nt body  | 206    |
| `run2.fa` | 16 (the 8 of run 1 + `seq1`–`seq8`) | same, `seq1`–`seq8` with 100 nt body     | 206, 106 |
| `run3.fa` | 2 (`seq5_m7G-G_9N`, `seq4_PPP-G_9N`)| `G` + 9N + 100 nt body                   | 110    |

- The first base is `A` for NAD and FAD (T7 phi2.5 promoter) and `G` for all others (T7 class III
  promoter).
- `run2.fa` contains the RNAs of run 1 because they were sequenced again in run 2.
- The bodies of `seq1`, `seq3`, `seq4` and `seq5` are the same in runs 2, 3 and 4, always with the
  same cap type.
- The sequences were compared with the reference files in the raw data folder. They are the same,
  except that the old run 2 reference has no first base.
