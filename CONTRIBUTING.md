# Contributing

## Set up

```
pip install -e ".[dev]"
pytest
ruff check .
```

## Teach it a new instrument word

1. Add the word to its group in `GROUPS`, in `src/stemprep/naming.py`.
2. Add an example to `test_clean_name` in `tests/test_names.py`.

## Where things are

| File | Job |
|---|---|
| `audio.py` | Reads a file and measures it |
| `hints.py` | Finds BPM and key in names |
| `naming.py` | Cleans names and picks the group |
| `music.py` | Estimates BPM and key from audio |
| `session.py` | Runs the checks and plans the new folder |
| `report.py` | Writes the report |
| `cli.py` | Command line |

## Two rules

- Never change, move or delete the original files.
- Say when something is a guess.

Please do not attach other people's unreleased music to an issue. File names are usually enough.
