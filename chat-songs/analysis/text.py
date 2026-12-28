"""Words only: syllables, stress, rhyme and repetition, from the CMU pronouncing dictionary."""

import re
from collections import Counter

import cmudict

from prosody import syllables
from voice import STOP

PHONES = cmudict.dict()
WORD = re.compile(r"[A-Za-z0-9’']+")
VOWEL = re.compile(r"\d$")
# Sung filler and grammar words that rarely carry the beat.
WEAK = STOP | {"a", "an", "the", "and", "of", "to", "in", "on", "at", "is", "it", "i", "im", "i'm", "but", "or", "for", "my", "your"}
SECTION = re.compile(r"\b(intro|verse|pre-?chorus|chorus|hook|bridge|drop|outro|solo|refrain|aftermath|breakdown|end)\b", re.I)


def clean(word: str) -> str:
    return word.lower().replace("’", "'").strip("'")


def pronounce(word: str) -> list[str] | None:
    key = clean(word)
    found = PHONES.get(key) or (PHONES.get(key[:-1] + "g") if key.endswith("n") and key[-3:-1] == "in" else None)
    return found[0] if found else None


def stresses(word: str) -> list[int]:
    """One entry per syllable: 1 stressed, 0 not."""
    phones = pronounce(word)
    key = clean(word)
    marks = [int(p[-1]) for p in phones or [] if VOWEL.search(p)]
    if marks:  # "hmm" and "shh" are in the dictionary with no vowel at all
        if len(marks) == 1:
            return [0 if key in WEAK else 1]
        return [1 if m else 0 for m in marks]
    count = max(1, syllables(word))
    return [0 if key in WEAK else 1] + [0] * (count - 1)


def rhyme_keys(word: str) -> tuple[str, str, str]:
    """(perfect: stressed vowel to the end, vowel: that vowel alone, tail: final consonants)."""
    phones = pronounce(word)
    if not phones:
        key = clean(word)
        tail = re.search(r"[aeiouy]+[^aeiouy]*$", key)
        end = tail.group(0) if tail else key
        return "?" + end, "?" + end[:1], "?" + end[1:]
    at = max((i for i, p in enumerate(phones) if p[-1] in "12"), default=None)
    if at is None:
        at = max((i for i, p in enumerate(phones) if VOWEL.search(p)), default=0)
    bare = [p.rstrip("012") for p in phones[at:]]
    return " ".join(bare), bare[0], " ".join(bare[1:])


def rhyme_kind(a: str, b: str) -> str | None:
    if clean(a) == clean(b):
        return "same word"
    pa, va, ta = rhyme_keys(a)
    pb, vb, tb = rhyme_keys(b)
    if pa == pb:
        return "perfect"
    if va == vb:
        return "slant (same vowel)"
    if ta and ta == tb and len(ta) > 1:
        return "slant (same ending)"
    return None


def parse_lyrics(lyrics: str) -> list[dict]:
    """Sung lines with the section they sit in. Cue-only brackets do not start a section."""
    lines, section, count = [], "Verse", Counter()
    for raw in lyrics.splitlines():
        text = raw.strip()
        if not text:
            continue
        if text.startswith("["):
            head = re.split(r"[|\-–]\s", text.strip("[]"))[0].strip()
            if SECTION.search(head):
                section = head[:1].upper() + head[1:]
                count[section] += 1
                if count[section] > 1:
                    section = f"{section} ({count[section]})"
            elif re.fullmatch(r"[A-D]\d?", head):
                section = head
            continue
        lines.append({"text": text, "section": section, "direction": text.startswith("(") and text.endswith(")")})
    return lines


def foot(pattern: list[int]) -> str:
    """Which classic metre the stresses lean toward."""
    if len(pattern) < 4:
        return "too short to tell"
    shapes = {"iambic (da-DUM)": [0, 1], "trochaic (DUM-da)": [1, 0], "anapaestic (da-da-DUM)": [0, 0, 1], "dactylic (DUM-da-da)": [1, 0, 0]}
    scores = {n: sum(s == shape[i % len(shape)] for i, s in enumerate(pattern)) / len(pattern) for n, shape in shapes.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 0.7 else "free"


def analyse_line(text: str) -> dict:
    body = re.sub(r"\([^)]*\)", " ", text)
    words = WORD.findall(body) or WORD.findall(text)
    marks = [stresses(w) for w in words]
    pattern = [s for m in marks for s in m]
    internal = []
    strong = [w for w, m in zip(words, marks) if 1 in m]
    for i, a in enumerate(strong):
        for b in strong[i + 1 :]:
            if rhyme_kind(a, b) == "perfect":
                internal.append(f"{a}/{b}")
    initials = [(pronounce(w) or [clean(w)[:1]])[0] for w in strong if clean(w)]
    alliteration = [f"{strong[i]} {strong[i + 1]}" for i in range(len(initials) - 1)
                    if initials[i] == initials[i + 1] and not VOWEL.search(initials[i]) and clean(strong[i]) != clean(strong[i + 1])]
    return {
        "tokens": words,
        "syllables": len(pattern),
        "stress": "".join("/" if s else "x" for s in pattern),
        "foot": foot(pattern),
        "internal": internal[:3],
        "alliteration": alliteration[:3],
        "last": words[-1] if words else "",
    }


def schemes(lines: list[dict]) -> None:
    """Letter the end rhymes inside each section, and say how each one rhymes."""
    seen: dict[str, list[tuple[str, str]]] = {}
    for line in lines:
        if line["direction"] or not line["last"]:
            line["rhyme"], line["rhyme_kind"] = "", ""
            continue
        letters = seen.setdefault(line["section"], [])
        for letter, word in letters:
            kind = rhyme_kind(line["last"], word)
            if kind:
                line["rhyme"], line["rhyme_kind"] = letter, kind
                break
        else:
            line["rhyme"] = chr(ord("A") + len({x for x, _ in letters}))
            line["rhyme_kind"] = ""
        letters.append((line["rhyme"], line["last"]))


def repetition(lines: list[dict]) -> dict:
    sung = [x for x in lines if not x["direction"]]
    norm = [" ".join(clean(w) for w in x["tokens"]) for x in sung]
    counts = Counter(n for n in norm if n)
    hook = counts.most_common(1)[0] if counts else ("", 0)
    words = [clean(w) for x in sung for w in x["tokens"]]
    content = Counter(w for w in words if w not in WEAK and len(w) > 2)
    return {
        "hook": next((x["text"] for x, n in zip(sung, norm) if n == hook[0]), ""),
        "hook_times": hook[1],
        "repeated_share": sum(c for c in counts.values() if c > 1) / max(1, len(norm)),
        "vocabulary": len(set(words)) / max(1, len(words)),
        "top_words": content.most_common(6),
    }
