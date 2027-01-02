import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from stemprep.cli import main
from stemprep.session import scan, write

SCRIPT = Path(__file__).parents[1] / "scripts" / "make_demo_session.py"


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    spec = importlib.util.spec_from_file_location("make_demo_session", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    folder = tmp_path_factory.mktemp("demo") / "Nightdrive"
    module.make(folder)
    return folder


def tone(path, seconds=1.0, sr=48000, freq=220, **kwargs):
    path.parent.mkdir(parents=True, exist_ok=True)
    x = 0.3 * np.sin(2 * np.pi * freq * np.arange(int(sr * seconds)) / sr)
    sf.write(path, x, sr, **{"subtype": "PCM_24", **kwargs})


def codes(session, file=None):
    return {i.code for i in session.issues if file is None or i.file == file}


def snapshot(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_demo_problems_are_found(demo):
    session = scan(demo, estimate=False)
    found = {(i.code, i.file) for i in session.issues if i.severity == "warning"}
    prefix = "Nightdrive "
    assert found == {
        ("unclear-name", prefix + "5-Audio.wav"),
        ("sample-rate", prefix + "6-lead vox.wav"),
        ("length", prefix + "7-Vox dbl L.wav"),
        ("clipping", prefix + "8-Synth Pad.wav"),
        ("silent", prefix + "9-Gtr Verse.wav"),
        ("duplicate", prefix + "10-Kick copy.wav"),
        ("no-bpm", None),
        ("no-key", None),
    }


def test_demo_bpm_and_key_are_estimated(demo):
    session = scan(demo)
    assert session.bpm is None and session.key is None
    assert session.bpm_estimate == pytest.approx(124, abs=0.5)
    assert session.key_estimate in {"A minor", "C major"}
    assert "BPM" not in session.folder_name


def test_prep_copies_and_leaves_originals_alone(demo, tmp_path):
    before = snapshot(demo)
    out = tmp_path / "out"
    assert main(["prep", str(demo), "--bpm", "124", "--key", "Am", "-o", str(out)]) == 0
    assert snapshot(demo) == before
    copies = [p for p in out.rglob("*.wav")]
    assert len(copies) == len(before)
    assert sorted(p.read_bytes() for p in copies) == sorted(before.values())
    assert (out / "_Silent").is_dir()
    assert "124 (from you)" in (out / "session_report.md").read_text(encoding="utf-8")


def test_dry_run_writes_nothing(demo, tmp_path):
    out = tmp_path / "out"
    assert main(["prep", str(demo), "--no-estimate", "--dry-run", "-o", str(out)]) == 0
    assert not out.exists()


def test_clean_session_passes(tmp_path):
    folder = tmp_path / "Song_120bpm_Am"
    tone(folder / "Kick.wav", freq=60)
    tone(folder / "Bass.wav", freq=110)
    assert main(["check", str(folder)]) == 0
    session = scan(folder)
    assert (session.title, session.bpm, session.key) == ("Song", 120, "A minor")
    assert session.folder_name == "Song_120BPM_Am"


def test_broken_and_unsupported_files(tmp_path):
    tone(tmp_path / "Kick.wav")
    (tmp_path / "Snare.wav").write_bytes(b"not audio")
    (tmp_path / "Vox.m4a").write_bytes(b"x")
    (tmp_path / "._Kick.wav").write_bytes(b"macOS junk")
    session = scan(tmp_path, estimate=False)
    assert codes(session, "Snare.wav") == {"unreadable"}
    assert codes(session, "Vox.m4a") == {"unsupported"}
    assert len(session.stems) == 2


def test_stereo_checks(tmp_path):
    x = 0.3 * np.sin(np.arange(48000) / 20)
    sf.write(tmp_path / "Pad.wav", np.stack([x, x], 1), 48000)
    sf.write(tmp_path / "Piano.wav", np.stack([x, 0 * x], 1), 48000)
    session = scan(tmp_path, estimate=False)
    assert "dual-mono" in codes(session, "Pad.wav")
    assert "one-sided" in codes(session, "Piano.wav")


def test_float_overs_are_not_clipping(tmp_path):
    x = 2 * np.sin(np.arange(48000) / 20)
    sf.write(tmp_path / "Pad.wav", x, 48000, subtype="FLOAT")
    assert "over-zero" in codes(scan(tmp_path, estimate=False))
    assert "clipping" not in codes(scan(tmp_path, estimate=False))


def test_same_names_do_not_overwrite_each_other(tmp_path):
    folder = tmp_path / "in"
    tone(folder / "a" / "Vox.wav", freq=200)
    tone(folder / "b" / "vox_v2.wav", freq=300)
    session = scan(folder, estimate=False)
    write(session, tmp_path / "out")
    assert len(list((tmp_path / "out").rglob("*.wav"))) == 2


def test_conflicting_bpm(tmp_path):
    tone(tmp_path / "Kick 120bpm.wav")
    tone(tmp_path / "Bass 140bpm.wav", freq=100)
    session = scan(tmp_path, estimate=False)
    assert session.bpm is None and "bpm-conflict" in codes(session)


def test_unsafe_output_is_refused(tmp_path):
    folder = tmp_path / "in"
    tone(folder / "Kick.wav")
    session = scan(folder, estimate=False)
    with pytest.raises(ValueError, match="outside"):
        write(session, folder / "out")
    full = tmp_path / "full"
    full.mkdir()
    (full / "keep.txt").write_text("x")
    with pytest.raises(ValueError, match="not empty"):
        write(session, full)


def test_json_is_valid(demo, capsys):
    assert main(["check", str(demo), "--json", "--no-estimate"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert len(data["stems"]) == 10


def test_empty_folder(tmp_path):
    assert codes(scan(tmp_path)) >= {"no-audio"}
    assert main(["prep", str(tmp_path)]) == 2


@pytest.mark.parametrize("bpm", [75, 90, 100, 128, 140, 174])
def test_tempo_estimate(bpm):
    from stemprep.music import tempo_from_onsets

    onsets = np.zeros(6000)
    beats = np.arange(0, 60, 60 / bpm)
    onsets[(beats * 100).astype(int)] = 1
    result = tempo_from_onsets(onsets)
    # Half and double time are a matter of taste, so all three are accepted.
    assert any(result == pytest.approx(bpm * f, rel=0.01) for f in (0.5, 1, 2))
