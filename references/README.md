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
to count calibration-strand reads, in case the RCS was spiked into run 4. It is not a cap
class.
