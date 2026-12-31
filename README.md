# stemprep

Check, rename and sort stems before mixing.

Producers often send exports like `Nightdrive 1-Kick final.wav`, `Audio 5.wav` and a guitar track that turns out to be silent. stemprep reads the folder, lists the problems, and makes a clean copy that is ready to drag into your DAW.

It runs on your own computer, uploads nothing, and never changes the original files.

> **Status: early alpha.** It works, but it has not been used on many real sessions yet. If it gets one of yours wrong, please open an issue with the file names.

## Install

You need Python 3.10 or newer. From a copy of this repository:

```
pip install .
```

## Use

List the problems, without writing anything:

```
stemprep check path/to/stems
```

Make a clean copy next to the original folder:

```
stemprep prep path/to/stems --bpm 124 --key Am
```

Add `--dry-run` to see the new names first.

No stems at hand? Create a messy demo session:

```
python scripts/make_demo_session.py demo_session
stemprep check demo_session
```

## Example

| Before | After |
|---|---|
| `Nightdrive 1-Kick final.wav` | `01_Drums/01_Kick.wav` |
| `Nightdrive 2-snare_v3.wav` | `01_Drums/03_Snare.wav` |
| `Nightdrive 4-808.wav` | `03_Bass/05_808.wav` |
| `Nightdrive 6-lead vox.wav` | `08_Vocals/07_Lead_Vox.wav` |
| `Nightdrive 9-Gtr Verse.wav` (silent) | `_Silent/10_Gtr_Verse.wav` |

The song title, `final`, `v3` and similar leftovers are removed. The clean folder also contains `session_report.md`, with every problem and a table of old and new names.

## What it checks

| Check | What it means |
|---|---|
| Unclear name | Names like `Audio 1`, `Track 05` or `untitled` |
| Silent track | Peak below -60 dBFS (change it with `--silence-db`) |
| Silent channel | One side of a stereo file is empty |
| Sample rate, bit depth, length | Files that differ from most of the others |
| Clipping | Three or more full-scale samples in a row |
| Duplicate | Two files with exactly the same audio |
| Dual mono | Stereo files with identical channels |
| Lossy format | MP3 and OGG files |
| Broken or unsupported file | Files that cannot be opened, or formats like M4A |
| BPM and key | Missing, or file names that disagree |

It reads WAV, AIFF, FLAC, MP3 and OGG.

### BPM and key

stemprep looks for BPM and key in this order: your `--bpm` and `--key`, the file names, the folder name. If it finds nothing, it estimates them from the audio.

An estimate is only a suggestion. It can be off by half or double the tempo, or name the relative major or minor key. That is why estimates appear in the report, but never in the folder name.

## What it does not do

- It does not convert sample rates or repair clipping. It tells you what to ask the producer for.
- It does not listen to a track to find out what instrument it is. It only goes by names.

## Use it in scripts

`stemprep check --json` prints the full result as JSON. The exit code of `check` is 0 when all is fine, 1 when there are errors or warnings, and 2 when the command itself is wrong.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The easiest way to help is to add instrument words, or to send file names that stemprep sorts wrongly.

## License

[MIT](LICENSE)
