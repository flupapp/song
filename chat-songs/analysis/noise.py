"""AI noise: hiss, fizz and smear in the mix and the voice, set against real human recordings.

These are signal measurements, not an AI detector: each one is something generated audio tends to
get wrong, and only its distance from the human references means anything.
"""

import json
from pathlib import Path

import librosa
import numpy as np

SR, VOICE_SR = 44100, 16000
# Public-licence recordings shipped for librosa's examples.
MUSIC_REFERENCES = ("fishin", "vibeace", "choice", "brahms", "sweetwaltz", "pistachio")
VOICE_REFERENCES = ("libri1", "libri2", "libri3")

# name: (what it means, unit, True when a higher number is worse)
MIX = {
    "hiss": ("Steady noise that never goes away, 6 to 14 kHz", "dB under the music", True),
    "fizz": ("How noise-like the top end is, 6 to 14 kHz", "0 tone, 1 pure noise", True),
    "smear": ("Left and right disagreeing in the top end (phasey, watery)", "0 none, 1 total", True),
}
VOICE = {
    "clarity": ("Tone against noise while voiced (harmonics-to-noise)", "dB", False),
    "grain": ("How noise-like the voice's top is, 3 to 7.5 kHz", "0 tone, 1 pure noise", True),
    "gaps": ("Noise left between words", "dB under the voice", True),
}


def frames_power(signal: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    spec = librosa.stft(signal, n_fft=2048, hop_length=512)
    return spec, np.abs(spec) ** 2, librosa.fft_frequencies(sr=sr, n_fft=2048)


def mix_noise(stereo: np.ndarray) -> dict:
    left, right = (stereo[0], stereo[1]) if stereo.ndim == 2 else (stereo, stereo)
    spec_l, power_l, freqs = frames_power(left, SR)
    spec_r, power_r, _ = frames_power(right, SR)
    power = (power_l + power_r) / 2
    total = power.sum(axis=0)
    loud = total > np.percentile(total[total > 0], 40)
    top = (freqs >= 6000) & (freqs < 14000)
    # Minimum statistics: what each bin never drops below is the steady floor.
    floor = np.percentile(power[top], 5, axis=1).sum()
    cross = np.real(spec_l[top][:, loud] * np.conj(spec_r[top][:, loud])).sum(axis=0)
    scale = np.sqrt(power_l[top][:, loud].sum(axis=0) * power_r[top][:, loud].sum(axis=0)) + 1e-12
    return {
        "hiss": round(float(10 * np.log10(floor / total[loud].mean() + 1e-12)), 1),
        "fizz": round(float(np.median(librosa.feature.spectral_flatness(S=np.sqrt(power[top][:, loud])))), 3),
        "smear": round(float(1 - np.median(cross / scale)), 3),
    }


def voice_noise(signal: np.ndarray) -> dict:
    """Signal must be mono at 16 kHz, the rate the speech references have."""
    size, hop = 640, 320
    frames = librosa.util.frame(signal, frame_length=size, hop_length=hop).T * np.hanning(size)
    level = np.sqrt((frames**2).mean(axis=1))
    loud = level > 0.15 * np.percentile(level, 95)
    spectrum = np.fft.rfft(frames[loud], 2 * size)
    auto = np.fft.irfft(np.abs(spectrum) ** 2)[:, :size]
    window = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(size), 2 * size)) ** 2)[:size]
    auto = (auto / (auto[:, :1] + 1e-12)) / (window / window[0])
    peak = auto[:, VOICE_SR // 500 : VOICE_SR // 70].max(axis=1)
    voiced = peak > 0.45
    ratio = np.clip(peak[voiced], 0.01, 0.999)
    freqs = np.fft.rfftfreq(2 * size, 1 / VOICE_SR)
    top = (freqs >= 3000) & (freqs < 7500)
    magnitude = np.abs(spectrum[voiced][:, top]).T + 1e-9
    quiet = level[level > 1e-5]
    return {
        "clarity": round(float(np.median(10 * np.log10(ratio / (1 - ratio)))), 1),
        "grain": round(float(np.median(librosa.feature.spectral_flatness(S=magnitude))), 3),
        "gaps": round(float(20 * np.log10(np.percentile(quiet, 5) / np.percentile(level, 95))), 1),
    }


def references(cache: Path) -> dict:
    """The same measurements on human recordings, computed once."""
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    out = {
        "mix": {n: mix_noise(librosa.load(librosa.ex(n, hq=True), sr=SR, mono=False)[0]) for n in MUSIC_REFERENCES},
        "voice": {n: voice_noise(librosa.load(librosa.ex(n, hq=True), sr=VOICE_SR)[0]) for n in VOICE_REFERENCES},
    }
    cache.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def compare(values: dict, humans: dict, meanings: dict) -> list[dict]:
    """Each measurement with the human span and whether it is noisier than every reference."""
    rows = []
    for name, (meaning, unit, high_is_worse) in meanings.items():
        span = [h[name] for h in humans.values()]
        low, high = min(span), max(span)
        worse = values[name] > high if high_is_worse else values[name] < low
        rows.append({"name": name, "meaning": meaning, "unit": unit, "value": values[name],
                     "low": low, "high": high, "worse": bool(worse), "higher_is_worse": high_is_worse})
    return rows
