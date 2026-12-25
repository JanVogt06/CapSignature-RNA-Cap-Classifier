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
- I wrote down all commands in a Markdown file. Later I replaced it with a notebook (see
  "Processing notebook for run 4").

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

## Python version

- I started with Python 3.15, but the `pod5` package (needed to read the raw signal) has no
  release for Python 3.15 yet. So I moved the project to Python 3.14.
- I wanted the newest version, 3.14.11, but it came out only one day before and uv can't
  install it yet. I set `.python-version` to `3.14`, so uv always takes the newest 3.14 it
  knows. Right now that is 3.14.10. When uv supports 3.14.11, `uv python upgrade 3.14` is
  enough.

## Data paths

- I don't want to switch my VPN to home every time I work. So I want to read the data from
  the NAS when I'm at home and from sauron when I'm somewhere else.
- The data has the same layout on both: one folder for the raw data and one for my derived
  data, with the same files below them.
- I wrote a config file `config/data_paths.toml` with one profile per place (`nas`,
  `sauron_mount`, `sauron`) and a small module `capsignature.config`. It picks the first place
  that is reachable, so notebooks never contain fixed paths. I can also force a place with the
  environment variable `CAPSIG_DATA_PROFILE`.
- To read from sauron on my Mac I need to mount the server with `sshfs` (read-only). This is
  not installed on my Mac yet. The steps are in [`data_access.md`](data_access.md).
- I tested the module with a test config and checked that all configured paths exist on
  sauron.
- I installed FUSE-T and sshfs on my Mac with Homebrew. At first Homebrew refused, because
  FUSE-T comes from a third-party tap. I trusted only the two casks I need (`fuse-t` and
  `fuse-t-sshfs`), not the whole tap, and then the installation worked.
- I mounted sauron read-only with `sshfs -o ro sauron:/data/fass5 ~/mnt/sauron`. The config
  module picked the `sauron_mount` profile on its own and found the run 4 files and all 67
  pod5 files. Writing to the mount is refused, as it should be.

## Keeping the derived data in sync

- I want the derived data on the NAS and on sauron to always be the same. My Mac can't reach
  both at once, so I can't compare the two folders directly.
- My rule: derived data is only made on sauron. The NAS only gets copies.
- I wrote a small tool `capsig-manifest`. On sauron, `create` writes a file `MANIFEST.tsv`
  with the size and SHA-256 checksum of every file of a run. The manifest is copied to the NAS
  together with the data. There, `verify` checks every file against it and reports missing,
  extra or changed files.
- `create` only runs on the `sauron` profile, so I can't make a manifest from a copy by
  mistake.
- I added tests for the config module and the manifest tool (pytest, 12 tests). The GitHub
  workflow now runs them too.
- The first version printed a long Python error when no manifest existed yet. Now it prints a
  short error message instead.
- There is no manifest for run 4 yet. I still have to create it on sauron and copy it to the
  NAS.

## Working only on the server

- Switching between my Mac, the NAS and the server was too complicated. Now I work only on
  sauron: the repository there is my working copy, and the Claude app connects to it over
  SSH. The NAS is only a copy for safety.
- I removed the "where am I" logic from the config. It now only has the server paths:
  `raw`, `derived` and `manifests`, plus the SSH host `sauron`.
- First I built the backup so that it copies everything into a second folder on sauron. That
  was not what I wanted: I want to mirror the data from sauron to an external disk at my Mac,
  and from there to my NAS. The folder structure should only be created on my side.
- So I changed the tool `capsig-data` again. `manifest` (on sauron) writes one manifest for
  all raw data and one for all derived data. Unchanged files are not hashed again, which
  matters for the 564 GB of raw data. `pull` (on my Mac) copies the manifests and the data
  from sauron to a folder I give with `--to`, creates the folder structure there and then
  checks every file against the manifests. `verify` checks the server data or any copy again.
- The copy has the same layout as my NAS folder, so the external disk and the NAS look the
  same.
- Four small files in the raw data (`.fai` index and three helper scripts) can't be read by
  my user. The tool lists them as a warning and leaves them out.
- One test failed at first: a new manifest had the same size and time stamp as the old one,
  so rsync did not copy it again. Now rsync compares the manifest files by content.
- I updated the tests (18 tests) for the new config and tool.

## Processing notebook for run 4

- Writing the commands and numbers into a Markdown file by hand was not good enough for my
  thesis. I want the commands, the software versions and the real outputs in one place. So the
  whole processing of run 4 is now one notebook:
  [`notebooks/01_run4_processing.ipynb`](../notebooks/01_run4_processing.ipynb). It downloads
  the model, basecalls, writes the sequencing summary, maps the reads and makes a first QC
  (reads per construct, mapping quality, read length, poly(A), 5' completeness).
- I deleted the old Markdown file and also the old results and the dorado model on sauron. The
  notebook makes everything again from the raw data. The old results are still on my NAS.
- The GPU driver on sauron was updated (now 620.70 with CUDA 13.5). dorado 2.2.0 is still the
  newest version, so I kept it. The old results were made with the same version, so I can
  compare the numbers.
- Basecalling takes about 45 minutes. If the browser connection breaks during that time, the
  output of the notebook is lost. So I run the notebook without a browser in tmux with
  `jupyter nbconvert --execute --inplace`. The outputs are still saved in the notebook.
- Every step writes its output first under a `.partial` name and renames it only if the
  command worked. So a broken run never leaves a file that looks complete. A step whose output
  already exists is skipped, so I can run the QC part again without basecalling again.
- The full log of every step goes to `data/run4/logs/`. The notebook only shows the end of it,
  because the dorado output is long.
- I moved the code that counts the read bases before the construct body into the package
  (`capsignature.alignment`) and added tests for it, because I will need it again.
- I tested the notebook with only 5,000 reads and a test config that writes to a temporary
  folder. dorado ran fine with the new driver.
- The first test failed at the model download: `dorado download` does not create the target
  folder itself. The notebook stopped with an error as it should, and I fixed the command.
- I tried to run the notebook kernel over a local socket file instead of TCP, but the kernel
  did not start that way. I left the default setting.
- I ran the full notebook in tmux. Basecalling took 44.7 minutes, the summary 1.2 minutes and
  the mapping 2.6 minutes.
- The results are the same as in my first run: 7,400,107 reads basecalled, 63,118 filtered,
  7,404,298 records in the BAM, 86.9 % mapped and the same numbers per construct. Only one
  value in the 5' completeness table differs by 0.1 %, which is rounding.
- I found where most of the extra 4,191 records come from: dorado splits some reads into
  several parts. 8,995 records come from 4,895 split reads, which gives 4,100 extra records.
  91 are still not explained.
- The P construct has shorter poly(A) tails (median 6 nt) than the others (9 to 10 nt).
- I left out the checksum manifest for now and will make it later together with the copy to
  my external disk.

## The end of the signal

- I wanted to know if the 5' end and the cap are still in the raw signal, although they are
  missing in the basecalls. I made a second notebook for this:
  [`notebooks/02_run4_signal_end.ipynb`](../notebooks/02_run4_signal_end.ipynb). It takes
  10,000 random reads per cap type, loads their raw signal from the pod5 files and looks at
  the end of the signal.
- I added the `pod5` package and a small module `capsignature.signal` that uses the move
  table to find where each basecalled base lies in the signal. I added tests for it.
- First I checked that I read the data correctly. The signal runs from 3' to 5' (the poly(A)
  tail comes right after the adapter), one base takes about 36 samples, and the move table
  covers the signal up to the end.
- My first idea was that there is a piece of signal after the last basecalled base that
  contains the missing nucleotides. This is not the case: after the start of the last base
  there are only 10 to 20 samples left, less than one base.
- I also checked if the 5' end comes after the end of the read. Between two reads of the same
  pore there are about 40 ms of signal, but this signal is not saved in the pod5 files. So it
  is lost.
- Many reads end with a long flat piece of signal and then a sharp rise in the last one or
  two samples. The rise is the start of the jump to the empty pore, which is not recorded.
- The basecaller reports the bases `CC` before the body in about 80 % of the typical reads,
  although these positions are random. Even in reads that look complete, the first base
  (which must be `A`) is a `C` in most cases. So dorado invents `C`s on the flat signal at
  the end. The 5' completeness from my first notebook is too optimistic: almost no read
  really reaches the 5' end in the basecalls.
- The end of the signal looks different for every cap type. But at that moment the pore still
  holds the first bases of the construct body, and every cap type has its own body. So I
  can't tell yet if the differences come from the cap or from the sequence.
- In the first test run, a table failed because my small test sample had no read with
  exactly 10 bases before the body. I made the code skip empty groups.
- I first wanted to add the position table with a text replacement in my notebook generator,
  but the text I searched for did not match, so nothing was added. I noticed it because the
  new section was missing, and fixed it.

## Same sequence with different caps?

- I thought that the earlier runs had the same sequence with different caps, which would
  separate the effect of the cap from the effect of the sequence. I checked the designed
  sequences in `raw/README.txt`. This is not the case: in every run each RNA sequence carries
  only one cap type. This is also not possible in a single run without barcodes, because the
  cap label of a read comes from its sequence.
- The same body sequences are used again in later runs, but always with the same cap (seq1 is
  always NAD, seq3 always P, seq4 always PPP, seq5 always m7G). Jannes trained on run 3,
  where PPP and m7G also have different bodies.
- Run 2 can still help: NAD, PPP and m7G each have two different bodies there, and each cap
  has one version that starts with `gcacg` and one that starts with `atggt` after the
  promoter. So I could train on one body per cap and test on the other one. If the model
  still works, it learned something that does not depend on the body.
- Run 1 has the same design: NAD, PPP and m7G each come twice (`_gc` versions start with
  `gcacg`, `_at` versions with `atggt`, with different bodies), FAD and P only once. So run 1
  and run 2 both allow this test, but only for NAD, PPP and m7G. Runs 3 and 4 have only one
  body per cap, so they cannot be used for it.
- I checked Jannes' run 3 data on sauron (only reading). Run 3 has two constructs, m7G on
  seq5 and PPP on seq4, so the two caps also sit on different bodies. Only the 9 random bases
  directly after the cap are "the same" for both, in the sense that they are random.
- In Jannes' mapping of run 3 (first 50,000 reads per construct) the basecalls also end close
  to the body: 84 % (m7G) and 69 % (PPP) have only 1 to 4 bases before the body, and these are
  mostly `CC` again. In reads that look complete, the first base (which must be `G` in run 3)
  is a `G` in only 2 of 172 reads. So run 3 has the same problem as run 4.

## Simpler notebooks

- The first notebook had become too complicated. Around every command there was Python code for
  log files, temporary file names and skipping finished steps. I removed all of this. dorado,
  minimap2 and samtools now run as plain shell commands and their output is directly in the
  notebook. The separate log folder is gone. I only kept the QC part, in a shorter form.
- The new version always overwrites its output files. A step is no longer skipped if its output
  already exists.
- For the second notebook I had only used 10,000 random reads per cap type. The server has more
  than enough CPU cores and memory, so there is no reason for a sample. It now uses all reads
  with a reliable cap label, and the gaps between the reads are measured in all 67 pod5 files
  instead of one.
- To make this fast, the pod5 files and the constructs are read in parallel. I put the loading
  code into the package (`capsignature.reads`) and added tests for it.
- I tested both notebooks on copies with a small part of the reads, so my real data was not
  touched: the first one with 20,000 reads, the second one with 1 % of the mapped reads. At
  first I started the test of the second notebook with all reads. That took more than ten
  minutes and was not needed, so I stopped it.
- When a notebook runs without a browser, the tool output is saved in small pieces that break
  in the middle of a line. `jupyter nbconvert --coalesce-streams` joins them again, but only in
  a separate step after the run.
- The full run of both notebooks took about one hour, 45 minutes of it for the basecalling. I
  deleted the basecalling model before, so the download is part of the notebook as well. The
  read counts and the mapping are the same as before.
- The second notebook now uses 6,076,272 reads instead of 40,000. The conclusions stay the same:
  only 10 to 19 samples follow the start of the last base, and the last bases are mostly invented
  `C`s. I now have 5,507 reads that look complete instead of 39. Their first base must be an `A`,
  but it is a `C` in 78 % of them.
- One number changed a lot: the median gap between two reads is 252 ms and not 40 ms. The old
  value came from a single pod5 file, which was not representative for the whole run.

## Checksum manifests and preparing the copy to the NAS

- I created the checksum manifests on sauron with `capsig-data manifest`: 3,099 raw files and
  4 derived files. The raw data took about 12 minutes. The slow part was the merged pod5 file of
  run 3 (169 GB), because one file can only be hashed in one piece.
- The four small raw files that my user could not read before are readable now, so the manifest
  covers all raw files.
- My NAS already has an older copy of the raw data. If its time stamps differ from the originals,
  rsync would copy everything again. So I first run rsync with `--size-only`, which copies only
  missing files or files with another size and corrects the time stamps. After that,
  `capsig-data pull` compares the checksums. I tested the rsync command on a small copy of the
  reference folder.
- The run 4 results on the NAS are still from the first processing and will be replaced by the
  new ones.

## Looking for a control: run 2 has more bodies than I thought

- In run 4 every cap has its own body, so I can't tell a cap effect from a sequence effect. I
  looked at the old mappings of run 1 and run 2 to see if they can help.
- Run 2 also contains the RNAs of run 1. About 97,000 reads of run 2 were mapped to run 1
  constructs. These are real run 2 reads: no read id is shared with run 1, and about 98 % of them
  are in the pod5 file of run 2.
- So inside this single run there are four different bodies each for NAD, PPP and m7G, and two for
  P. I can train on some bodies and test on others, now for all four caps of run 4.
- FAD is practically missing. Run 1 has 0 FAD reads and run 2 only 4, although FAD was planned in
  both. I can't train FAD with the data I have.
- One problem stays: in run 1 and 2 only the NAD RNAs start with `A`, the others start with `G`.
  A model could use this to recognise NAD.

## Preparing runs 1 to 3

- I want to process the other runs exactly like run 4, so I can compare all of them. Run 2 is the
  most important one, because it has several bodies per cap type.
- I made the references `run1.fa`, `run2.fa` and `run3.fa` from the sequence list in the raw data
  folder and checked them against the old reference files.
- The merged pod5 files contain exactly the same reads as the single pod5 files, so I only use the
  single files. In run 2 all reads are in the folder `pod5_skip`.
- I keep the two sequencing runs of run 1 apart as `run1a` and `run1b`.
- I wrote the notebook `03_runs123_processing.ipynb` with basecalling, mapping and a short quality
  overview. I tested it with up to 4,000 reads per run. The full run is still to do.
- There are older basecalls and mappings of these runs in the raw data folder. They have no move
  table, so I can't use them for the signal. I leave them where they are, because I must not change
  the raw data folder. `capsig-data` now has an exclude list, so they are not copied to my NAS
  any more.

## Progress bar for the copy tool

- While checking the copy on my NAS, `capsig-data` printed one line per file. Eight files are
  checked at the same time and small files finish first, so the numbers were not in order. The
  check itself was correct, but it was hard to see how far it was.
- Now there is one progress bar for all files together, with the amount of data, speed and
  remaining time. The copy step lists all files first, so its percentage is correct too.

## Tests in the GitHub workflow

- The tests already ran on GitHub, but only as a hidden step of the workflow called "Lint". Now
  the workflow is called "CI" and has two separate jobs, one for ruff and one for the tests. So I
  can see directly which of the two fails, and the tests run even if ruff finds a problem.

## Results of runs 1 to 3

- The full run of notebook 03 worked without errors and took about 2 hours and 40 minutes.
  Basecalling run 3 alone took 110 minutes.
- Run 2 was slow for its size (17 minutes for 7 GB), and the GPU was not busy all the time. The four
  poly(A) threads of dorado were at their limit. The reason is probably the long poly(A) tails of
  the run 1 RNAs. I left it as it is, because it only costs time.
- Run 2 is what I hoped for: 680,790 reads with a reliable cap label, with four bodies each for
  NAD, PPP and m7G and two for P. The smallest body has 3,854 reads.
- Run 3 has 17.9 million reliable reads, but only m7G and PPP with one body each.
- Run 1a has 114,035 reliable reads. Three quarters of its reads could not be mapped, most of them
  are short and have a very low quality.
- Run 1b did not work as a data source: only 149 of 67,622 reads were mapped. I will not use it.
- FAD is really missing. I found five FAD reads in all runs together.
- In all runs the reads stop about 8 nucleotides before the 5' end (median), no matter which body
  the RNA has and where the body starts. So this seems to depend on the distance to the end of
  the RNA and not on the sequence.
- I updated the checksum manifest of my own data. It now has 20 files (27.2 GB).
- The overview table in the observations of notebook 03 was typed by hand at first. Now a Python
  cell calculates it from the results, so I can see where the numbers come from. I only ran the
  evaluation part again, and the numbers are the same.

## Cap or body? The height of the signal end

- In notebook 04 I tested if the height of the signal end depends on the cap or on the body. I used
  all 24.8 million reads with a reliable cap label from runs 1a, 2, 3 and 4.
- The idea: run 2 has two bodies per cap type for each start region. If the cap decides, these two
  bodies must have a similar signal end.
- The result is not what I hoped for. With the start region `GCACG` it looks like a cap signal, but
  with `ATGGT` it is the opposite: the two NAD bodies are 33 pA apart and the two PPP bodies 24 pA.
  So the height alone does not tell me the cap.
- The same body with the same cap (`seq5`, m7G) has the lowest signal end of its group in run 2 and the
  highest one in run 4. The bases next to the cap are different in these runs, so they have a big
  influence.
- Runs 3 and 4 give almost the same values for the same constructs (less than 1 pA apart). Run 1a
  is 11 to 15 pA higher than run 2 for the same RNAs, so I have to correct such shifts before I
  mix runs.
- I first only had the figures and a table with mean differences. That was not enough to
  decide, because there are only a few bodies. So I added a test that assigns the caps in every
  possible way and ran the notebook again.
- For a model this means: a good accuracy on run 4 alone proves nothing. I have to test on bodies
  the model has never seen.

## Cap or body? The duration of the signal end

- In notebook 05 I repeated the test of notebook 04 with the duration instead of the height. I
  measured the time from a fixed base in the body to the end of the read, for 23.7 million reads.
- The duration does not tell me the cap either. Two bodies with the same cap differ as much as
  two random bodies.
- I first measured only from the 11th base of the body. Because this choice is arbitrary, I added
  other starting bases. Only one of eight tests looked like a cap effect, and the other start
  region did not confirm it.
- The same RNAs are about a quarter to a third faster in run 1a than in run 2. So the run has a
  big influence, and I can't mix the runs without a correction.
- The code to compare bodies is now in `capsignature.bodies`, so the notebook stays short.

## A classifier on the signal end

- Height and duration are single numbers. A model can use the whole signal end of every read, so
  notebook 06 trains one.
- The plan: train on run 4 alone and test it on the other runs with their other bodies, then train
  on all runs, once with a random split of the reads and four times with a whole group of bodies
  left out. All reads with a reliable cap label are used, as in notebooks 04 and 05.
- I wanted to know whether a bigger network helps, so every experiment is repeated with
  ResNet-18, 34, 50, 101 and 152. That is 30 trainings in one notebook.
- The input is the last 300 samples of a read, about eight bases. Every read is divided by its own
  open-pore current. This removes most of the difference between runs that I found in notebook 04.
- My first plan was to run every epoch over all 25 million reads. That does not make sense here:
  every body counts the same in the end, so run 3 with its 18 million reads would use most of the
  compute without adding anything. Instead each epoch draws a million reads from a distribution in
  which every cap and every body is equally likely. Over the epochs the model still sees all reads.
- I also wanted to store the windows as one big file first. That was not needed either: loading
  them takes a few minutes and they fit into memory.
- The trained networks go to the derived folder (`data/models`), not into the repo and not next to
  the raw data.
- The network code is in `capsignature.model` (the five ResNet depths) and `capsignature.training`
  (drawing reads, training, prediction, accuracy per RNA), with tests.
- I tested the notebook on run 2 only, with 1500 reads per RNA and two epochs. It ran through in
  half a minute. Even there the pattern was visible: about 75 to 80 percent on known bodies and
  around chance on unknown ones. The real run has to show whether that stays true.
- Before the real run I had the code reviewed again, and it found five mistakes:
  - The reads of an epoch were drawn with single-precision random numbers. With 20 million
    reads that has too few steps, so of the many low-weight reads of run 3 only about every
    tenth could ever be drawn. The random numbers are now double precision, and a test checks it.
  - A few reads (0.3 to 2 percent, depending on the run) have no open-pore current in the pod5
    file. Dividing by it made their whole window empty, and the notebook then filled it with
    one constant value but kept the label. These reads are now left out and counted.
  - For model A, run 2 seq1/3/4/5 and run 3 seq4/5 were counted as "unknown bodies", although
    they carry the same bodies as run 4. They now form their own group, "known body, other
    run". In the small test model A reached 66 percent there and only 21 percent on the
    really unknown bodies, so mixing both would have made the result look better than it is.
  - The "best" network per experiment was the one with the highest score of a single RNA,
    which also looks at the test reads. It is now the one with the lowest validation loss.
  - The learning rate was only halved after three bad epochs, not two as planned, and the
    initial weights were not seeded. Both are fixed.
