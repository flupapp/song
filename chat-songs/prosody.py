"""Syllables and sung spellings for chat text (emotes, usernames, slang)."""

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
SAY_AS: dict[str, str] = json.loads((DATA / "say_as.json").read_text(encoding="utf-8"))
_SAY_LOWER = {k.lower(): v for k, v in SAY_AS.items()}

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+(?:['’][A-Za-z]+)*")

# Words the vowel-group heuristic gets wrong.
_EXCEPTIONS = {
    "idea": 3, "area": 3, "real": 1, "every": 2, "everyone": 3, "everything": 3,
    "fire": 1, "hour": 1, "our": 1, "business": 2, "quiet": 2, "create": 2,
    "poem": 2, "science": 2, "cruel": 2, "ruin": 2, "lion": 2, "video": 3,
    "radio": 3, "maybe": 2, "okay": 2, "people": 2, "little": 2, "whole": 1,
    "forever": 3, "evening": 2, "different": 2, "family": 3, "something": 2,
    "someone": 2, "sometimes": 2, "somewhere": 2, "vibe": 1,
    "here": 1, "there": 1, "where": 1, "were": 1, "are": 1, "awe": 1, "silencio": 4,
    "somebody": 3, "boyo": 2, "boyos": 2, "react": 2, "reacts": 2, "reacting": 3,
    "boyonara": 4,
}


def say(token: str) -> str:
    """Spelling a singer can pronounce: override table, then CamelCase split."""
    hit = SAY_AS.get(token) or _SAY_LOWER.get(token.lower())
    if hit:
        return hit
    name = token.strip("_")
    bare = name.rstrip("0123456789")
    if len(bare) >= 4:
        name = bare
    name = name.replace("_", " ")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)


def _word(word: str) -> int:
    if word.isdigit():
        return 2 * len(word)
    # STFU, HD, BRB: vowel-less capitals are spelled out letter by letter.
    if word.isupper() and 2 <= len(word) <= 5 and not re.search(r"[AEIOUY]", word):
        return sum(3 if c == "W" else 1 for c in word)
    w = word.lower().replace("’", "'")
    contraction = 1 if re.search(r"[^aeiou']n't$", w) else 0
    w = re.sub(r"[^a-z]", "", w)
    if not w:
        return 0
    if w in _EXCEPTIONS:
        return _EXCEPTIONS[w]
    n = len(re.findall(r"[aeiouy]+", w))
    if n > 1 and w.endswith("e") and not w.endswith(("ee", "ye", "oe")):
        if not (w.endswith("le") and len(w) > 2 and w[-3] not in "aeiouy"):
            n -= 1
    # "-ed" is silent after a consonant; after a vowel (employed, agreed) the e is already in that group.
    if n > 1 and w.endswith("ed") and w[-3] not in "tdaeiouy":
        n -= 1
    if n > 1 and w.endswith("es") and w[-3] not in "sxzhcgaeiouy" and not w.endswith("les"):
        n -= 1
    if re.search(r"[aeiouy]ing$", w):
        n += 1
    return max(1, n + contraction)


def syllables(line: str) -> int:
    """Syllables on the line: trailing (ad-libs) and [cues] excluded, but a line
    that is nothing but an ad-lib (a crowd answer) counts."""
    whole = re.fullmatch(r"\s*\(([^()]*)\)\s*", line)
    line = whole.group(1) if whole else re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", line)
    total = 0
    for token in TOKEN_RE.findall(line):
        for part in re.split(r"[\s\-]+", say(token)):
            total += _word(part)
    return total
