# Logbook

What I did, what worked and what did not.

## Project setup

- I looked through the raw data. There are five sequencing runs (about 564 GB), all done with
  the RNA004 chemistry.
- I set up the repository with uv (Python 3.15), ruff with required Google-style docstrings,
  a pre-commit hook and a GitHub Actions workflow that runs ruff.
- I decided to work only with run 4 (`CAP_20260605_Hoefer4_R1_FBB12096_WG`). The goal is to
  tell apart all cap types in this run: NAD, PPP, P and m7G.
- Run 4 has no FAD construct. I asked my supervisor about it, but I have no answer on this yet.
- I had a look at the earlier code from Jannes Spangenberg. He used the last 30 to 60 signal
  samples of each read. In run 2 he found that only a small part of the reads reach the 5' end.

## Compute environment

- My supervisor told me to use the pod5 files only. The fast5 files are just a copy of the same
  reads.
- Basecalling with dorado and mapping with minimap2 are my job. I can use space on
  `/data/fass5`.
- I checked the server `sauron` without changing anything. It has one H100 GPU, 512 CPU cores
  and about 2.2 TB of RAM, and no job scheduler. Run 4 is on the server. dorado, minimap2 and
  samtools were not installed.

## Installing the tools

- My supervisor said I should install the tools myself with conda, in my own folder under
  `/data/fass5/students`.
- I created `/data/fass5/students/ba_jan_vogt` with the folders `software`, `models`, `cache`
  and `data`.
- I installed Anaconda, a conda environment `capsig` with minimap2, samtools and uv, and
  dorado 2.2.0. This worked.
- At first I skipped the dorado download, so `dorado` was not found. After running the
  download step it worked.
- dorado 2.2.0 is built for CUDA 12.8, but the driver on the server only supports CUDA 12.4.
  I was not sure if this works, so I basecalled one pod5 file as a test (4.4 GB, 648,000 reads,
  2 min 42 s). It ran without problems on the H100.

## Reference

- I built the mapping reference `references/run4.fa`. It only contains the part that really
  ends up in the RNA: the first `A`, the 9 random bases and the 100 nt body of each of the four
  constructs. I also added the Enolase control.
- I kept the 9 random positions as `N`, because every molecule has a different random 9-mer.
- The NAS was not connected to my Mac at that time, so I took the sequences from the original
  files on sauron. They are the same files.

## Basecalling and mapping

- I basecalled the whole run 4. It took 44 min 45 s and gave 7.40 million reads.
- From the test file I had estimated about 9.8 million reads. That was wrong, because the pod5
  files do not all have the same number of reads per GB. The real number fits the MinKNOW
  summary (7.46 million).
- I mapped the reads with minimap2. It took about 2.5 minutes. 86.9 % of the reads mapped,
  with 1.25 to 1.94 million reads per construct. I also found 4,055 Enolase reads, so the
  calibration strand was added to the sample.
- Using more threads for minimap2 did not make it faster, because `samtools fastq` only uses
  one thread and is the slow part.
- In the tmux output the output path looked broken (`data/run/4/...`). This was only because
  of the line wrapping. The file was written to the right place.
- I created the `sequencing_summary.txt` with `dorado summary`. It has 7,404,298 reads.
- In most reads the last 6 to 9 bases at the 5' end are missing in the basecalls. Only about
  1 to 2 % of the reads include the full `A` and 9N. Next I want to check in Jupyter notebooks
  if the 5' end and the cap are still in the raw signal after the last basecalled base.
- Still open: the BAM file has 7,404,298 reads, but the dorado log says 7,400,107. I don't know
  yet where the difference of 4,191 reads comes from.
- I wrote down all commands in [`run4_processing.md`](run4_processing.md).

## Copy to the NAS

- I can't reach the server and my NAS at the same time, so I copied the results in two steps.
  First I copied them from sauron to a temporary folder on my Mac (`~/capsig_transfer`) with
  rsync, then from there to the NAS. The test basecall was not copied.
- On the NAS I added a folder `Projekt/data/derived/` next to the raw data, so my own results
  are kept apart from the raw data. Run 4 is now in `Projekt/data/derived/run4/` (6.8 GB).
- I checked the file sizes on the NAS against the copy on my Mac. All files are the same.

## Cleaning up on the server

- I deleted the installers (the dorado archive and the Anaconda installer) and the test
  basecall on sauron. This freed about 4.6 GB.
- I kept the installed tools, the dorado models and the run 4 results. I will need the tools
  and the GPU again for the signal analysis and for training, and the raw pod5 files are on the
  server anyway. The `students` folder is not backed up, so the copy on the NAS is my backup.
- I only needed the repository on the server to get the reference file for minimap2. Later I
  will use it to run my notebooks and code there and update it with `git pull`.
