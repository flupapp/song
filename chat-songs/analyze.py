#!/usr/bin/env python3
"""Characterise every song in the dashboard and library and write songs/analysis/data/.

    songs/.venv/Scripts/python.exe songs/analyze.py [song id ...]

Songs with audio (songs/guide/<slug>/full.mp3 and stems/) get every measurement. Ledger takes with
saved word and beat timings (out/<chatter>/<song>/takes/) get rhythm, form and words. Songs never
generated get words only. Needs ffmpeg and songs/.venv (numpy, scipy, librosa, soundfile, cmudict).
"""

import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from analysis import text as words_of
from compose import sung_lines
from guide import renumber
from guide import words as timed_words
from prosody import SAY_AS

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "analysis" / "data"

# (group, aspect, needs, what it means). needs: words < timing < audio.
ASPECTS = [
    ("AI check", "Sounds too AI?", "words", "A plain answer from the checks below."),
    ("AI check", "Stock AI phrases in the lyrics", "words", "Words and sentence shapes that give generated lyrics away."),
    ("AI check", "AI sound, listener's score", "timing", "Suno's listener, 1 passes as human, 10 obviously AI."),
    ("AI check", "AI noise in the song", "timing", "The listener's noise score; with audio, hiss, fizz and smear against human recordings."),
    ("AI check", "AI noise in the vocals", "audio", "The voice layer alone: listener, and measurements against human speech."),
    ("Pitch", "Tuning reference", "audio", "What the note A is tuned to. 440 Hz is standard."),
    ("Pitch", "Vocal range", "audio", "Lowest to highest sung note."),
    ("Pitch", "Tessitura", "audio", "Where the voice spends half its time."),
    ("Pitch", "Median pitch", "audio", "The middle note of the voice."),
    ("Scales and key", "Key", "audio", "The home note and whether it sounds major or minor."),
    ("Scales and key", "Mode", "audio", "Which seven-note scale the notes fit best."),
    ("Scales and key", "Notes inside the scale", "audio", "Share of the sound that uses the scale's own notes."),
    ("Scales and key", "Pentatonic share", "audio", "Share on the five safest notes of the key."),
    ("Scales and key", "Key signature", "audio", "Sharps or flats you would write."),
    ("Scales and key", "Circle of fifths neighbours", "audio", "Closest keys to move to, and the key sharing the same notes."),
    ("Scales and key", "Most sung scale degrees", "audio", "Which steps of the key the melody leans on. I is home."),
    ("Rhythm and meter", "Tempo", "timing", "Beats per minute."),
    ("Rhythm and meter", "Tempo steadiness", "timing", "How much the beat length varies."),
    ("Rhythm and meter", "Meter", "timing", "Beats per bar."),
    ("Rhythm and meter", "Bars", "timing", "How many groups of beats the song has."),
    ("Rhythm and meter", "Beat labels corrected", "timing", "Beats Suno numbered off the bar pattern, renumbered here."),
    ("Rhythm and meter", "Line length", "timing", "How long a sung line lasts."),
    ("Rhythm and meter", "Syllables per beat", "timing", "How dense the singing is."),
    ("Rhythm and meter", "Stressed syllables on the beat", "timing", "Share of strong syllables that land on a beat."),
    ("Rhythm and meter", "Syncopation of the voice", "timing", "Share of strong syllables landing between beats."),
    ("Rhythm and meter", "Pickups", "timing", "Lines that start just before the bar, pulling into it."),
    ("Rhythm and meter", "Rests between lines", "timing", "Silence before a line, in beats."),
    ("Rhythm and meter", "Kick on every beat", "audio", "Four-on-the-floor, counted only where the drums are playing."),
    ("Rhythm and meter", "Backbeat", "audio", "How much stronger the snare band is on beats 2 and 4."),
    ("Rhythm and meter", "Drum density", "audio", "Drum hits per beat."),
    ("Rhythm and meter", "Swing", "audio", "Where the off-beat falls. 50% is straight, 67% is swung."),
    ("Rhythm and meter", "Sixteenth-note hits", "audio", "Share of drum hits on quarter-of-a-beat positions."),
    ("Rhythm and meter", "Bass syncopation", "audio", "Share of bass notes starting off the beat."),
    ("Melody", "Intervals", "audio", "How the voice moves from note to note."),
    ("Melody", "Upward movement", "audio", "Share of note changes that go up."),
    ("Melody", "Line contours", "audio", "The shape each sung line draws."),
    ("Melody", "Repeated motifs", "audio", "Short note patterns that come back, in semitones."),
    ("Chords and harmony", "Main chord loop", "audio", "The progression that repeats, as steps of the key."),
    ("Chords and harmony", "Harmonic rhythm", "audio", "How often the chord changes."),
    ("Chords and harmony", "Chord qualities", "audio", "Major, minor, sevenths and others."),
    ("Chords and harmony", "Chord functions", "audio", "Home, moving away, tension or colour."),
    ("Chords and harmony", "Thirds heard", "audio", "Bars where major or minor could be told. The root always follows the bass, so inversions are not detected."),
    ("Chords and harmony", "Cadences", "audio", "How each section's last chords close."),
    ("Consonance and counterpoint", "Melody notes inside the chord", "audio", "Higher is smoother, lower is tenser."),
    ("Consonance and counterpoint", "Consonance with the bass", "audio", "Share of sung notes forming a stable interval with the bass."),
    ("Consonance and counterpoint", "Voice against bass motion", "audio", "Whether the two lines move together, apart, or one holds."),
    ("Timbre", "Brightness", "audio", "Centre of the frequencies. Higher sounds sharper."),
    ("Timbre", "Frequency balance", "audio", "Energy in low, middle and high ranges."),
    ("Timbre", "Noisiness", "audio", "0 is pure tone, 1 is hiss."),
    ("Timbre", "Voice tone", "audio", "Brightness of the vocal layer."),
    ("Timbre", "Attack of each layer", "audio", "Milliseconds a note takes to reach full strength."),
    ("Dynamics", "Loudness", "audio", "Integrated loudness (LUFS), as streaming services measure it."),
    ("Dynamics", "Loudness range", "audio", "Difference between quiet and loud passages."),
    ("Dynamics", "True peak", "audio", "The highest point of the signal."),
    ("Dynamics", "Dynamic marks by section", "audio", "Classical soft-to-loud letters, relative to this song."),
    ("Dynamics", "Builds and drops", "audio", "Where loudness climbs or falls sharply."),
    ("Articulation and ornament", "Note length", "audio", "Typical sung note."),
    ("Articulation and ornament", "Clipped notes", "audio", "Share of very short (staccato) notes."),
    ("Articulation and ornament", "Pitch steadiness", "audio", "Wobble inside a note. Talk-sung voices wobble more."),
    ("Articulation and ornament", "Vibrato", "audio", "Held notes with a regular shake."),
    ("Texture and orchestration", "Layers at once", "audio", "Typical and most instruments playing together."),
    ("Texture and orchestration", "Texture type", "audio", "One line, a melody with accompaniment, or several lines."),
    ("Texture and orchestration", "Who plays where", "audio", "Share of bars each layer is heard."),
    ("Form", "Section plan", "words", "The order of sections."),
    ("Form", "Form letters", "words", "Same letter means the same kind of section."),
    ("Form", "Section lengths", "timing", "Bars per section."),
    ("Form", "Repetition", "words", "Share of lines that come back."),
    ("Form", "Golden-ratio point", "timing", "What happens 61.8% through, where climaxes often sit."),
    ("Words and prosody", "Syllables per line", "words", "Shortest, typical and longest."),
    ("Words and prosody", "Poetic foot", "words", "The stress pattern lines lean toward."),
    ("Words and prosody", "Rhyme schemes", "words", "End-rhyme letters per section."),
    ("Words and prosody", "Rhyme types", "words", "Exact, near, or a word repeated."),
    ("Words and prosody", "Internal rhyme", "words", "Lines with a rhyme inside them."),
    ("Words and prosody", "Alliteration", "words", "Neighbouring stressed words starting with the same sound."),
    ("Words and prosody", "Hook", "words", "The most repeated line."),
    ("Words and prosody", "Vocabulary variety", "words", "Different words as a share of all words."),
    ("Words and prosody", "Favourite words", "words", "Most used meaningful words."),
    ("Words and prosody", "Where the focus falls", "timing", "Words that get stress, a strong beat, length or volume."),
    ("Sound production", "Stereo width", "audio", "How spread out left to right."),
    ("Sound production", "Sidechain pumping", "audio", "How much the backing ducks on each beat."),
    ("Expression and genre", "Energy shape", "audio", "Which sections push and which rest."),
    ("Expression and genre", "Genre and mood heard", "audio", "Suno's tagging model."),
    ("Expression and genre", "Style requested", "words", "What the request asked for."),
    ("Analysis methods", "Pitch-class sets", "audio", "Set-theory names of the chords used."),
    ("Analysis methods", "Chord transformations", "audio", "Neo-Riemannian moves between chords: P, L, R."),
    ("Analysis methods", "Notation", "audio", "Lead sheet on the Bars tab and a MIDI file of melody and chords."),
]

# Parts of the article that no measurement of one recording can give.
CANNOT = [
    ("Analysis methods", "Schenkerian reduction", "A trained analyst's interpretation; there is no mechanical procedure."),
    ("Analysis methods", "Serialism", "A composing method. A tonal song has no tone row to find."),
    ("Analysis methods", "Semiotics and meaning", "What sounds signify depends on culture and listener. The topic pages give a model's reading of the words."),
    ("Analysis methods", "Listener perception and emotion", "Needs people. Run a chat poll and log it on the Training page."),
    ("Rhythm and meter", "Polyrhythm", "Two meters at once cannot be told apart reliably from a mixed recording."),
    ("Pitch", "Other tuning systems", "Suno output is measured against equal temperament only."),
    ("Articulation and ornament", "Performance technique and improvisation", "There is no performer: the audio is generated."),
    ("Analysis methods", "History of theory", "About scholars and traditions, not a property of a song."),
]


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def sources() -> list[dict]:
    found = []
    for folder in sorted((ROOT / "guide").iterdir()):
        if not (folder / "full.mp3").exists():
            continue
        clip = read(folder / "clip.json")
        notes = folder / "notes.json"
        meta = clip["metadata"]
        found.append({
            "id": folder.name, "title": clip["title"], "kind": "audio", "folder": folder, "url": clip["song_url"],
            "lyrics": meta.get("lyrics") or clip.get("lyrics", ""), "style": meta.get("style") or clip.get("style", ""),
            "align": folder / "align.json", "analysis": folder / "analysis.json",
            "sections": read(notes)["sections"] if notes.exists() else None,
        })
    for item in found:
        folder = item["folder"]
        item["listens"] = {k: folder / f"ai-{k}.json" for k in ("mix", "vocals", "mix-again")}
    for entry in read(ROOT / "ledger.json") if (ROOT / "ledger.json").exists() else []:
        folder = Path(entry["dir"])
        payload = read(folder / "payload.json")
        base = {"lyrics": payload["lyrics"], "style": payload["style"], "sections": None}
        takes = [c for c in entry["suno"] if (folder / "takes" / f"{c[:8]}.align.json").exists()]
        for n, clip in enumerate(takes, 1):
            found.append(base | {
                "id": f"{folder.name}-take{n}", "title": f"{entry['title']} (take {n})", "kind": "timing", "folder": folder,
                "url": f"https://suno.com/song/{clip}", "align": folder / "takes" / f"{clip[:8]}.align.json",
                "analysis": folder / "takes" / f"{clip[:8]}.analysis.json",
                "listens": {"mix": folder / "takes" / f"{clip[:8]}.ai-mix.json"},
            })
        if not takes:
            found.append(base | {"id": folder.name, "title": entry["title"], "kind": "words", "folder": folder, "url": None})
    return found + library({s["url"] for s in found})


def library(known: set) -> list[dict]:
    """Public songs fetched without audio: songs/library/<clip id>/."""
    listing = ROOT / "library" / "public.json"
    if not listing.exists():
        return []
    out = []
    for item in read(listing):
        folder = ROOT / "library" / item["id"]
        url = f"https://suno.com/song/{item['id']}"
        if url in known or not (folder / "clip.json").exists():
            continue
        clip = read(folder / "clip.json")
        meta = clip.get("metadata") or {}
        analysis = read(folder / "analysis.json") if (folder / "analysis.json").exists() else {}
        out.append({
            "id": item["id"], "title": item.get("title") or "Untitled", "folder": folder, "url": url, "sections": None,
            "kind": "timing" if len(analysis.get("beats") or []) > 8 else "words",
            "lyrics": meta.get("lyrics") or clip.get("lyrics") or "", "style": meta.get("style") or clip.get("style") or "",
            "align": folder / "align.json", "analysis": folder / "analysis.json", "listens": {"mix": folder / "ai-mix.json"},
            "plays": item.get("plays") or 0, "likes": item.get("likes") or 0,
        })
    return out


def norm(line: str) -> str:
    return " ".join(words_of.clean(w) for w in words_of.WORD.findall(line))


def build_lines(song: dict) -> list[dict]:
    lines = words_of.parse_lyrics(song["lyrics"])
    for line in lines:
        line |= words_of.analyse_line(line["text"])
    words_of.schemes(lines)
    if song["kind"] == "words" or not song["align"].exists():
        return lines
    align = read(song["align"])
    sung = sung_lines(align.get("words") or [])
    words = timed_words(align.get("words") or [])
    matcher = SequenceMatcher(None, [norm(x["text"]) for x in lines], [norm(x["text"]) for x in sung], autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for k in range(size):
            line, timing = lines[a + k], sung[b + k]
            if line["direction"] or timing["end"] <= timing["start"]:
                continue
            line["start"], line["end"] = timing["start"], timing["end"]
            line["timed"] = [w for w in words if timing["start"] - 0.01 <= w[0] <= timing["end"] - 0.01 and words_of.WORD.search(w[2])]
    return lines


class Grid:
    """The song's beats, and where any moment sits among them."""

    def __init__(self, beats: list[dict], duration: float):
        self.times = np.array([b["time_s"] for b in beats])
        positions, self.relabelled = renumber(beats)
        self.positions = np.array(positions)
        self.size = max(positions)
        self.duration = duration
        self.downbeats = [float(t) for t, p in zip(self.times, self.positions) if p == 1]
        self.bar_seconds = float(np.median(np.diff(self.downbeats)))
        ends = self.downbeats[1:] + [min(duration, self.downbeats[-1] + self.bar_seconds)]
        self.bars = list(zip(self.downbeats, ends))

    def index(self, t: float) -> tuple[int, float]:
        i = int(np.clip(np.searchsorted(self.times, t, side="right") - 1, 0, len(self.times) - 2))
        return i, float((t - self.times[i]) / (self.times[i + 1] - self.times[i]))

    def count(self, t: float) -> float:
        i, f = self.index(t)
        return i + f

    def position(self, t: float) -> float:
        """Beat within the bar: 1.0 is the downbeat, 4.5 the last 'and'."""
        i, f = self.index(t)
        return float(self.positions[i]) + f

    def bar_of(self, t: float) -> int:
        return int(np.searchsorted(self.downbeats, t + 0.05, side="right"))


def landing(position: float) -> str:
    part = position % 1
    if part <= 0.17 or part >= 0.83:
        return "beat"
    return "and" if 0.33 <= part <= 0.67 else "between"


def time_lines(lines: list[dict], grid: Grid) -> None:
    previous = None
    for line in lines:
        if "start" not in line:
            continue
        seconds = line["end"] - line["start"]
        beats = grid.count(line["end"]) - grid.count(line["start"])
        hits, placed = [], []
        for start, end, word in line["timed"]:
            marks = words_of.stresses(words_of.WORD.search(word).group(0))
            step = (end - start) / len(marks)
            strong = start + step * marks.index(1) if 1 in marks else start
            position = grid.position(strong)
            where = landing(position)
            if 1 in marks:
                hits.append((where, round(position) if where == "beat" else 0))
            placed.append({"w": word, "s": round(start, 3), "e": round(end, 3), "pos": round(grid.position(start), 2),
                           "stress": 1 in marks, "lands": where, "beat": (round(position) - 1) % 4 + 1 if where == "beat" else 0,
                           "long": step, "strong_at": strong})
        total = max(1, len(hits))
        start_pos = grid.position(line["start"])
        line |= {
            "seconds": round(seconds, 2), "beats": round(beats, 1), "bars": round(beats / 4, 2),
            "per_second": round(line["syllables"] / seconds, 1) if seconds else 0,
            "per_beat": round(line["syllables"] / beats, 2) if beats > 0.2 else 0,
            "starts_on": round((start_pos - 1) % 4 + 1, 1), "pickup": start_pos >= 4.25,
            "rest": round(max(0.0, grid.count(line["start"]) - grid.count(previous)), 1) if previous is not None else 0.0,
            "on_beat": round(100 * sum(w == "beat" for w, _ in hits) / total),
            "syncopated": round(100 * sum(w != "beat" for w, _ in hits) / total),
            "bar": grid.bar_of(line["start"]), "words": placed,
        }
        previous = line["end"]


def focus(lines: list[dict], level=None, pitch=None) -> None:
    """Rank each word by stress, strong beat, length, and (with audio) volume and pitch."""
    for line in lines:
        placed = line.get("words") if "start" in line else None
        if not placed or not isinstance(placed[0], dict):
            continue
        columns = {"long": [w["long"] for w in placed]}
        if level:
            columns["loud"] = [level(w["s"], w["e"]) for w in placed]
            columns["high"] = [pitch(w["s"], w["e"]) for w in placed]
        z = {}
        for name, values in columns.items():
            v = np.array(values, dtype=float)
            v = np.where(np.isnan(v), np.nanmean(v) if np.isfinite(v).any() else 0.0, v)
            z[name] = (v - v.mean()) / (v.std() + 1e-9)
        scores = []
        for i, w in enumerate(placed):
            content = w["stress"] and words_of.clean(w["w"].strip(",.!?\"'")) not in words_of.WEAK
            score = 1.0 * content + {1: 0.8, 3: 0.8, 2: 0.4, 4: 0.4}.get(w["beat"], 0.0)
            score += 0.5 * z["long"][i] + (0.6 * z["loud"][i] + 0.6 * z["high"][i] if level else 0)
            scores.append(score)
        content_words = [i for i, w in enumerate(placed) if words_of.clean(w["w"].strip(",.!?\"'")) not in words_of.WEAK]
        best = sorted(content_words or range(len(placed)), key=lambda i: -scores[i])[:2]
        line["focus"] = [placed[i]["w"].strip(",.!?\"") for i in sorted(best)]
        for i, w in enumerate(placed):
            w["focus"] = i in best
            del w["long"], w["strong_at"]


def section_plan(lines: list[dict], grid: Grid | None, curated: list | None) -> list[dict]:
    if curated:
        return [{"name": s["name"], "start": s["start"], "end": s["end"]} for s in curated]
    blocks = []
    for line in lines:
        if not blocks or blocks[-1]["name"] != line["section"]:
            blocks.append({"name": line["section"], "lines": []})
        blocks[-1]["lines"].append(line)
    if not grid:
        return [{"name": b["name"]} for b in blocks]
    timed = [(b["name"], [x for x in b["lines"] if "start" in x]) for b in blocks]
    timed = [(n, x) for n, x in timed if x]
    near = lambda t: min(grid.downbeats, key=lambda d: abs(d - t))
    plan = []
    if timed and timed[0][1][0]["start"] > grid.bar_seconds * 1.5 and not timed[0][0].startswith("Intro"):
        plan.append({"name": "Intro", "start": 0.0})
    for i, (name, sung) in enumerate(timed):
        first, last = sung[0]["start"], sung[-1]["end"]
        plan.append({"name": name, "start": near(first) if plan else 0.0})
        following = timed[i + 1][1][0]["start"] if i + 1 < len(timed) else grid.duration
        if following - last > grid.bar_seconds * 3:
            plan.append({"name": "Instrumental" if i + 1 < len(timed) else "Ending", "start": near(last + grid.bar_seconds / 2)})
    if not plan:
        return []
    for a, b in zip(plan, plan[1:]):
        a["end"] = b["start"]
    plan[-1]["end"] = grid.duration
    return [s for s in plan if s["end"] - s["start"] > 0.5]


def base_name(name: str) -> str:
    return name.lower().split(" (")[0].rstrip(" 0123456789").replace(" again", "") or name.lower()


def spread(values, unit: str = "", digits: int = 1) -> str:
    """Typical value and the usual span; the outer 5% are alignment stretches and one-offs."""
    if not len(values):
        return ""
    v = np.array(values, dtype=float)
    low, high = np.percentile(v, [5, 95])
    return f"{np.median(v):.{digits}f}{unit} typical, mostly {low:.{digits}f} to {high:.{digits}f}"


def word_facts(song: dict, lines: list[dict], plan: list[dict]) -> dict:
    sung = [x for x in lines if not x["direction"] and x["tokens"]]
    if not sung:
        return {"Style requested": song["style"]}
    rep = words_of.repetition(lines)
    letters: dict[str, str] = {}
    for s in plan:
        letters.setdefault(base_name(s["name"]), chr(ord("A") + len(letters)))
    schemes = {}
    for x in sung:
        schemes.setdefault(x["section"], "")
        schemes[x["section"]] += x["rhyme"]
    kinds = Counter(x["rhyme_kind"] for x in sung if x["rhyme_kind"])
    feet = Counter(x["foot"] for x in sung if x["foot"] != "too short to tell")
    total = max(1, sum(kinds.values()))
    inner = [p for x in sung for p in x["internal"]]
    allit = [p for x in sung for p in x["alliteration"]]
    return {
        "Section plan": " → ".join(s["name"] for s in plan),
        "Form letters": "".join(letters[base_name(s["name"])] for s in plan) + " (" + ", ".join(f"{v} {k}" for k, v in letters.items()) + ")",
        "Repetition": f"{round(100 * rep['repeated_share'])}% of lines are sung more than once",
        "Syllables per line": spread([x["syllables"] for x in sung], digits=0),
        "Poetic foot": ", ".join(f"{k}: {n} lines" for k, n in feet.most_common(3)),
        "Rhyme schemes": "; ".join(f"{k} {v}" for k, v in schemes.items()),
        "Rhyme types": ", ".join(f"{k} {round(100 * n / total)}%" for k, n in kinds.most_common()) or "no end rhymes",
        "Internal rhyme": f"{sum(bool(x['internal']) for x in sung)} of {len(sung)} lines, e.g. {', '.join(inner[:3]) or 'none'}",
        "Alliteration": f"{sum(bool(x['alliteration']) for x in sung)} lines, e.g. {', '.join(allit[:3]) or 'none'}",
        "Hook": f"\"{rep['hook']}\" ({rep['hook_times']} times)" if rep["hook_times"] > 1 else "no line repeats",
        "Vocabulary variety": f"{round(100 * rep['vocabulary'])}%",
        "Favourite words": ", ".join(f"{w} ({n})" for w, n in rep["top_words"]),
        "Style requested": song["style"],
    }


def timing_facts(lines: list[dict], plan: list[dict], grid: Grid, analysis: dict) -> dict:
    timed = [x for x in lines if "start" in x and x["words"]]
    gaps = np.diff(grid.times)
    golden = grid.duration * 0.618
    at = next((s for s in plan if s["start"] <= golden < s["end"]), plan[-1])
    words = [w for x in timed for w in x["words"] if w["focus"]]
    favourites = Counter(words_of.clean(w["w"].strip(",.!?\"")) for w in words).most_common(6)
    hits = sum(x["on_beat"] for x in timed) / max(1, len(timed))
    facts = {
        "Tempo": f"{analysis['bpm']} BPM",
        "Tempo steadiness": f"beats vary by {1000 * float(np.std(gaps)):.0f} ms around {1000 * float(np.mean(gaps)):.0f} ms",
        "Meter": f"{grid.size}/4",
        "Bars": str(len(grid.bars)),
        "Beat labels corrected": f"{grid.relabelled} of {len(grid.times)}",
        "Section lengths": ", ".join(f"{s['name']} {round((s['end'] - s['start']) / grid.bar_seconds)}" for s in plan) + " (bars)",
        "Golden-ratio point": f"{int(golden // 60)}:{int(golden % 60):02d}, in the {at['name']}",
    }
    if not timed:
        return facts
    return facts | {
        "Line length": f"{spread([x['seconds'] for x in timed], ' s')}; {spread([x['bars'] for x in timed], ' bars')}",
        "Syllables per beat": spread([x["per_beat"] for x in timed], digits=2),
        "Stressed syllables on the beat": f"{round(hits)}%",
        "Syncopation of the voice": f"{round(100 - hits)}% of stressed syllables off the beat",
        "Pickups": f"{sum(x['pickup'] for x in timed)} of {len(timed)} lines",
        "Rests between lines": spread([x["rest"] for x in timed[1:]], " beats"),
        "Where the focus falls": "most often: " + ", ".join(f"{w} ({n})" for w, n in favourites),
    }


def heard(path: Path) -> dict | None:
    """The scores block at the end of a saved audio-listen answer."""
    if not path.exists():
        return None
    answer = read(path).get("answer") or ""
    block = answer.split("```json")[-1].split("```")[0]
    try:
        return json.loads(block) if "ai_sounding" in block else None
    except json.JSONDecodeError:
        return None


def stock_phrases(lines: list[dict]) -> list[dict]:
    slop = read(ROOT / "data" / "slop.json")
    # Spellings written for the singer ("Crimson Knight") are names, not the writer's words.
    names = {w for spoken in SAY_AS.values() for w in spoken.lower().split()}
    found = {}
    for i, line in enumerate(lines):
        if line["direction"] or line["text"] in found:
            continue
        low = line["text"].lower().replace("’", "'")
        hits = [w for w in words_of.WORD.findall(low) if w in slop["words"] and w not in names]
        hits += [p for p in slop["phrases"] if re.search(rf"(?<!\w){re.escape(p)}(?!\w)", low)]
        hits += [label for label, pattern in slop["structures"].items() if re.search(pattern, low)]
        if hits:
            found[line["text"]] = {"line": i, "text": line["text"], "hits": hits}
    return list(found.values())


def ai_check(song: dict, lines: list[dict], measured: dict | None) -> tuple[dict, dict]:
    """Returns (facts, page data) about how generated the song sounds."""
    listens = song.get("listens", {})
    mix, voice, again = (heard(listens[k]) if k in listens else None for k in ("mix", "vocals", "mix-again"))
    stock = stock_phrases(lines)
    facts = {"Stock AI phrases in the lyrics": "; ".join(f"\"{x['text']}\" ({', '.join(x['hits'])})" for x in stock[:4]) or "none found"}
    reasons = []
    if mix:
        score = f"{mix['ai_sounding']}/10 for the whole song"
        if again:
            score += f" (asked again: {again['ai_sounding']}/10)"
        if voice:
            score += f", {voice['ai_sounding']}/10 for the voice alone"
        facts["AI sound, listener's score"] = f"{score}. {mix['verdict']}"
        facts["AI noise in the song"] = f"listener {mix['noise']}/10"
        worst = max(mix["ai_sounding"], voice["ai_sounding"] if voice else 0)
        reasons.append(f"the listener scores it up to {worst}/10 AI-sounding")
    if measured:
        for part, label, key in (("mix", "song", "AI noise in the song"), ("voice", "voice", "AI noise in the vocals")):
            rows = measured[part]
            bad = [r for r in rows if r["worse"]]
            text = "; ".join(f"{r['name']} {r['value']} (human {r['low']} to {r['high']}){' NOISIER' if r['worse'] else ''}" for r in rows)
            listener = voice if part == "voice" else mix
            facts[key] = (f"listener {listener['noise']}/10; " if listener else "") + text
            reasons.append(f"{label} noise measures worse than every human reference: {len(bad)} of {len(rows)}")
    reasons.append(f"lyric lines with stock AI phrasing: {len(stock)}")
    if not mix:
        answer = "Sound not checked" if song.get("url") else "Sound not checked: the song was never generated"
    else:
        worst = max(mix["ai_sounding"], voice["ai_sounding"] if voice else 0)
        answer = "Yes, noticeably" if worst >= 7 else "Somewhat" if worst >= 5 else "No"
    facts["Sounds too AI?"] = f"{answer}: {'; '.join(reasons)}."
    page = {"mix": mix, "voice": voice, "again": again, "measured": measured, "stock": stock}
    return facts, page


# Drum voices are told apart by frequency band: (name, low Hz, high Hz).
DRUM_BANDS = (("kick", 30, 130), ("snare", 180, 2500), ("hats", 7000, 11000))


def step_grid(data: dict, grid: Grid) -> list[dict]:
    """For every bar, a string per instrument with one slot per sixteenth: x strong, o soft, . rest."""
    import librosa

    from analysis import audio as au

    slots = grid.size * 4
    steps = [{} for _ in grid.bars]
    starts = {float(t): i for i, t in enumerate(grid.downbeats)}
    drums = np.abs(librosa.stft(data["stems"]["drums"], hop_length=au.HOP))
    freqs = librosa.fft_frequencies(sr=au.SR)
    envelopes = {
        name: librosa.onset.onset_strength(S=librosa.amplitude_to_db(drums[(freqs >= low) & (freqs < high)]), sr=au.SR)
        for name, low, high in DRUM_BANDS
    }
    for name, stem in data["stems"].items():
        if name != "drums" and au.rms(stem) > 0.004:
            envelopes[name] = librosa.onset.onset_strength(y=stem, sr=au.SR, hop_length=au.HOP)
    for name, envelope in envelopes.items():
        times = librosa.onset.onset_detect(onset_envelope=envelope, sr=au.SR, hop_length=au.HOP, units="time", backtrack=False)
        if not len(times):
            continue
        strength = envelope[librosa.time_to_frames(times, sr=au.SR, hop_length=au.HOP).clip(0, len(envelope) - 1)]
        floor, strong = 0.2 * np.percentile(strength, 90), 0.55 * np.percentile(strength, 90)
        source = data["stems"]["drums" if name in {b[0] for b in DRUM_BANDS} else name]
        for t, value in zip(times, strength):
            # Separation leaves faint bleed; a hit must be audible in its own layer.
            if value < floor or au.rms(au.span(source, t, t + 0.05)) < 0.01 or t < grid.times[0]:
                continue
            beats = grid.count(t)
            step = int(round(beats * 4))
            i, f = divmod(step, 4)
            if i >= len(grid.times):
                continue
            position = (int(grid.positions[i]) - 1) * 4 + f
            bar_start = i - (int(grid.positions[i]) - 1)
            bar = starts.get(float(grid.times[bar_start])) if bar_start >= 0 else None
            if bar is None:
                continue
            row = steps[bar].setdefault(name, ["."] * slots)
            if row[position] != "x":
                row[position] = "x" if value >= strong else "o"
    return [{name: "".join(row) for name, row in bar.items()} for bar in steps]


def audio_part(song: dict, lines: list[dict], plan: list[dict], grid: Grid, analysis: dict) -> tuple[dict, dict]:
    """Everything that needs sound. Returns (facts, extra data for the page)."""
    from analysis import audio as au

    data = au.load(song["folder"])
    stems = data["stems"]
    full = data["full"]
    bars = grid.bars
    harm = au.harmony(data, bars)
    key, chords = harm["key"], harm["chords"]
    lead = au.melody(stems["vocals"])
    bass_line = au.melody(stems["bass"], "C1", "C4")
    facts_melody = au.melody_facts(lead["notes"], key)
    groove = au.groove(data, grid.times, grid.positions)

    def between(values, a, b):
        part = values[int(np.searchsorted(lead["times"], a)) : int(np.searchsorted(lead["times"], b)) + 1]
        part = part[~np.isnan(part)]
        return float(np.median(part)) if len(part) else float("nan")

    focus(lines, level=lambda a, b: au.db(au.rms(au.span(stems["vocals"], a, b))), pitch=lambda a, b: between(lead["midi"], a, b))

    shapes = Counter()
    for line in lines:
        if "start" not in line:
            continue
        third = (line["end"] - line["start"]) / 3
        a, b, c = (between(lead["midi"], line["start"] + third * i, line["start"] + third * (i + 1)) for i in range(3))
        heard_thirds = [v for v in (a, b, c) if not np.isnan(v)]
        if len(heard_thirds) < 2:
            line["contour"] = "unclear"
            continue
        if np.isnan(a) or np.isnan(c):
            a, c = heard_thirds[0], heard_thirds[-1]
        if b - max(a, c) > 1:
            shape = "arch"
        elif min(a, c) - b > 1:
            shape = "dip"
        elif c - a > 1:
            shape = "rising"
        elif a - c > 1:
            shape = "falling"
        else:
            shape = "level"
        line["contour"] = shape
        shapes[shape] += 1

    levels = {name: [au.rms(au.span(x, a, b)) for a, b in bars] for name, x in stems.items()}
    heard = {name: [bool(v > max(0.008, 0.2 * np.percentile(values, 95))) for v in values] for name, values in levels.items()}
    loud = np.array([au.db(au.rms(au.span(full, a, b))) for a, b in bars])
    cuts = np.percentile(loud, [10, 30, 50, 70, 90])
    mark = lambda v: ["pp", "p", "mp", "mf", "f", "ff"][int(np.searchsorted(cuts, v))]
    layers = [sum(heard[n][i] for n in heard) for i in range(len(bars))]
    widths = [au.width(data["stereo"], a, b) for a, b in bars]
    bright = []
    for a, b in bars:
        t = au.tone(au.span(full, a, b))
        bright.append(t["brightness"] if t else 0)

    def note_name(m):
        return f"{au.NOTES[m % 12]}{m // 12 - 1}"

    stepped = step_grid(data, grid)
    bar_rows = []
    for i, (a, b) in enumerate(bars):
        section = next((s["name"] for s in plan if s["start"] - 0.3 <= a < s["end"] - 0.3), "")
        sung = [w["w"] for x in lines if "start" in x for w in x["words"] if a - 0.05 <= w["s"] < b - 0.05]
        bar_rows.append({
            "n": i + 1, "start": round(a, 3), "end": round(b, 3), "section": section, "chord": chords[i], "db": round(float(loud[i]), 1),
            "mark": mark(loud[i]), "layers": [n for n in heard if heard[n][i]], "width": round(widths[i], 2),
            "brightness": bright[i], "words": " ".join(sung),
            "notes": " ".join(note_name(n["midi"]) for n in lead["notes"] if a <= n["start"] < b),
            "steps": stepped[i],
        })

    cadences, section_rows = [], []
    for s in plan:
        inside = [i for i, (a, b) in enumerate(bars) if s["start"] - 0.3 <= a < s["end"] - 0.3]
        if not inside:
            continue
        ending = au.cadence(chords[inside[-2]] if len(inside) > 1 else None, chords[inside[-1]], key)
        cadences.append(f"{s['name']}: {ending}")
        section_rows.append({
            "name": s["name"], "mark": mark(float(np.mean(loud[inside]))), "db": round(float(np.mean(loud[inside])), 1),
            "brightness": round(float(np.mean([bright[i] for i in inside]))), "width": round(float(np.mean([widths[i] for i in inside])), 2),
            "layers": round(float(np.mean([layers[i] for i in inside])), 1), "cadence": ending,
        })

    swings = []
    smooth = np.convolve(loud, np.ones(2) / 2, mode="same")
    for i in range(2, len(bars) - 2):
        jump = smooth[i + 1] - smooth[i - 1]
        if abs(jump) > 3.5 and (not swings or i - swings[-1][0] > 6):
            swings.append((i, "build" if jump > 0 else "drop"))

    inside, consonant, sounding = 0, 0, 0
    for note in lead["notes"]:
        bar = grid.bar_of(note["start"]) - 1
        chord = chords[bar] if 0 <= bar < len(chords) else None
        if chord:
            sounding += 1
            inside += (note["midi"] - chord["root"]) % 12 in au.QUALITIES[chord["quality"]]
    under, pairs = [], []
    for t in grid.times:
        k = int(np.searchsorted(lead["times"], t + 0.1))
        if k >= len(lead["midi"]):
            break
        pairs.append((lead["midi"][k], bass_line["midi"][min(k, len(bass_line["midi"]) - 1)]))
    for v, low in pairs:
        if not np.isnan(v) and not np.isnan(low):
            under.append((v, low))
            consonant += int(round(v - low)) % 12 in (0, 3, 4, 5, 7, 8, 9)
    motion = Counter()
    for (v0, b0), (v1, b1) in zip(under, under[1:]):
        dv, db_ = round(v1) - round(v0), round(b1) - round(b0)
        if dv == 0 and db_ == 0:
            continue
        if dv == 0 or db_ == 0:
            motion["oblique (one holds)"] += 1
        elif (dv > 0) != (db_ > 0):
            motion["contrary (apart or together)"] += 1
        elif dv == db_:
            motion["parallel (same step)"] += 1
        else:
            motion["similar (same direction)"] += 1

    tones = {name: au.tone(x) for name, x in stems.items()}
    whole = au.tone(full)
    level_stats = au.loudness(song["folder"] / "full.mp3")
    used = [c for c in chords if c]
    prog = au.progression(chords, key)
    quality = Counter({"": "major", "m": "minor"}.get(c["quality"], c["quality"]) for c in used)
    funcs = Counter(c["function"] for c in used)
    sets = Counter(c["set"] for c in used)
    moves = Counter(c["move"] for c in used if c["move"])
    pct = lambda counter: ", ".join(f"{k} {round(100 * n / max(1, sum(counter.values())))}%" for k, n in counter.most_common(5))
    vocal_tone = tones.get("vocals")
    playing = {n: round(100 * sum(v) / len(v)) for n, v in heard.items()}
    both = np.mean([heard["vocals"][i] and heard.get("backing_vocals", [False] * len(bars))[i] for i in range(len(bars))])
    backed = np.mean([heard["vocals"][i] and layers[i] > 1 for i in range(len(bars))])
    texture = ("melody with accompaniment (homophonic)" if backed > 0.4 else "mostly instrumental layers") + (
        f", with a second voice line in {round(100 * both)}% of bars" if both > 0.15 else "")
    ordered = sorted(section_rows, key=lambda r: r["db"])
    fm = facts_melody
    offbeat = groove["offbeat"]

    facts = {
        "Tuning reference": f"A = {harm['a4']} Hz ({harm['tuning_cents']:+d} cents from 440)",
        "Vocal range": fm.get("range", "too few notes"), "Tessitura": fm.get("tessitura", ""), "Median pitch": fm.get("median", ""),
        "Key": f"{key['name']} (fit {key['fit']}, next best {key['runner_up']}; Suno's analysis says {analysis.get('key')})",
        "Mode": key["mode"], "Notes inside the scale": f"{round(100 * key['in_scale'])}%",
        "Pentatonic share": f"{round(100 * key['pentatonic'])}%", "Key signature": key["signature"],
        "Circle of fifths neighbours": f"{key['neighbours']}; relative {key['relative']}",
        "Most sung scale degrees": ", ".join(f"{d} {p}%" for d, p in fm.get("degrees", [])),
        "Kick on every beat": f"kick heard on {round(100 * groove['kick_every_beat'])}% of beats",
        "Backbeat": f"{groove['backbeat']:.2f}x stronger on 2 and 4",
        "Drum density": f"{groove['hits_per_beat']:.1f} hits per beat, {round(100 * groove['on_beat'])}% on the beat",
        "Swing": f"off-beat at {round(100 * offbeat)}% of the beat" if offbeat else "too few off-beat hits to tell",
        "Sixteenth-note hits": f"{round(100 * groove['sixteenths'])}%",
        "Bass syncopation": f"{round(100 * groove['bass_syncopation'])}%",
        "Intervals": ", ".join(f"{k} {v}%" for k, v in fm.get("intervals", {}).items()),
        "Upward movement": f"{fm.get('direction', 0)}%",
        "Line contours": ", ".join(f"{k} {n}" for k, n in shapes.most_common()),
        "Repeated motifs": "; ".join(f"[{m}] {n} times" for m, n in fm.get("motifs", [])) or "none found three times",
        "Main chord loop": f"{prog['loop'][0]} ({prog['loop'][1]} times)",
        "Harmonic rhythm": f"the chord changes at {round(100 * prog['changes_per_bar'])}% of bar lines",
        "Chord qualities": pct(quality), "Chord functions": pct(funcs),
        "Thirds heard": f"{sum(c['quality'] not in ('5', 'sus4') for c in used)} of {len(used)} bars with a bass note",
        "Cadences": "; ".join(cadences),
        "Melody notes inside the chord": f"{round(100 * inside / max(1, sounding))}%",
        "Consonance with the bass": f"{round(100 * consonant / max(1, len(under)))}%",
        "Voice against bass motion": pct(motion),
        "Brightness": f"{whole['brightness']} Hz (85% of energy below {whole['rolloff']} Hz)",
        "Frequency balance": f"low {whole['low']}%, middle {whole['mid']}%, high {whole['high']}%",
        "Noisiness": f"{whole['noisiness']}",
        "Voice tone": f"{vocal_tone['brightness']} Hz, noisiness {vocal_tone['noisiness']}" if vocal_tone else "",
        "Attack of each layer": ", ".join(f"{n.replace('_', ' ')} {t['attack_ms']} ms" for n, t in tones.items() if t and t["attack_ms"] is not None),
        "Loudness": f"{level_stats['lufs']} LUFS", "Loudness range": f"{level_stats['range']} LU", "True peak": f"{level_stats['peak']} dBFS",
        "Dynamic marks by section": ", ".join(f"{r['name']} {r['mark']}" for r in section_rows),
        "Builds and drops": ", ".join(f"{k} at bar {i + 1}" for i, k in swings) or "no sharp changes",
        "Note length": f"{fm.get('note_length', 0)} s", "Clipped notes": f"{fm.get('staccato', 0)}%",
        "Pitch steadiness": f"{fm.get('held_wobble', 0)} cents of wobble inside a note", "Vibrato": f"{fm.get('vibrato', 0)} notes",
        "Layers at once": f"{int(np.median(layers))} typical, {max(layers)} at most", "Texture type": texture,
        "Who plays where": ", ".join(f"{n.replace('_', ' ')} {v}%" for n, v in sorted(playing.items(), key=lambda kv: -kv[1])),
        "Stereo width": f"{np.median(widths):.2f} (0 is mono), widest in {max(section_rows, key=lambda r: r['width'])['name']}",
        "Sidechain pumping": f"backing is {round(100 * (1 - groove['duck']))}% quieter right on the beat" if groove["duck"] < 0.97 else "none measurable",
        "Energy shape": f"strongest: {ordered[-1]['name']}; calmest: {ordered[0]['name']}",
        "Genre and mood heard": ", ".join(analysis.get("terms", [])[:14]),
        "Pitch-class sets": pct(sets), "Chord transformations": pct(moves),
        "Notation": "see the Bars tab and the MIDI download",
    }
    write_midi(OUT / f"{song['id']}.mid", analysis["bpm"], lead["notes"], bars, chords, au.QUALITIES)
    extra = {
        "src": rel(song["folder"] / "full.mp3"), "midi": f"data/{song['id']}.mid", "bars": bar_rows, "sectionStats": section_rows,
        "notes": [[round(n["start"], 3), round(n["end"], 3), n["midi"]] for n in lead["notes"]],
        "curves": {"loudness": [round(float(v), 1) for v in loud], "brightness": bright, "width": [round(v, 3) for v in widths], "layers": layers},
        "tones": {n: t for n, t in tones.items() if t},
    }
    return facts, extra


def noise_part(folder: Path) -> dict:
    import librosa

    from analysis import noise

    humans = noise.references(OUT / "reference.json")
    mix = noise.mix_noise(librosa.load(folder / "full.mp3", sr=noise.SR, mono=False)[0])
    voice = noise.voice_noise(librosa.load(folder / "stems" / "vocals.mp3", sr=noise.VOICE_SR)[0])
    return {"mix": noise.compare(mix, humans["mix"], noise.MIX), "voice": noise.compare(voice, humans["voice"], noise.VOICE)}


def write_midi(path: Path, bpm: float, notes: list[dict], bars: list, chords: list, qualities: dict) -> None:
    """Two tracks, melody and chords, at a constant tempo."""
    ticks = lambda t: int(round(t * bpm / 60 * 480))

    def variable(value: int) -> bytes:
        out = [value & 0x7F]
        while value > 0x7F:
            value >>= 7
            out.insert(0, (value & 0x7F) | 0x80)
        return bytes(out)

    def track(events: list[tuple[int, bytes]], head: bytes = b"") -> bytes:
        body, now = bytearray(head), 0
        for tick, message in sorted(events, key=lambda e: (e[0], e[1][0])):
            body += variable(tick - now) + message
            now = tick
        body += b"\x00\xff\x2f\x00"
        return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)

    melody, chord_events = [], []
    for n in notes:
        melody += [(ticks(n["start"]), bytes([0x90, n["midi"], 90])), (ticks(n["end"]), bytes([0x80, n["midi"], 0]))]
    for (a, b), chord in zip(bars, chords):
        if chord:
            for step in qualities[chord["quality"]]:
                pitch = 48 + chord["root"] + step
                chord_events += [(ticks(a), bytes([0x91, pitch, 60])), (ticks(b), bytes([0x81, pitch, 0]))]
    tempo = b"\x00\xff\x51\x03" + int(60_000_000 / bpm).to_bytes(3, "big")
    header = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + (2).to_bytes(2, "big") + (480).to_bytes(2, "big")
    path.write_bytes(header + track(melody, tempo) + track(chord_events))


def analyse(song: dict) -> dict:
    lines = build_lines(song)
    grid, analysis = None, {}
    if song["kind"] != "words":
        analysis = read(song["analysis"])
        grid = Grid(analysis["beats"], analysis["duration_s"] or analysis["beats"][-1]["time_s"])
        time_lines(lines, grid)
    plan = section_plan(lines, grid, song["sections"])
    if grid and (not plan or not any("start" in x for x in lines)):
        plan = [{"name": f"Block {s['label']}", "start": s["start_s"], "end": s["end_s"]} for s in analysis.get("sections") or []]
        plan = plan or [{"name": "Whole song", "start": 0.0, "end": grid.duration}]
    extra, facts, measured = {}, {}, None
    if song["kind"] == "audio":
        facts, extra = audio_part(song, lines, plan, grid, analysis)
        measured = noise_part(song["folder"])
    elif grid:
        focus(lines)
    checked, extra["ai"] = ai_check(song, lines, measured)
    facts |= checked
    facts |= word_facts(song, lines, plan)
    if grid:
        facts |= timing_facts(lines, plan, grid, analysis)
        # Without the audio, Suno's own analysis still gives key and genre.
        if analysis.get("key"):
            facts.setdefault("Key", f"{analysis['key']} (Suno's analysis)")
        if analysis.get("terms"):
            facts.setdefault("Genre and mood heard", ", ".join(analysis["terms"][:14]))
    facts = {k: v for k, v in facts.items() if v}
    for line in lines:
        line.pop("timed", None)
        if "start" not in line:
            line["words"] = []
    result = {"id": song["id"], "title": song["title"], "kind": song["kind"], "url": song["url"], "facts": facts,
              "sections": plan, "lines": lines} | extra
    result["summary"] = {
        "plays": song.get("plays"), "likes": song.get("likes"), "library": "plays" in song,
        "seconds": round(grid.duration) if grid else None, "bpm": analysis.get("bpm"), "key": analysis.get("key"),
        "ai": (extra["ai"]["mix"] or {}).get("ai_sounding"), "noise": (extra["ai"]["mix"] or {}).get("noise"),
    }
    if grid:
        result["duration"] = grid.duration
        result["beats"] = [[round(float(t), 3), int(p)] for t, p in zip(grid.times, grid.positions)]
    return result


AUDIO_TYPES = {".mp3", ".flac", ".wav", ".ogg", ".m4a"}


def reference(path: Path) -> dict:
    """A track you own, dropped in songs/studies/references/: what the mix alone can tell."""
    import librosa

    from analysis import audio as au
    from analysis import noise

    stereo = librosa.load(path, sr=au.SR, mono=False)[0]
    stereo = stereo if stereo.ndim == 2 else np.stack([stereo, stereo])
    mono = librosa.to_mono(stereo)
    tempo, beats = librosa.beat.beat_track(y=mono, sr=au.SR, units="time")
    harmonic = librosa.effects.harmonic(mono)
    tuning = float(librosa.estimate_tuning(y=harmonic, sr=au.SR))
    key = au.key_of(librosa.feature.chroma_cqt(y=harmonic, sr=au.SR, tuning=tuning).mean(axis=1))
    whole, levels = au.tone(mono), au.loudness(path)
    duration = len(mono) / au.SR
    bpm = round(float(np.atleast_1d(tempo)[0]), 1)
    humans = noise.references(OUT / "reference.json")
    rows = noise.compare(noise.mix_noise(librosa.load(path, sr=noise.SR, mono=False)[0]), humans["mix"], noise.MIX)
    facts = {
        "Tempo": f"{bpm} BPM (estimated from the mix)", "Tuning reference": f"A = {440 * 2 ** (tuning / 12):.1f} Hz",
        "Key": f"{key['name']} (fit {key['fit']}, next best {key['runner_up']})", "Mode": key["mode"],
        "Key signature": key["signature"], "Notes inside the scale": f"{round(100 * key['in_scale'])}%",
        "Loudness": f"{levels['lufs']} LUFS", "Loudness range": f"{levels['range']} LU", "True peak": f"{levels['peak']} dBFS",
        "Brightness": f"{whole['brightness']} Hz", "Frequency balance": f"low {whole['low']}%, middle {whole['mid']}%, high {whole['high']}%",
        "Stereo width": f"{au.width(stereo, 0, duration):.2f} (0 is mono)",
        "AI noise in the song": "; ".join(f"{r['name']} {r['value']} (human {r['low']} to {r['high']})" for r in rows),
    }
    return {
        "title": path.stem, "kind": "file", "url": None, "facts": facts, "sections": [], "lines": [], "duration": duration,
        "src": path.relative_to(ROOT).as_posix(), "ai": {"mix": None, "voice": None, "again": None, "measured": {"mix": rows}, "stock": []},
        "summary": {"plays": None, "likes": None, "library": False, "seconds": round(duration), "bpm": bpm, "key": key["name"],
                    "ai": None, "noise": None},
    }


def assign(name: str, value) -> str:
    return f"{name}={json.dumps(value, ensure_ascii=False, separators=(',', ':'))};\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    listing, facts, failed = [], {}, []
    owned = ROOT / "studies" / "references"
    files = [p for p in sorted(owned.glob("*")) if p.suffix.lower() in AUDIO_TYPES] if owned.exists() else []
    references = [{"id": f"file-{i}", "title": p.stem, "url": None, "file": p} for i, p in enumerate(files, 1)]
    for song in sources() + references:
        path = OUT / f"{song['id']}.js"
        if not only or song["id"] in only:
            try:
                result = reference(song["file"]) | {"id": song["id"]} if "file" in song else analyse(song)
            except Exception as error:  # one odd library song must not lose the other 240
                failed.append(f"{song['id']} ({song['title']}): {type(error).__name__}: {error}")
                continue
            path.write_text(assign("window.SONG", result), encoding="utf-8")
            print(f"{song['id']}: {result['kind']}, {len(result['facts'])} aspects", flush=True)
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8")[len("window.SONG=") : -2])
            listing.append({"id": song["id"], "title": song["title"], "kind": saved["kind"], "url": song["url"]} | saved["summary"])
            facts[song["id"]] = saved["facts"]
    index = {"songs": listing, "aspects": ASPECTS, "cannot": CANNOT, "facts": facts}
    (OUT / "index.js").write_text(assign("window.INDEX", index), encoding="utf-8")
    print(f"{len(listing)} songs indexed, {len(failed)} failed")
    for problem in failed:
        print("FAILED", problem)


if __name__ == "__main__":
    main()
