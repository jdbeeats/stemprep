"""Create a messy fake session to try stemprep on.

Usage: python scripts/make_demo_session.py [FOLDER]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

BPM = 124
SECONDS = 24
CHORDS = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (52, 55, 59)]  # Am F C Em


def tone(note: float, sr: int, seconds: float) -> np.ndarray:
    t = np.arange(int(sr * seconds)) / sr
    f = 440 * 2 ** ((note - 69) / 12)
    return sum(np.sin(2 * np.pi * f * h * t) / h**2 for h in (1, 2, 3)) * np.exp(-1.5 * t)


def place(events: list[tuple[float, np.ndarray]], sr: int, seconds: float = SECONDS) -> np.ndarray:
    out = np.zeros(int(sr * seconds))
    for start, sound in events:
        i = int(start * sr)
        part = sound[: max(0, len(out) - i)]
        out[i : i + len(part)] += part
    return 0.5 * out / max(np.abs(out).max(), 1e-9)


def make(folder: Path) -> None:
    folder.mkdir(parents=True)
    rng = np.random.default_rng(1)
    beat = 60 / BPM
    beats = np.arange(0, SECONDS, beat)

    def drum(sr: int, length: float, low: bool) -> np.ndarray:
        t = np.arange(int(sr * length)) / sr
        body = np.sin(2 * np.pi * 55 * t) if low else rng.normal(size=len(t))
        return body * np.exp(-t * 6 / length)

    def chords(sr: int, octave: int, notes: int) -> np.ndarray:
        return place(
            [
                (bar * 4 * beat, tone(note + octave, sr, 4 * beat))
                for bar in range(int(SECONDS / (4 * beat)) + 1)
                for note in CHORDS[bar % 4][:notes]
            ],
            sr,
        )

    def save(name: str, audio: np.ndarray, sr: int = 48000, subtype: str = "PCM_24") -> None:
        sf.write(folder / name, audio, sr, subtype=subtype)

    kick = place([(b, drum(48000, 0.2, True)) for b in beats], 48000)
    save("Nightdrive 1-Kick final.wav", kick)
    save("Nightdrive 2-snare_v3.wav", place([(b, drum(48000, 0.15, False)) for b in beats[1::2]], 48000))
    save("Nightdrive 3-HiHat.wav", place([(b + beat / 2, drum(48000, 0.05, False)) for b in beats], 48000))
    save("Nightdrive 4-808.wav", chords(48000, -24, 1))
    save("Nightdrive 5-Audio.wav", chords(48000, 0, 3))
    save("Nightdrive 6-lead vox.wav", chords(44100, 12, 1), sr=44100)  # wrong sample rate
    save("Nightdrive 7-Vox dbl L.wav", chords(48000, 12, 1)[: 48000 * 20])  # too short
    save("Nightdrive 8-Synth Pad.wav", np.clip(chords(48000, 0, 3) * 4, -1, 1))  # clipped
    save("Nightdrive 9-Gtr Verse.wav", np.zeros(48000 * SECONDS))  # silent
    save("Nightdrive 10-Kick copy.wav", kick)  # duplicate


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "demo_session")
    if target.exists():
        sys.exit(f"{target} already exists")
    make(target)
    print(f"Created {target}. Now run: stemprep check {target}")
