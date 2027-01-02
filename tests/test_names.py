import pytest

from stemprep.hints import find_bpm, find_key, parse_key, short_key
from stemprep.naming import clean_name, drop_shared_prefix, tokenize


def clean(name, folder=()):
    return clean_name(tokenize(name), list(folder), name)


@pytest.mark.parametrize(
    ("raw", "text", "group"),
    [
        ("01_kick_FINAL_v2", "Kick", "Drums"),
        ("Bass Drum", "Bass_Drum", "Drums"),
        ("synth-bass 48k 24bit", "Synth_Bass", "Bass"),
        ("808", "808", "Bass"),
        ("808s", "808_S", "Bass"),
        ("LeadVox", "Lead_Vox", "Vocals"),
        ("Vox dbl L", "Vox_Dbl_L", "Backing Vocals"),
        ("Gtr2 double", "Gtr_2_Double", "Guitars"),
        ("Vocal FX", "Vocal_FX", "Vocals"),
        ("Audio 3 Snare", "Snare", "Drums"),
        ("Piano_120bpm_Am", "Piano", "Keys"),
        ("Strings", "Strings", "Orchestral"),
        ("Gesang Strophe", "Gesang_Strophe", "Vocals"),
        ("Zauberwald", "Zauberwald", "Other"),
    ],
)
def test_clean_name(raw, text, group):
    result = clean(raw)
    assert (result.text, result.group, result.unclear) == (text, group, False)


@pytest.mark.parametrize("raw", ["Audio 1", "Track_05", "03", "untitled", "Inst 2 final"])
def test_unclear_names(raw):
    assert clean(raw).unclear


def test_folder_gives_the_group():
    result = clean("03", folder=["Drums"])
    assert result.unclear and result.group == "Drums"


def test_song_title_is_removed():
    names = [tokenize(n) for n in ("Night Drive 1-Kick", "Night Drive 2-Bass", "Night Drive 3-Vox")]
    assert drop_shared_prefix(names) == [["Kick"], ["Bass"], ["Vox"]]


def test_shared_instrument_is_kept():
    names = [["Vox", "Lead"], ["Vox", "2"], ["Vox", "Harmony"]]
    assert drop_shared_prefix(names) == names


@pytest.mark.parametrize(
    ("text", "bpm"),
    [("song_128bpm", 128), ("92.5 BPM", 92.5), ("BPM-140", 140), ("Kick 01", None), ("999bpm", None)],
)
def test_find_bpm(text, bpm):
    assert find_bpm(text) == bpm


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("song_F#min", "F# minor"),
        ("Bb major", "Bb major"),
        ("song 120bpm C#m", "C# minor"),
        ("Who Am I", None),
        ("fis-moll", "F# minor"),
        ("H-Moll", "B minor"),
        ("B-Dur", "Bb major"),
        ("Bass Drum", None),
    ],
)
def test_find_key(text, key):
    assert find_key(text) == key


def test_parse_key():
    assert parse_key("am") == "A minor"
    assert parse_key("Bb") == "Bb major"
    assert short_key("Bb major") == "Bbmaj"
    with pytest.raises(ValueError):
        parse_key("X9")
