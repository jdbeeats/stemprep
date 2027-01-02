"""Scan a folder, find problems and plan the clean version of it."""

from __future__ import annotations

import re
import shutil
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import music
from .audio import LOSSY, READABLE, UNSUPPORTED, AudioInfo, analyze
from .hints import find_bpm, find_key, short_key, strip_hints
from .naming import ORDER, clean_name, drop_shared_prefix, tokenize

SEVERITIES = ("error", "warning", "info")
_NOT_TONAL = {"Drums", "Percussion", "FX"}
_LENGTH_TOLERANCE = 0.1  # seconds


@dataclass
class Issue:
    severity: str
    code: str
    message: str
    file: str | None = None


@dataclass
class Stem:
    path: Path
    source: str  # path relative to the session folder
    info: AudioInfo | None = None
    name: str = ""
    group: str = "Other"
    rank: int = 0
    silent: bool = False
    target: str | None = None  # path relative to the output folder


@dataclass
class Session:
    folder: Path
    title: str
    bpm: float | None = None
    bpm_source: str | None = None
    bpm_estimate: float | None = None
    key: str | None = None
    key_source: str | None = None
    key_estimate: str | None = None
    stems: list[Stem] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    other_files: list[str] = field(default_factory=list)

    def add(self, severity: str, code: str, message: str, file: str | None = None) -> None:
        self.issues.append(Issue(severity, code, message, file))

    @property
    def readable(self) -> list[Stem]:
        return [s for s in self.stems if s.info]

    @property
    def has_problems(self) -> bool:
        return any(i.severity != "info" for i in self.issues)

    @property
    def folder_name(self) -> str:
        parts = [re.sub(r"[^\w-]+", "_", self.title).strip("_") or "Session"]
        if self.bpm:
            parts.append(f"{self.bpm:g}BPM")
        if self.key:
            parts.append(short_key(self.key))
        return "_".join(parts)


def scan(
    folder: Path,
    *,
    title: str | None = None,
    bpm: float | None = None,
    key: str | None = None,
    silence_db: float = -60.0,
    estimate: bool = True,
    progress: Callable[[str], None] = lambda _: None,
) -> Session:
    folder = folder.resolve()
    default_title = " ".join(strip_hints(folder.name.replace("_", " ")).split())
    session = Session(folder=folder, title=title or default_title or "Session")

    _collect(session)
    for stem in session.stems:
        progress(f"Reading {stem.source}")
        try:
            stem.info = analyze(stem.path)
        except Exception as error:  # libsndfile raises many types for broken files
            session.add("error", "unreadable", f"Cannot be opened: {error}", stem.source)
            continue
        if stem.info.frames == 0:
            stem.info = None
            session.add("error", "empty", "Contains no audio", stem.source)

    _name_stems(session)
    _check_files(session, silence_db)
    _check_consistency(session)
    _find_bpm_and_key(session, bpm, key, estimate, progress)
    _plan_targets(session)

    if not session.stems:
        session.add("error", "no-audio", "No audio files found in this folder")
    session.issues.sort(key=lambda i: (SEVERITIES.index(i.severity), i.code, i.file or ""))
    return session


def _collect(session: Session) -> None:
    for path in sorted(session.folder.rglob("*")):
        relative = path.relative_to(session.folder)
        if any(p.startswith(".") or p == "__MACOSX" for p in relative.parts):
            continue
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        source = relative.as_posix()
        if suffix in READABLE:
            session.stems.append(Stem(path=path, source=source))
            continue
        session.other_files.append(source)
        if suffix in UNSUPPORTED:
            session.add(
                "error", "unsupported",
                f"{suffix} files are not supported; ask for a WAV export", source,
            )


def _name_stems(session: Session) -> None:
    names = drop_shared_prefix([tokenize(s.path.stem) for s in session.stems])
    for stem, words in zip(session.stems, names, strict=True):
        folders = [w for part in Path(stem.source).parts[:-1] for w in tokenize(part)]
        clean = clean_name(words, folders, stem.path.stem)
        stem.name, stem.group, stem.rank = clean.text, clean.group, clean.rank
        if clean.unclear:
            session.add(
                "warning", "unclear-name", "The name does not say what this track is",
                stem.source,
            )
        elif clean.group == "Other":
            session.add(
                "info", "unknown-group", "Instrument not recognised; sorted into Other",
                stem.source,
            )


def _check_files(session: Session, silence_db: float) -> None:
    by_audio: dict[str, list[Stem]] = defaultdict(list)
    limit = 10 ** (silence_db / 20)

    for stem in session.readable:
        info = stem.info
        peaks = info.channel_peaks
        if max(peaks) < limit:
            stem.silent = True
            detail = "Silent" if max(peaks) == 0 else f"Almost silent, peak {info.peak_db:.0f} dBFS"
            session.add("warning", "silent", detail, stem.source)
            continue

        by_audio[info.digest].append(stem)
        if info.channels == 2 and min(peaks) < limit:
            side = "left" if peaks[0] < peaks[1] else "right"
            session.add("warning", "one-sided", f"The {side} channel is silent", stem.source)
        if info.is_float and max(peaks) > 1:
            session.add(
                "info", "over-zero",
                f"Peaks at {info.peak_db:+.1f} dBFS; float file, so lowering the gain fixes it",
                stem.source,
            )
        elif not info.is_float and info.clipped_spots:
            session.add(
                "warning", "clipping", f"Possible clipping in {info.clipped_spots} place(s)",
                stem.source,
            )
        if info.identical_channels:
            session.add(
                "info", "dual-mono", "Stereo file with identical channels; could be mono",
                stem.source,
            )
        if stem.path.suffix.lower() in LOSSY:
            session.add(
                "warning", "lossy", "Compressed format; ask for a WAV export", stem.source
            )

    for copies in by_audio.values():
        for copy in copies[1:]:
            session.add(
                "warning", "duplicate", f"Same audio as {copies[0].source}", copy.source
            )


def _check_consistency(session: Session) -> None:
    stems = session.readable
    if len(stems) < 2:
        return

    rate, _ = max(Counter(s.info.sample_rate for s in stems).items(), key=lambda x: (x[1], x[0]))
    lossless = [s for s in stems if s.path.suffix.lower() not in LOSSY]
    depths = Counter(s.info.bit_depth for s in lossless)
    depth = depths.most_common(1)[0][0] if depths else None
    lengths = Counter(round(s.info.duration, 1) for s in stems)
    length, _ = max(lengths.items(), key=lambda x: (x[1], x[0]))

    for stem in stems:
        info = stem.info
        if info.sample_rate != rate:
            session.add(
                "warning", "sample-rate", f"{info.sample_rate} Hz, but most files are {rate} Hz",
                stem.source,
            )
        if stem in lossless and info.bit_depth != depth:
            session.add(
                "info", "bit-depth", f"{info.bit_depth}, but most files are {depth}", stem.source
            )
        # 0.05 s is the most that rounding the common length can hide.
        if abs(info.duration - length) > _LENGTH_TOLERANCE + 0.05:
            session.add(
                "warning", "length",
                f"{info.duration:.1f} s long, but most files are {length:.1f} s; "
                "check that it starts at the same point",
                stem.source,
            )


def _vote(session: Session, find: Callable, label: str):
    """Look in the file names first, then in the folder name."""
    votes = Counter(v for s in session.stems if (v := find(s.path.stem)) is not None)
    if len(votes) > 1:
        found = ", ".join(f"{v:g}" if isinstance(v, float) else v for v in votes)
        session.add("warning", f"{label.lower()}-conflict", f"File names disagree on {label}: {found}")
        return None, None
    if votes:
        return next(iter(votes)), "file names"
    value = find(session.folder.name)
    return value, "folder name" if value is not None else None


def _find_bpm_and_key(
    session: Session,
    bpm: float | None,
    key: str | None,
    estimate: bool,
    progress: Callable[[str], None],
) -> None:
    session.bpm, session.bpm_source = (bpm, "you") if bpm else _vote(session, find_bpm, "BPM")
    session.key, session.key_source = (key, "you") if key else _vote(session, find_key, "key")

    audible = [s for s in session.readable if not s.silent]
    if estimate and audible and not (session.bpm and session.key):
        progress("Estimating BPM and key")
        session.bpm_estimate, session.key_estimate = music.estimate(
            [(s.path, s.group not in _NOT_TONAL) for s in audible],
            want_bpm=not session.bpm,
            want_key=not session.key,
        )
    if not session.bpm:
        guess = f"; sounds like {session.bpm_estimate:g}" if session.bpm_estimate else ""
        session.add("warning", "no-bpm", f"BPM not given{guess}. Confirm it with --bpm")
    if not session.key:
        guess = f"; sounds like {session.key_estimate}" if session.key_estimate else ""
        session.add("warning", "no-key", f"Key not given{guess}. Confirm it with --key")


def _natural(text: str) -> list:
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in re.split(r"(\d+)", text)]


def _plan_targets(session: Session) -> None:
    ordered = sorted(
        session.readable,
        key=lambda s: (s.silent, ORDER.index(s.group), s.rank, _natural(s.name), s.source),
    )
    used: set[str] = set()
    for number, stem in enumerate(ordered, 1):
        name, copy = stem.name, 2
        while name.lower() in used:
            name = f"{stem.name}_{copy}"
            copy += 1
        used.add(name.lower())
        group = stem.group.replace(" ", "_")
        folder = "_Silent" if stem.silent else f"{ORDER.index(stem.group) + 1:02d}_{group}"
        stem.target = f"{folder}/{number:02d}_{name}{stem.path.suffix.lower()}"


def write(session: Session, output: Path) -> None:
    """Copy the stems into their new places. The originals are never touched."""
    output = output.resolve()
    if output == session.folder or session.folder in output.parents:
        raise ValueError("the output folder must be outside the session folder")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"{output} already exists and is not empty")
    for stem in session.stems:
        if stem.target:
            target = output / stem.target
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(stem.path, target)
