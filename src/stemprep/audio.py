"""Read an audio file once and measure everything the checks need."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

READABLE = {".wav", ".wave", ".aif", ".aiff", ".flac", ".mp3", ".ogg"}
# Audio we recognise but cannot open. Reported, so that it is not overlooked.
UNSUPPORTED = {".m4a", ".aac", ".wma", ".rx2", ".rex", ".opus", ".caf", ".sd2"}
LOSSY = {".mp3", ".ogg"}

BIT_DEPTHS = {
    "PCM_S8": "8-bit",
    "PCM_U8": "8-bit",
    "PCM_16": "16-bit",
    "PCM_24": "24-bit",
    "PCM_32": "32-bit",
    "FLOAT": "32-bit float",
    "DOUBLE": "64-bit float",
}

_BLOCK = 1 << 16
_FULL_SCALE = 0.9999
_SAME = 1e-5


def to_db(value: float) -> float:
    return 20 * math.log10(value) if value > 0 else -math.inf


@dataclass
class AudioInfo:
    sample_rate: int
    channels: int
    frames: int
    subtype: str
    channel_peaks: list[float]
    clipped_spots: int
    identical_channels: bool
    digest: str

    @property
    def duration(self) -> float:
        return self.frames / self.sample_rate

    @property
    def peak_db(self) -> float:
        return to_db(max(self.channel_peaks, default=0.0))

    @property
    def is_float(self) -> bool:
        return self.subtype in {"FLOAT", "DOUBLE"}

    @property
    def bit_depth(self) -> str:
        return BIT_DEPTHS.get(self.subtype, self.subtype)


def analyze(path: Path) -> AudioInfo:
    """Stream the file in blocks, so long stems do not fill up memory."""
    with sf.SoundFile(str(path)) as f:
        channels = f.channels
        peaks = np.zeros(channels)
        clipped = 0
        frames = 0
        identical = channels == 2
        digest = hashlib.sha256(f"{f.samplerate}/{channels}".encode())

        for block in f.blocks(blocksize=_BLOCK, dtype="float32", always_2d=True):
            if not len(block):
                continue
            frames += len(block)
            digest.update(block.tobytes())
            level = np.abs(block)
            peaks = np.maximum(peaks, level.max(axis=0))
            if identical and np.abs(block[:, 0] - block[:, 1]).max() > _SAME:
                identical = False
            # Clipping = three or more full-scale samples in a row.
            full = level >= _FULL_SCALE
            runs = full[2:] & full[1:-1] & full[:-2]
            if len(runs):
                starts = np.count_nonzero(runs[1:] & ~runs[:-1])
                clipped += int(starts + np.count_nonzero(runs[0]))

        return AudioInfo(
            sample_rate=f.samplerate,
            channels=channels,
            frames=frames,
            subtype=f.subtype,
            channel_peaks=[float(p) for p in peaks],
            clipped_spots=clipped,
            identical_channels=identical,
            digest=digest.hexdigest(),
        )


def load_mono(path: Path, max_seconds: float) -> tuple[np.ndarray, int]:
    with sf.SoundFile(str(path)) as f:
        data = f.read(int(max_seconds * f.samplerate), dtype="float32", always_2d=True)
        return data.mean(axis=1), f.samplerate
