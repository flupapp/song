"""Sound: key, chords, melody, groove, loudness, tone and layers, from the mix and its stems."""

import re
import subprocess
from collections import Counter
from pathlib import Path

import librosa
import numpy as np

SR, HOP = 22050, 512
NOTES = ["C", "C#", "D", "E♭", "E", "F", "F#", "G", "A♭", "A", "B♭", "B"]
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
MODES = {"major (Ionian)": [0, 2, 4, 5, 7, 9, 11], "Lydian": [0, 2, 4, 6, 7, 9, 11], "Mixolydian": [0, 2, 4, 5, 7, 9, 10],
         "natural minor (Aeolian)": [0, 2, 3, 5, 7, 8, 10], "Dorian": [0, 2, 3, 5, 7, 9, 10], "Phrygian": [0, 1, 3, 5, 7, 8, 10],
         "harmonic minor": [0, 2, 3, 5, 7, 8, 11]}
QUALITIES = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10),
             "sus4": (0, 5, 7), "5": (0, 7)}
NUMERALS = ["I", "♭II", "II", "♭III", "III", "IV", "♯IV", "V", "♭VI", "VI", "♭VII", "VII"]
UPPER = ("guitar", "keyboard", "synth", "strings", "brass", "woodwinds")


def db(x) -> float:
    return float(20 * np.log10(max(float(x), 1e-6)))


def load(folder: Path) -> dict:
    stems = {p.stem: librosa.load(p, sr=SR, mono=True)[0] for p in sorted((folder / "stems").glob("*.mp3"))}
    stereo = librosa.load(folder / "full.mp3", sr=SR, mono=False)[0]
    return {"stems": stems, "stereo": stereo, "full": librosa.to_mono(stereo)}


def mix(stems: dict, names) -> np.ndarray:
    parts = [stems[n] for n in names if n in stems]
    size = min(len(p) for p in parts)
    return np.sum([p[:size] for p in parts], axis=0)


def span(signal: np.ndarray, start: float, end: float) -> np.ndarray:
    return signal[int(start * SR) : max(int(start * SR) + 1, int(end * SR))]


def rms(signal: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(signal)))) if len(signal) else 0.0


def loudness(path: Path) -> dict:
    """Broadcast loudness (EBU R128) as ffmpeg measures it."""
    log = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True, errors="replace").stderr.split("Summary:")[-1]
    pick = lambda label: float(re.search(rf"{label}:\s+(-?[\d.]+)", log).group(1))
    return {"lufs": pick("I"), "range": pick("LRA"), "peak": pick("Peak")}


def key_of(profile: np.ndarray) -> dict:
    scores = []
    for tonic in range(12):
        for name, shape in (("major", MAJOR), ("minor", MINOR)):
            scores.append((float(np.corrcoef(np.roll(shape, tonic), profile)[0, 1]), tonic, name))
    scores.sort(reverse=True)
    best, second = scores[0], scores[1]
    tonic, quality = best[1], best[2]
    third = 4 if quality == "major" else 3
    share = profile / profile.sum()
    modes = {n: float(share[[(tonic + s) % 12 for s in steps]].sum()) for n, steps in MODES.items() if third in steps}
    mode = max(modes, key=modes.get)
    pentatonic = [0, 2, 4, 7, 9] if quality == "major" else [0, 3, 5, 7, 10]
    major_tonic = tonic if quality == "major" else (tonic + 3) % 12
    fifths = (major_tonic * 7) % 12
    signature = "no sharps or flats" if fifths == 0 else (f"{fifths} sharps" if fifths <= 6 else f"{12 - fifths} flats")
    return {
        "tonic": tonic, "quality": quality, "name": f"{NOTES[tonic]} {quality}", "fit": round(best[0], 2),
        "runner_up": f"{NOTES[second[1]]} {second[2]}", "mode": mode,
        "pentatonic": float(share[[(tonic + s) % 12 for s in pentatonic]].sum()),
        "in_scale": modes[mode], "signature": signature,
        "relative": f"{NOTES[(tonic + (9 if quality == 'major' else 3)) % 12]} {'minor' if quality == 'major' else 'major'}",
        "neighbours": f"{NOTES[(tonic + 7) % 12]} (dominant), {NOTES[(tonic + 5) % 12]} (subdominant)",
    }


def chord_of(upper: np.ndarray, root: int) -> tuple[str, float]:
    """Colour of the chord on this root, judged from the instruments above the bass."""
    level = upper / (upper.max() + 1e-9)
    at = lambda step: float(level[(root + step) % 12])
    major, minor = at(4), at(3)
    sure = abs(major - minor)
    if max(major, minor) < 0.35:
        return ("sus4", at(5)) if at(5) > 0.6 else ("5", 0.0)
    if major >= minor:
        return ("7" if at(10) > 0.6 else "maj7" if at(11) > 0.6 else ""), sure
    return ("m7" if at(10) > 0.6 else "m"), sure


def numeral(root: int, quality: str, key: dict) -> str:
    step = NUMERALS[(root - key["tonic"]) % 12]
    if quality.startswith("m") and not quality.startswith("maj") or quality == "dim":
        step = step.lower()
    return step + {"7": "7", "maj7": "maj7", "m7": "7", "dim": "°", "sus4": "sus4", "sus2": "sus2", "5": "5"}.get(quality, "")


def function(root: int, key: dict) -> str:
    step = (root - key["tonic"]) % 12
    home = {0: "home", 7: "tension", 11: "tension", 10: "leading home", 5: "moving away", 2: "moving away"}
    return home.get(step, "colour")


def change(previous: tuple, current: tuple) -> str:
    """Transformational name of a triad change: P, L, R, or the distance moved."""
    (a, qa), (b, qb) = previous, current
    if (a, qa) == (b, qb):
        return ""
    ma, mb = qa.startswith("m") and qa != "maj7", qb.startswith("m") and qb != "maj7"
    if a == b:
        return "P (parallel)" if ma != mb and "5" not in (qa, qb) else "same root, new colour"
    if ma != mb:
        minor, major = (a, b) if ma else (b, a)
        if (minor - major) % 12 == 9:
            return "R (relative)"
        if (minor - major) % 12 == 4:
            return "L (leading tone)"
    return f"T{(b - a) % 12} (up {(b - a) % 12} semitones)"


def harmony(data: dict, bars: list[tuple]) -> dict:
    """Chords per bar. The bass gives the root; the instruments above it give the colour."""
    upper, bass = mix(data["stems"], UPPER), data["stems"]["bass"]
    tuning = float(librosa.estimate_tuning(y=upper + bass[: len(upper)], sr=SR))
    high = librosa.feature.chroma_cqt(y=upper, sr=SR, hop_length=HOP, tuning=tuning)
    low = librosa.feature.chroma_cqt(y=bass, sr=SR, hop_length=HOP, tuning=tuning, fmin=librosa.note_to_hz("C1"), n_octaves=4)

    def weighted(chroma, signal):
        loud = librosa.feature.rms(y=signal, hop_length=HOP)[0]
        size = min(len(loud), chroma.shape[1])
        total = chroma[:, :size] @ loud[:size]
        return total / total.sum()

    # Equal say for bass and upper parts, so a loud bass line does not decide the key alone.
    key = key_of(weighted(high, upper) + weighted(low, bass))
    out, previous = [], None
    for start, end in bars:
        a, b = librosa.time_to_frames([start, end], sr=SR, hop_length=HOP)
        has_bass, has_upper = rms(span(bass, start, end)) > 0.006, rms(span(upper, start, end)) > 0.006
        if not has_bass:
            out.append(None)
            continue
        root = int(low[:, a : b + 1].mean(axis=1).argmax())
        quality, sure = chord_of(high[:, a : b + 1].mean(axis=1), root) if has_upper else ("5", 0.0)
        out.append({
            "root": root, "quality": quality, "name": NOTES[root] + quality, "roman": numeral(root, quality, key),
            "function": function(root, key), "sure": round(min(1.0, sure), 2),
            "set": "{" + ",".join(map(str, QUALITIES[quality])) + "}",
            "move": change(previous, (root, quality)) if previous else "",
        })
        previous = (root, quality)
    return {"key": key, "tuning_cents": round(tuning * 100), "a4": round(440 * 2 ** (tuning / 12), 1), "chords": out}


def progression(chords: list, key: dict) -> dict:
    named = [c["roman"] if c else "-" for c in chords]
    loops = Counter()
    for size in (4, 2):
        for i in range(0, len(named) - size + 1, size):
            part = named[i : i + size]
            if "-" not in part:
                loops[" ".join(part)] += 1
        if loops and loops.most_common(1)[0][1] > 2:
            break
        loops.clear()
    changes = sum(1 for a, b in zip(chords, chords[1:]) if a and b and (a["root"], a["quality"]) != (b["root"], b["quality"]))
    pairs = sum(1 for a, b in zip(chords, chords[1:]) if a and b)
    return {"loop": loops.most_common(1)[0] if loops else ("no repeating loop", 0), "changes_per_bar": changes / max(1, pairs)}


def cadence(before: dict | None, last: dict | None, key: dict) -> str:
    if not before or not last:
        return "no chord"
    a, b = (before["root"] - key["tonic"]) % 12, (last["root"] - key["tonic"]) % 12
    if b == 0:
        return {7: "authentic (V to I)", 5: "plagal (IV to I)", 10: "♭VII to home", 0: "stays home"}.get(a, "returns home")
    if b == 7:
        return "half (stops on V)"
    if a == 7 and b in (8, 9):
        return "deceptive (V to VI)"
    return "open (ends away from home)"


def melody(signal: np.ndarray, lowest: str = "C2", highest: str = "C6") -> dict:
    """Pitch track of one line (voice or bass), cut into notes."""
    f0, voiced, sure = librosa.pyin(signal, sr=SR, fmin=librosa.note_to_hz(lowest), fmax=librosa.note_to_hz(highest),
                                    frame_length=4096, hop_length=HOP)
    loud = librosa.feature.rms(y=signal, hop_length=HOP)[0][: len(f0)]
    midi = np.where(voiced & (sure > 0.2) & (loud > 0.01), librosa.hz_to_midi(np.where(np.isnan(f0), 1.0, f0)), np.nan)
    times = librosa.frames_to_time(np.arange(len(midi)), sr=SR, hop_length=HOP)
    notes, i = [], 0
    while i < len(midi):
        if np.isnan(midi[i]):
            i += 1
            continue
        j = i + 1
        while j < len(midi) and not np.isnan(midi[j]) and abs(midi[j] - np.median(midi[i:j])) < 0.8:
            j += 1
        if j - i >= 3:
            part = midi[i:j]
            notes.append({"start": float(times[i]), "end": float(times[min(j, len(times) - 1)]), "midi": int(round(float(np.median(part)))),
                          "wobble": float(np.std(part)), "vibrato": vibrato(part)})
        i = j
    return {"notes": notes, "midi": midi, "times": times}


def vibrato(part: np.ndarray) -> bool:
    """A regular 4 to 8 Hz shake on a held note."""
    if len(part) < 20:
        return False
    flat = part - np.polyval(np.polyfit(np.arange(len(part)), part, 1), np.arange(len(part)))
    spectrum = np.abs(np.fft.rfft(flat, 256))
    rates = np.fft.rfftfreq(256, HOP / SR)
    peak = rates[spectrum[1:].argmax() + 1]
    return bool(4 <= peak <= 8 and 0.15 < np.std(flat) < 1.0)


def melody_facts(notes: list[dict], key: dict) -> dict:
    if len(notes) < 4:
        return {}
    pitches = np.array([n["midi"] for n in notes])
    steps = [b["midi"] - a["midi"] for a, b in zip(notes, notes[1:]) if b["start"] - a["end"] < 0.6]
    kinds = Counter("repeat" if s == 0 else "step" if abs(s) <= 2 else "skip" if abs(s) <= 4 else "leap" for s in steps)
    total = max(1, sum(kinds.values()))
    cells = Counter(tuple(steps[i : i + 3]) for i in range(len(steps) - 2) if any(steps[i : i + 3]))
    degrees = Counter((int(p) - key["tonic"]) % 12 for p in pitches)
    name = lambda m: f"{NOTES[m % 12]}{m // 12 - 1}"
    low, high = int(np.percentile(pitches, 2)), int(np.percentile(pitches, 98))
    return {
        "range": f"{name(low)} to {name(high)}, {high - low} semitones",
        "tessitura": f"{name(int(np.percentile(pitches, 25)))} to {name(int(np.percentile(pitches, 75)))}",
        "median": name(int(np.median(pitches))),
        "intervals": {k: round(100 * kinds[k] / total) for k in ("repeat", "step", "skip", "leap")},
        "direction": round(100 * sum(s > 0 for s in steps) / max(1, sum(s != 0 for s in steps))),
        "motifs": [(" ".join(f"{s:+d}" for s in c), n) for c, n in cells.most_common(3) if n >= 3],
        "degrees": [(NUMERALS[d], round(100 * n / len(pitches))) for d, n in degrees.most_common(4)],
        "held_wobble": round(float(np.median([n["wobble"] for n in notes])) * 100),
        "vibrato": sum(n["vibrato"] for n in notes),
        "staccato": round(100 * sum(n["end"] - n["start"] < 0.15 for n in notes) / len(notes)),
        "note_length": round(float(np.median([n["end"] - n["start"] for n in notes])), 2),
    }


def beat_phase(times: np.ndarray, beats: np.ndarray) -> np.ndarray:
    i = np.clip(np.searchsorted(beats, times, side="right") - 1, 0, len(beats) - 2)
    return (times - beats[i]) / (beats[i + 1] - beats[i])


def groove(data: dict, beats: np.ndarray, positions: np.ndarray) -> dict:
    drums, bass = data["stems"]["drums"], data["stems"]["bass"]
    hits = librosa.onset.onset_detect(y=drums, sr=SR, hop_length=HOP, units="time", backtrack=False)
    hits = hits[(hits > beats[0]) & (hits < beats[-1])]
    phase = beat_phase(hits, beats) % 1
    on = float(np.mean((phase < 0.12) | (phase > 0.88))) if len(hits) else 0.0
    half = phase[(phase > 0.38) & (phase < 0.78)]
    offbeat = float(np.median(half)) if len(half) > 10 else None
    quarter = float(np.mean(((phase > 0.18) & (phase < 0.32)) | ((phase > 0.68) & (phase < 0.82)))) if len(hits) else 0.0
    spectrum = np.abs(librosa.stft(drums, hop_length=HOP))
    freqs = librosa.fft_frequencies(sr=SR)
    band = lambda lo, hi: spectrum[(freqs >= lo) & (freqs < hi)].sum(axis=0)
    at = librosa.time_to_frames(beats, sr=SR, hop_length=HOP)
    peak = lambda env: np.array([env[max(0, a - 1) : a + 4].max() if a < len(env) else 0 for a in at])
    kick, snare = peak(band(30, 130)), peak(band(1500, 6000))
    everything = peak(band(30, 6000))
    playing = everything > 0.15 * np.percentile(everything, 90)
    heard = playing & (kick > 0.15 * np.percentile(kick, 90))
    back = snare[np.isin(positions, (2, 4))].mean() / (snare[np.isin(positions, (1, 3))].mean() + 1e-9)
    bass_hits = librosa.onset.onset_detect(y=bass, sr=SR, hop_length=HOP, units="time")
    bass_hits = bass_hits[(bass_hits > beats[0]) & (bass_hits < beats[-1])]
    bass_phase = beat_phase(bass_hits, beats) % 1
    # Sidechain: how much the melodic layers duck right on the beat.
    bed = mix(data["stems"], ("bass", "synth", "strings", "keyboard"))
    env = librosa.feature.rms(y=bed, frame_length=1024, hop_length=256)[0]
    when = librosa.frames_to_time(np.arange(len(env)), sr=SR, hop_length=256)
    keep = (when > beats[0]) & (when < beats[-1]) & (env > 0.02)
    where = beat_phase(when[keep], beats) % 1
    duck = float(env[keep][where < 0.15].mean() / (env[keep][(where > 0.4) & (where < 0.6)].mean() + 1e-9))
    return {
        "hits_per_beat": len(hits) / max(1, len(beats)), "on_beat": on, "sixteenths": quarter,
        "offbeat": offbeat, "kick_every_beat": float(heard.sum() / max(1, playing.sum())), "backbeat": float(back),
        "bass_syncopation": float(np.mean((bass_phase > 0.15) & (bass_phase < 0.85))) if len(bass_hits) else 0.0,
        "duck": duck,
    }


def tone(signal: np.ndarray) -> dict | None:
    loud = librosa.feature.rms(y=signal, hop_length=HOP)[0]
    keep = loud > max(0.008, 0.1 * np.percentile(loud, 98))
    if keep.sum() < 20:
        return None
    spec = np.abs(librosa.stft(signal, hop_length=HOP))[:, : len(keep)]
    spec, keep = spec[:, keep[: spec.shape[1]]], keep
    centre = float(np.median(librosa.feature.spectral_centroid(S=spec, sr=SR)))
    rolloff = float(np.median(librosa.feature.spectral_rolloff(S=spec, sr=SR)))
    flat = float(np.median(librosa.feature.spectral_flatness(S=spec)))
    power = (spec**2).sum(axis=1)
    freqs = librosa.fft_frequencies(sr=SR)
    share = lambda lo, hi: round(100 * float(power[(freqs >= lo) & (freqs < hi)].sum() / power.sum()))
    onsets = librosa.onset.onset_detect(y=signal, sr=SR, hop_length=HOP, units="frames", backtrack=True)
    env = librosa.feature.rms(y=signal, frame_length=1024, hop_length=128)[0]
    rises = []
    for frame in onsets:
        a = frame * HOP // 128
        window = env[a : a + 40]
        if len(window) > 5 and window.max() > 0.02:
            rises.append(int(window.argmax()) * 128 / SR * 1000)
    return {"brightness": round(centre), "rolloff": round(rolloff), "noisiness": round(flat, 3),
            "low": share(0, 250), "mid": share(250, 2500), "high": share(2500, SR / 2),
            "attack_ms": round(float(np.median(rises))) if rises else None}


def width(stereo: np.ndarray, start: float, end: float) -> float:
    left, right = stereo[0][int(start * SR) : int(end * SR)], stereo[1][int(start * SR) : int(end * SR)]
    return rms((left - right) / 2) / (rms((left + right) / 2) + 1e-9)
