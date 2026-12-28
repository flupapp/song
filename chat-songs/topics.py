#!/usr/bin/env python3
"""Build the data for the chat topic explorer (songs/topics/index.html).

    python songs/topics.py

Writes songs/topics/data/: one file per chatter with their messages, plus an index with the
genres. songs/topics/<chatter>.json holds model-written song topics; ask omp to make or refresh it.
The data holds real chat logs: it stays on this PC.
"""

import json
from collections import defaultdict
from datetime import date
from pathlib import Path

import voice
from compose import GENRES, MAX_RATE
from prosody import syllables

TOPICS = Path(__file__).resolve().parent / "topics"
FIRST_DAY = date(2024, 1, 1)


def hook_range(genre: dict) -> tuple[int, int]:
    """Syllables one hook line holds at the genre's middle tempo."""
    beats, low, high = genre["roles"]["hook"]
    seconds = beats * 60 / (sum(genre["bpm"]) / 2)
    high = min(round(beats * high), int(MAX_RATE[genre["delivery"]] * seconds))
    return min(round(beats * low), high), high


def assign(name: str, value) -> str:
    return f"{name}={json.dumps(value, ensure_ascii=False, separators=(',', ':'))};\n"


def main() -> None:
    logs = defaultdict(list)
    for message in voice.load():
        text = voice.clean(message["text"])
        if voice.usable(message["text"]) and text and not voice.SLUR_RE.search(text):
            day = (date.fromisoformat(message["ts"][:10]) - FIRST_DAY).days
            logs[message["user"]].append([day, text])
    out = TOPICS / "data"
    out.mkdir(parents=True, exist_ok=True)
    chatters = []
    for name, messages in sorted(logs.items(), key=lambda kv: -len(kv[1])):
        messages.sort(key=lambda m: m[0])
        path = TOPICS / f"{name}.json"
        topics = json.loads(path.read_text(encoding="utf-8"))["topics"] if path.exists() else []
        for topic in topics:
            topic["hookSyllables"] = syllables(topic["hook"])
        chat = {"name": name, "messages": messages, "topics": topics}
        (out / f"{name}.js").write_text(assign("window.CHAT", chat), encoding="utf-8")
        chatters.append({"name": name, "messages": len(messages), "topics": len(topics)})
    genres = []
    for name, genre in GENRES.items():
        low, high = hook_range(genre)
        genres.append({"name": name, "low": low, "high": high} | {k: genre[k] for k in ("delivery", "bpm", "sound", "suits")})
    (out / "index.js").write_text(assign("window.INDEX", {"chatters": chatters, "genres": genres}), encoding="utf-8")
    print(f"wrote {len(chatters)} chatters to {out}; open {TOPICS / 'index.html'}")


if __name__ == "__main__":
    main()
