"""Find BPM and key written in file or folder names."""

from __future__ import annotations

import re

_NUMBER = r"\d{2,3}(?:[.,]\d{1,2})?"
_BPM = re.compile(
    rf"(?<![\d.,])({_NUMBER})\s?bpm(?![a-z])|(?<![a-z])bpm\s?({_NUMBER})(?![\d.,])", re.I
)
_KEY_LONG = re.compile(
    r"(?<![A-Za-z0-9])([A-G])\s?(#|♯|b|♭|sharp|flat)?\s?"
    r"(major|minor|maj|min)(?![A-Za-z])",
    re.I,
)
# "Am" is also an English word, so the short form only counts next to a BPM.
_KEY_SHORT = re.compile(r"(?<![A-Za-z0-9#])([A-G])(#|♯|b|♭)?m(?![A-Za-z0-9])")
# German names: H is B, B is Bb, Fis is F#, Es is Eb.
_KEY_GERMAN = re.compile(
    r"(?<![A-Za-z0-9])(cis|dis|fis|gis|ais|des|es|ges|as|[a-h])\s?(dur|moll)(?![A-Za-z])",
    re.I,
)
_GERMAN = {
    "cis": "C#", "dis": "D#", "fis": "F#", "gis": "G#", "ais": "A#",
    "des": "Db", "es": "Eb", "ges": "Gb", "as": "Ab", "h": "B", "b": "Bb",
}


def _spaced(text: str) -> str:
    return re.sub(r"[_\-]+", " ", text)


def _format_key(note: str, accidental: str | None, minor: bool) -> str:
    sign = {"#": "#", "♯": "#", "sharp": "#", "b": "b", "♭": "b", "flat": "b"}.get(
        (accidental or "").lower(), ""
    )
    return f"{note.upper()}{sign} {'minor' if minor else 'major'}"


def find_bpm(text: str) -> float | None:
    for match in _BPM.finditer(_spaced(text)):
        value = float((match[1] or match[2]).replace(",", "."))
        if 40 <= value <= 300:
            return value
    return None


def find_key(text: str) -> str | None:
    text = _spaced(text)
    if m := _KEY_GERMAN.search(text):
        note = _GERMAN.get(m[1].lower(), m[1].upper())
        return f"{note} {'minor' if m[2].lower() == 'moll' else 'major'}"
    if m := _KEY_LONG.search(text):
        return _format_key(m[1], m[2], m[3].lower().startswith("min"))
    if _BPM.search(text) and (m := _KEY_SHORT.search(text)):
        return _format_key(m[1], m[2], True)
    return None


def parse_key(text: str) -> str:
    """Read a key typed by the user: "Am", "F# minor", "Bb", "fis-moll"."""
    text = text.strip()
    if key := find_key(text):
        return key
    if m := re.fullmatch(r"([A-Ga-g])(#|♯|b|♭)?(m)?", text):
        return _format_key(m[1], m[2], bool(m[3]))
    raise ValueError(f"cannot read key {text!r}; try something like Am, F#m, Bb or 'C major'")


def short_key(key: str) -> str:
    note, mode = key.split()
    return f"{note}m" if mode == "minor" else f"{note}maj"


def strip_hints(text: str) -> str:
    """Remove BPM and key, so that they do not end up in the track name."""
    text = _spaced(text)
    if _BPM.search(text):
        text = _KEY_SHORT.sub(" ", text)
    for pattern in (_KEY_GERMAN, _KEY_LONG, _BPM):
        text = pattern.sub(" ", text)
    return text
