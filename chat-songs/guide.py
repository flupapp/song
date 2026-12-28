#!/usr/bin/env python3
"""Build songs/guide/data.js for the visual song guide (songs/guide/index.html).

    python songs/guide.py [slug]

songs/guide/<slug>/ holds what was fetched from the Suno MCP server: clip.json, align.json,
analysis.json, full.mp3, stems/*.mp3; and notes.json, the hand-written teaching notes.
Needs ffmpeg on PATH.
"""

import array
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from compose import sung_lines
from prosody import syllables

GUIDE = Path(__file__).resolve().parent / "guide"
RATE, PEAKS_PER_S = 8000, 100


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def peaks(path: Path) -> list[int]:
    """Loudest sample of every 10 ms, 0 to 100."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    samples = array.array("h", raw)
    step = RATE // PEAKS_PER_S
    return [min(100, round(max(map(abs, samples[i : i + step])) * 100 / 32767)) for i in range(0, len(samples), step)]


def words(pieces: list[dict]) -> list[list]:
    """Aligned pieces joined into words: [start, end, text]. Whitespace ends a word."""
    out, fresh = [], True
    for piece in pieces:
        for part in re.split(r"(\s+)", piece["word"]):
            if not part:
                continue
            if part.isspace():
                fresh = True
            elif fresh:
                out.append([piece["start_s"], piece["end_s"], part])
                fresh = False
            else:
                out[-1][1] = piece["end_s"]
                out[-1][2] += part
    return out


def renumber(beats: list[dict]) -> tuple[list[int], int]:
    """Bar positions on the song's dominant pattern, and how many of Suno's labels broke it.

    Suno's beat times are steady but its bar numbering can stutter (1, 1, 1 in a quiet intro).
    """
    labels = [b["bar_position"] for b in beats]
    size = max(p for p, n in Counter(labels).items() if n > 0.05 * len(labels))
    phase = Counter((i - (p - 1)) % size for i, p in enumerate(labels)).most_common(1)[0][0]
    fixed = [(i - phase) % size + 1 for i in range(len(labels))]
    return fixed, sum(a != b for a, b in zip(labels, fixed))


def build(slug: str) -> dict:
    folder = GUIDE / slug
    clip, align = load(folder / "clip.json"), load(folder / "align.json")
    analysis, notes = load(folder / "analysis.json"), load(folder / "notes.json")
    meta = clip["metadata"]
    lines = []
    for i, line in enumerate(sung_lines(align["words"])):
        text = line["text"].strip()
        direction = text.startswith("(")
        lines.append(
            {
                "start": line["start"],
                "end": line["end"],
                "text": text,
                "syllables": 0 if direction else syllables(text),
                "direction": direction,
                "rhyme": notes["rhymes"].get(str(i)),
            }
        )
    files = {"full": folder / "full.mp3"} | {p.stem: p for p in sorted((folder / "stems").glob("*.mp3"))}
    return {
        "title": clip["title"],
        "url": clip["song_url"],
        "duration": analysis["duration_s"],
        "bpm": analysis["bpm"],
        "key": analysis["key"],
        "beats": [[b["time_s"], p] for b, p in zip(analysis["beats"], renumber(analysis["beats"])[0])],
        "blocks": analysis["sections"],
        "heard": analysis["terms"],
        "recipe": {
            "model": meta["model"],
            "type": "cover" if meta.get("cover_audio_id") else meta["type"],
            "cover_audio_id": meta.get("cover_audio_id"),
            "controls": meta["controls"],
        },
        "tracks": {n: {"src": p.relative_to(GUIDE).as_posix(), "peaks": peaks(p)} for n, p in files.items()},
        "lines": lines,
        "words": words(align["words"]),
        "sections": notes["sections"],
        "moments": notes["moments"],
        "style": notes["style"],
        "glossary": notes["glossary"],
    }


if __name__ == "__main__":
    slug = sys.argv[1] if len(sys.argv) > 1 else "stream-sniped-fix"
    data = json.dumps(build(slug), ensure_ascii=False, separators=(",", ":"))
    (GUIDE / "data.js").write_text(f"window.SONG={data};\n", encoding="utf-8")
    print(f"wrote {GUIDE / 'data.js'}; open {GUIDE / 'index.html'}")
