"""Write the session report as Markdown or JSON."""

from __future__ import annotations

import json
import math

from . import __version__
from .session import Session

_HEADINGS = {"error": "Errors", "warning": "Warnings", "info": "Good to know"}


def _length(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes}:{rest:02d}"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _fact(value: str | None, source: str | None, estimate: str | None) -> str:
    if value:
        return f"{value} (from {source})"
    return f"not given, estimate: {estimate}" if estimate else "not given"


def facts(session: Session) -> list[tuple[str, str]]:
    stems = session.readable
    rates = sorted({s.info.sample_rate for s in stems})
    bpm = f"{session.bpm:g}" if session.bpm else None
    guess = f"{session.bpm_estimate:g}" if session.bpm_estimate else None
    return [
        ("BPM", _fact(bpm, session.bpm_source, guess)),
        ("Key", _fact(session.key, session.key_source, session.key_estimate)),
        ("Tracks", f"{len(session.stems)} ({sum(s.silent for s in stems)} silent)"),
        ("Sample rate", ", ".join(f"{r} Hz" for r in rates) or "unknown"),
        ("Length", _length(max((s.info.duration for s in stems), default=0))),
    ]


def issue_lines(session: Session, severity: str) -> list[str]:
    return [
        f"{i.file}: {i.message}" if i.file else i.message
        for i in session.issues
        if i.severity == severity
    ]


def to_markdown(session: Session) -> str:
    lines = [f"# {session.title}", ""]
    lines += [f"- **{name}:** {value}" for name, value in facts(session)]

    for severity, heading in _HEADINGS.items():
        issues = [i for i in session.issues if i.severity == severity]
        if issues:
            lines += ["", f"## {heading}", ""]
            lines += [f"- `{i.file}`: {i.message}" if i.file else f"- {i.message}" for i in issues]
    if not session.issues:
        lines += ["", "No problems found."]

    planned = sorted((s for s in session.stems if s.target), key=lambda s: s.target)
    if planned:
        lines += ["", "## Tracks", "", "| New name | Original | Format | Peak |", "|---|---|---|---|"]
        for stem in planned:
            info = stem.info
            layout = {1: "mono", 2: "stereo"}.get(info.channels, f"{info.channels} ch")
            peak = f"{info.peak_db:.1f} dBFS" if math.isfinite(info.peak_db) else "silent"
            lines.append(
                f"| {_cell(stem.target)} | {_cell(stem.source)} "
                f"| {info.sample_rate} Hz, {info.bit_depth}, {layout} | {peak} |"
            )

    if session.other_files:
        lines += ["", "## Not copied", ""]
        lines += [f"- `{name}`" for name in session.other_files]
    lines += ["", f"_Made with stemprep {__version__}_", ""]
    return "\n".join(lines)


def to_json(session: Session) -> str:
    def stem_data(stem):
        info = stem.info
        data = {
            "source": stem.source,
            "target": stem.target,
            "group": stem.group,
            "silent": stem.silent,
        }
        if info:
            data |= {
                "sample_rate": info.sample_rate,
                "bit_depth": info.bit_depth,
                "channels": info.channels,
                "duration": round(info.duration, 3),
                "peak_db": round(info.peak_db, 2) if math.isfinite(info.peak_db) else None,
            }
        return data

    data = {
        "stemprep": __version__,
        "title": session.title,
        "bpm": {
            "value": session.bpm, "source": session.bpm_source, "estimate": session.bpm_estimate,
        },
        "key": {
            "value": session.key, "source": session.key_source, "estimate": session.key_estimate,
        },
        "issues": [vars(i) for i in session.issues],
        "stems": [stem_data(s) for s in session.stems],
        "other_files": session.other_files,
    }
    return json.dumps(data, indent=2, ensure_ascii=False)
