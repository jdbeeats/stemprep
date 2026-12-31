"""Rough BPM and key estimates, using only numpy.

These are suggestions for a human to confirm. They are never written into
folder names, because a wrong BPM is worse than a missing one.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np

from .audio import load_mono

MAX_SECONDS = 120
_FPS = 100
_NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
# Krumhansl-Kessler key profiles
_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _spectra(x: np.ndarray, starts: np.ndarray, size: int) -> Iterable[np.ndarray]:
    windows = np.lib.stride_tricks.sliding_window_view(x, size)
    hann = np.hanning(size).astype("float32")
    for i in range(0, len(starts), 512):
        yield np.abs(np.fft.rfft(windows[starts[i : i + 512]] * hann, axis=1))


def _onsets(x: np.ndarray, sr: int) -> np.ndarray:
    """How much new energy appears in each 10 ms frame."""
    size = 1 << round(np.log2(sr * 0.04))
    x = np.pad(x, (size // 2, size // 2))
    count = (len(x) - size) * _FPS // sr
    starts = (np.arange(count) * sr / _FPS).astype(int)
    flux, previous = [], None
    for mags in _spectra(x, starts, size):
        mags = np.log1p(mags)
        first = mags[:1] if previous is None else previous
        flux.append(np.maximum(np.diff(mags, axis=0, prepend=first), 0).mean(axis=1))
        previous = mags[-1:]
    return np.concatenate(flux) if flux else np.zeros(0)


def _chroma(x: np.ndarray, sr: int) -> np.ndarray:
    size = 1 << round(np.log2(sr * 0.35))
    if len(x) < size:
        return np.zeros(12)
    freqs = np.fft.rfftfreq(size, 1 / sr)
    used = (freqs > 80) & (freqs < 2000)
    pitch = np.round(12 * np.log2(freqs[used] / 440) + 69).astype(int) % 12
    total = np.zeros(12)
    for mags in _spectra(x, np.arange(0, len(x) - size + 1, size // 2), size):
        total += np.bincount(pitch, weights=mags[:, used].sum(axis=0), minlength=12)
    return total


def tempo_from_onsets(onsets: np.ndarray) -> float | None:
    if len(onsets) < 8 * _FPS or onsets.max() <= 0:
        return None
    # Hits rarely land exactly on a frame, so blur them by a few.
    x = np.convolve(onsets, np.hanning(9), mode="same")
    x -= x.mean()
    spectrum = np.fft.rfft(x, 2 * len(x))
    corr = np.fft.irfft(np.abs(spectrum) ** 2)[: len(x)]
    # Correct for the shrinking overlap, then normalise.
    corr = corr / np.arange(len(x), 0, -1) * len(x) / corr[0]

    bpms = np.arange(60, 200, 0.1)
    beat = 60 * _FPS / bpms
    beats = [n for n in (1, 2, 4, 8, 16) if n * beat[0] < len(x) * 0.6]
    lags = np.arange(len(x))
    score = np.mean([np.interp(n * beat, lags, corr) for n in beats], axis=0)
    prior = np.exp(-0.5 * (np.log2(bpms / 120) / 0.9) ** 2)
    best = int(np.argmax(score * prior))
    if score[best] < 0.1:
        return None
    bpm = float(bpms[best])
    return float(round(bpm)) if abs(bpm - round(bpm)) <= 0.3 else round(bpm, 1)


def key_from_chroma(chroma: np.ndarray) -> str | None:
    if chroma.sum() <= 0:
        return None
    scores = []
    for tonic in range(12):
        rolled = np.roll(chroma, -tonic)
        scores.append((np.corrcoef(rolled, _MAJOR)[0, 1], f"{_NOTES[tonic]} major"))
        scores.append((np.corrcoef(rolled, _MINOR)[0, 1], f"{_NOTES[tonic]} minor"))
    best, key = max(scores)
    return key if best > 0.6 else None


def estimate(
    stems: Iterable[tuple[Path, bool]], want_bpm: bool = True, want_key: bool = True
) -> tuple[float | None, str | None]:
    """Estimate from all stems together. Each item is (path, is_tonal)."""
    onsets = np.zeros(MAX_SECONDS * _FPS)
    chroma = np.zeros(12)
    length = 0
    for path, tonal in stems:
        if not want_bpm and not (want_key and tonal):
            continue
        x, sr = load_mono(path, MAX_SECONDS)
        if want_bpm:
            part = _onsets(x, sr)[: len(onsets)]
            onsets[: len(part)] += part
            length = max(length, len(part))
        if want_key and tonal:
            chroma += _chroma(x, sr)
    return (
        tempo_from_onsets(onsets[:length]) if want_bpm else None,
        key_from_chroma(chroma) if want_key else None,
    )
