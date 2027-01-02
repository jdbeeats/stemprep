"""Turn messy export names into clean ones, and sort them into groups.

To teach stemprep a new word, add it to GROUPS below. That is all it takes.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .hints import strip_hints

# Group -> words. The order of the words is the order of the tracks in a group.
# Plurals are matched automatically. Words of two parts are written with a space.
GROUPS: dict[str, list[str]] = {
    "Drums": [
        "kick", "kik", "kck", "bd", "bass drum", "bassdrum",
        "snare", "snr", "sn", "sd", "rim", "rimshot", "clap", "snap",
        "hihat", "hi hat", "hat", "hh", "tom", "floor tom",
        "cymbal", "crash", "ride", "overhead", "oh", "room",
        "drum", "drm", "schlagzeug", "breakbeat", "beat",
    ],
    "Percussion": [
        "percussion", "perc", "shaker", "tambourine", "tamb", "conga", "bongo",
        "cowbell", "triangle", "djembe", "cajon", "maraca", "clave",
    ],
    "Bass": ["bass", "sub", "808", "reese"],
    "Guitars": [
        "guitar", "gtr", "git", "gitarre", "acoustic", "electric", "banjo",
        "ukulele", "mandolin",
    ],
    "Keys": [
        "piano", "pno", "klavier", "rhodes", "wurli", "wurlitzer", "organ", "orgel",
        "key", "keys", "clav", "harpsichord",
    ],
    "Synths": [
        "synth", "syn", "arp", "pad", "pluck", "saw", "supersaw", "bell", "chord",
        "stab", "serum", "moog", "juno",
    ],
    "Orchestral": [
        "string", "streicher", "violin", "viola", "cello", "orchestra", "brass",
        "horn", "trumpet", "trombone", "sax", "saxophone", "flute", "clarinet",
        "harp",
    ],
    "Vocals": ["vocal", "vox", "voc", "voice", "gesang", "stimme", "rap", "verse vox"],
    "Backing Vocals": [
        "bv", "bgv", "bvox", "backing", "background", "choir", "chor", "adlib",
        "ad lib",
    ],
    "FX": [
        "fx", "sfx", "effect", "riser", "uplifter", "downlifter", "impact", "sweep",
        "whoosh", "noise", "transition", "reverse", "atmo", "ambience", "ambient",
        "foley", "vinyl", "texture",
    ],
    "References": ["reference", "ref", "rough", "demo", "master", "premaster", "mixdown"],
    "Other": [],
}

ORDER = list(GROUPS)

# Which group wins when a name contains words from several. "Synth Bass" is a
# bass, "Vox FX" is a vocal, "Drum Room" is a drum.
_PRIORITY = [
    "Backing Vocals", "Vocals", "Drums", "Percussion", "Bass", "Guitars", "Keys",
    "Orchestral", "Synths", "FX", "References",
]
# These turn a vocal into a backing vocal, but mean nothing by themselves.
_BACKING_WORDS = {"harmony", "harmonies", "harm", "double", "dbl", "dub", "stack", "adlib"}
# Only used when nothing else matched.
_WEAK = {"lead": "Synths", "harmony": "Backing Vocals", "loop": "Drums", "mix": "References"}

GENERIC = {
    "audio", "track", "trk", "spur", "inst", "instrument", "midi", "untitled",
    "unnamed", "channel", "ch", "region", "clip", "recording", "rec", "aufnahme",
    "sample", "file", "new", "unbenannt", "sound", "group", "bus",
}
_NOISE = {
    "final", "finale", "finalfinal", "export", "exported", "bounce", "bounced", "bip",
    "stem", "stems", "render", "rendered", "copy", "kopie", "wav", "aif", "aiff",
    "flac", "mp3", "consolidated", "latest", "neu",
}
_DRUM_MACHINES = {"808", "909", "707", "606"}

_NOISE_PATTERNS = [
    re.compile(r"\b(?:19|20)\d\d[-_. ]?\d\d[-_. ]?\d\d\b"),  # 2026-01-31
    re.compile(r"(?<![a-z0-9])\d+(?:[.,]\d+)?\s?k(?:hz)?(?![a-z0-9])", re.I),  # 48k
    re.compile(r"(?<![a-z0-9])\d+\s?bits?(?![a-z0-9])", re.I),  # 24bit
    re.compile(r"(?<![a-z0-9])v(?:er(?:sion)?)?\s?\d+(?:\.\d+)?(?![a-z0-9])", re.I),  # v2
]


@dataclass
class CleanName:
    text: str
    group: str
    rank: int
    unclear: bool


def tokenize(raw: str) -> list[str]:
    """Split a file name into words, dropping BPM, key, dates and "final_v2"."""
    text = strip_hints(raw.replace("_", " "))
    for pattern in _NOISE_PATTERNS:
        text = pattern.sub(" ", text)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)  # LeadVox -> Lead Vox
    text = re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", text)  # Gtr2 -> Gtr 2
    words = re.findall(r"[^\W_]+", text)
    return _drop_leading_numbers([w for w in words if w.lower() not in _NOISE])


def _drop_leading_numbers(words: list[str]) -> list[str]:
    while len(words) > 1 and words[0].isdigit() and words[0] not in _DRUM_MACHINES:
        words = words[1:]
    return words


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 2 and word.endswith("s") else word


_VOCABULARY = {part for words in GROUPS.values() for word in words for part in word.split()}


def _is_meaningful(word: str) -> bool:
    w = word.lower()
    return (
        w in _VOCABULARY or _singular(w) in _VOCABULARY
        or w in GENERIC or w in _BACKING_WORDS or w in _WEAK
    )


def drop_shared_prefix(names: list[list[str]]) -> list[list[str]]:
    """Remove the song title when most files start with it."""
    while True:
        firsts = Counter(n[0].lower() for n in names if len(n) > 1)
        if not firsts:
            return names
        word, count = firsts.most_common(1)[0]
        if count < 3 or count < 0.6 * len(names) or word.isdigit() or _is_meaningful(word):
            return names
        names = [
            _drop_leading_numbers(n[1:]) if len(n) > 1 and n[0].lower() == word else n
            for n in names
        ]


def classify(words: list[str]) -> tuple[str, int] | None:
    """Return (group, position in group), or None when no word is known."""
    lower = [w.lower() for w in words]
    text = f" {' '.join(lower)} "
    text_singular = f" {' '.join(_singular(w) for w in lower)} "

    def find(group: str) -> int | None:
        for rank, word in enumerate(GROUPS[group]):
            if f" {word} " in text or f" {word} " in text_singular:
                return rank
        return None

    # "bass drum" must not be hidden by "bass", so Drums comes before Bass.
    for group in _PRIORITY:
        rank = find(group)
        if rank is None:
            continue
        if group == "Vocals" and _BACKING_WORDS & {*lower, *map(_singular, lower)}:
            return "Backing Vocals", len(GROUPS["Backing Vocals"])
        return group, rank
    for word in lower:
        if word in _WEAK:
            return _WEAK[word], len(GROUPS[_WEAK[word]])
    return None


def _drop_generic(words: list[str]) -> list[str]:
    """"Audio 3 Kick" -> "Kick"."""
    kept: list[str] = []
    skip_number = False
    for word in words:
        if word.lower() in GENERIC:
            skip_number = True
        elif not (skip_number and word.isdigit() and word not in _DRUM_MACHINES):
            kept.append(word)
            skip_number = False
        else:
            skip_number = False
    return kept


def _pretty(word: str) -> str:
    return word if word[:1].isupper() else word[:1].upper() + word[1:]


def clean_name(words: list[str], folder_words: list[str], original: str) -> CleanName:
    specific = _drop_generic(words)
    found = classify(specific)
    unclear = found is None and not any(len(w) > 1 and w.isalpha() for w in specific)

    shown = words if unclear else specific
    text = "_".join(_pretty(w) for w in shown)
    if not text:
        text = "_".join(re.findall(r"[^\W_]+", original)) or "Unnamed"

    if found is None:
        found = classify(folder_words)  # Drums/03.wav is still a drum
    group, rank = found or ("Other", 0)
    return CleanName(text=text, group=group, rank=rank, unclear=unclear)
