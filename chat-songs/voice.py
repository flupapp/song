#!/usr/bin/env python3
"""Mine one chatter's voice from the ingested flup logs.

    python songs/voice.py <chatter>                 # writes songs/out/<chatter>/voice.md
    python songs/voice.py <chatter> --about meeting # their messages mentioning a word
    python songs/voice.py                        # list chatters with message counts

Everything is counted, nothing is guessed: what makes a word "theirs" is how
much more often they use it than the rest of the chat (log-odds z-score).
Refresh the logs first with `python personas/ingest.py --users <name> --full`.
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

from prosody import TOKEN_RE, syllables

ROOT = Path(__file__).resolve().parent
MESSAGES = ROOT.parent / "personas" / "data" / "messages.jsonl"
OUT = ROOT / "out"

# Never quoted back into a song: slurs against groups.
SLUR_RE = re.compile(r"\b(n[i1]gg\w*|fag\w*|retard\w*|tr[a4]nn(y|ies)|kikes?|sp[i1]cs?|chinks?)\b", re.I)
URL_RE = re.compile(r"https?://\S+|\bwww\.\S+|\b[\w-]+(\.[\w-]+)+/\S*")

STOP = set(
    "a an and are as at be but by do for from get go got had has have he her him his i if im in "
    "is it its just like me my no not of on or our out she so that the their them then there they "
    "this to too u up us was we were what when which who will with would you your".split()
)

TEMPER = {
    "swearing": r"\b(fuck\w*|shit\w*|bitch\w*|ass(hole)?|damn|cunt\w*|dick\w*|wtf|stfu|bastard|piss\w*)\b",
    "laughing": r"\b(lol\w*|lulw?|lmao|a?ha(ha)+\w*|kek\w*|nyehe\w*|hehe\w*|xd)\b",
    "roasting": r"\b(chud|idiot\w*|loser|cuck\w*|dumb\w*|clown|bozo|noob|stfu|cringe)\b",
    "affection": r"\b(love|luv|ty|thanks|thank you|gl|gg|hug\w*|cute\w*|proud|petpet|gn|gm)\b",
    "griping": r"\b(why|bruh|unlucky|sadge|hate|broke\w*|bug\w*|tired|sad|sigh|cry\w*)\b",
    "questions": r"\?\s*(\S+)?$",
    "exclaiming": r"!(\s|$)",
}
TEMPER_RE = {k: re.compile(v, re.I) for k, v in TEMPER.items()}
LAUGH_RE = re.compile(r"\b(lol\w*|lulw?|omegalul|lmao|kekw?|icant|nyehe\w*|a?ha(ha)+\w*|based|wtf)\b", re.I)
# Lines where they describe themselves: the raw material for hooks and contradictions.
SELF_RE = re.compile(r"\b(i'?m (not )?(a|the|just|too|very)\b|i just\b|my (life|job|brain|dream)\b)", re.I)
BOT_PROMPT_RE = re.compile(r"\w*flupbot", re.I)


def load() -> list[dict]:
    if not MESSAGES.exists():
        sys.exit(f"No logs at {MESSAGES}. Run: python personas/ingest.py")
    with MESSAGES.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def clean(text: str) -> str:
    return " ".join(URL_RE.sub(" ", text).split())


def tokens(text: str, emotes: set[str]) -> list[str]:
    """Words lowercased; emote names keep their case (it is part of the name)."""
    return [t if t in emotes else t.lower().replace("’", "'") for t in TOKEN_RE.findall(clean(text))]


def emote_names(msgs: list[dict]) -> set[str]:
    return {e for m in msgs for e in m["emotes"]}


def usable(text: str) -> bool:
    """Human-typed words: not a command, not braille/ASCII art."""
    if not text or text.startswith(("!", "$")) or SLUR_RE.search(text):
        return False
    plain = sum(c.isascii() or c.isalpha() for c in text)
    return plain / len(text) > 0.8


def shouting(text: str) -> bool:
    words = [w for w in text.split() if w.isalpha() and len(w) > 1]
    return len(words) >= 3 and sum(w.isupper() for w in words) / len(words) > 0.7


def log_odds(mine: Counter, rest: Counter, min_count: int) -> list[tuple[str, int, float]]:
    """(term, my count, z) for terms over-used by this chatter vs everyone else."""
    n_mine, n_rest = sum(mine.values()), sum(rest.values())
    total = n_mine + n_rest
    a0 = 1000.0
    out = []
    for term, y in mine.items():
        if y < min_count:
            continue
        other = rest.get(term, 0)
        a = a0 * (y + other) / total
        delta = math.log((y + a) / (n_mine + a0 - y - a)) - math.log((other + a) / (n_rest + a0 - other - a))
        out.append((term, y, delta / math.sqrt(1 / (y + a) + 1 / (other + a))))
    return sorted(out, key=lambda r: -r[2])


def ngrams(toks: list[str]) -> set[str]:
    found = set()
    for n in (2, 3, 4):
        for i in range(len(toks) - n + 1):
            gram = toks[i : i + n]
            if len(set(gram)) > 1 and any(t not in STOP for t in gram):
                found.add(" ".join(gram))
    return found


def varied(pool: list[tuple], limit: int) -> list[tuple]:
    """Best lines first, at most three naming the same person."""
    used: Counter = Counter()
    picked = []
    for entry in sorted(pool, key=lambda r: -r[0]):
        addressed = entry[-1]
        if any(used[name] >= 3 for name in addressed):
            continue
        used.update(addressed)
        picked.append(entry)
        if len(picked) == limit:
            break
    return picked


def reacted(chatter: str, msgs: list[dict], limit: int) -> list[tuple[str, int, str]]:
    """Their lines that drew a reply or a laugh from someone else within eight messages."""
    ordered = sorted(msgs, key=lambda m: m["id"])
    me = chatter.lower()
    scored = []
    for i, m in enumerate(ordered):
        if m["user"].lower() != me:
            continue
        text = clean(m["text"])
        if not usable(text) or not 4 <= len(text.split()) <= 30 or BOT_PROMPT_RE.search(text):
            continue
        fans: dict[str, int] = {}
        for other in ordered[i + 1 : i + 9]:
            who = other["user"].lower()
            if who == me or who.endswith("bot"):
                continue
            if (other.get("reply_to") or "").lower() == me:
                fans[who] = 2
            elif LAUGH_RE.search(other["text"]):
                fans.setdefault(who, 1)
        points = sum(fans.values())
        if points >= 2:
            scored.append((points, m["id"], text, m["ts"][:10]))
    scored.sort(reverse=True)
    return [(text, mid, day) for _, mid, text, day in scored[:limit]]


def analyse(chatter: str, msgs: list[dict]) -> str:
    emotes = emote_names(msgs)
    mine = [m for m in msgs if m["user"].lower() == chatter.lower()]
    if not mine:
        sys.exit(
            f"No messages for '{chatter}'. Run: python personas/ingest.py --users {chatter} --full"
        )
    words_me, words_rest, grams_me, grams_rest = Counter(), Counter(), Counter(), Counter()
    temper_me, temper_rest = Counter(), Counter()
    emo, emo_rest, swears, repeated, mentions = Counter(), Counter(), Counter(), Counter(), Counter()
    emo_examples: dict[str, list[str]] = {}
    n_rest = 0
    rows = []  # (message, cleaned text, tokens)
    me = chatter.lower()
    for m in msgs:
        is_me = m["user"].lower() == me
        text = clean(m["text"])
        toks = tokens(m["text"], emotes)
        unique = set(toks)
        (words_me if is_me else words_rest).update(unique)
        (grams_me if is_me else grams_rest).update(ngrams(toks))
        hits = [k for k, rx in TEMPER_RE.items() if rx.search(text)]
        if shouting(text):
            hits.append("shouting")
        (temper_me if is_me else temper_rest).update(hits)
        (emo if is_me else emo_rest).update(set(m["emotes"]))
        if not is_me:
            n_rest += 1
            continue
        rows.append((m, text, toks))
        swears.update(x.group(0).lower() for x in TEMPER_RE["swearing"].finditer(text))
        mentions.update(w[1:].rstrip(",.:!?") for w in text.split() if w.startswith("@") and len(w) > 2)
        if usable(text):
            if len(unique - emotes) >= 2:
                repeated[text] += 1
            for e in m["emotes"]:
                ex = emo_examples.setdefault(e, [])
                if len(ex) < 2 and len(unique - emotes) >= 3 and len(text) < 90:
                    ex.append(text)

    n = len(mine)
    # Who gets addressed is listed separately; names must not drown the actual vocabulary.
    names = {m["user"].lower() for m in msgs} | {name.lower() for name in mentions}
    sig_words = [
        r
        for r in log_odds(words_me, words_rest, 3)
        if r[0] not in STOP and len(r[0]) > 1 and r[0].lower() not in names
    ]
    score = {term: z for term, _, z in sig_words if z > 0}
    floor = max(3, n // 5000)
    sig_grams: list[tuple[str, int, float]] = []
    for gram, count, z in log_odds(grams_me, grams_rest, floor):
        if len(sig_grams) == 30 or z <= 0:
            break
        if SLUR_RE.search(gram) or any(gram in g or g in gram for g, _, _ in sig_grams):
            continue
        sig_grams.append((gram, count, z))

    # Quote bank: real lines, bucketed by how long they are to sing.
    buckets = {(3, 5): [], (6, 8): [], (9, 11): [], (12, 16): []}
    rants = []
    seen = set()
    for m, text, toks in rows:
        key = " ".join(toks)
        words = [t for t in toks if t not in emotes]
        if key in seen or not usable(text) or len(set(words)) < 2 or len(set(toks)) * 2 < len(toks):
            continue
        seen.add(key)
        line = text.replace("@", "")
        size = syllables(line)
        top = sorted((score.get(t, 0) for t in set(toks)), reverse=True)[:3]
        weight = sum(top) / 3
        addressed = frozenset(t.lower() for t in toks if t.lower() in names)
        entry = (weight, size, line, m["id"], m["ts"][:10], addressed)
        if 20 <= size <= 70 and re.search(r"\b(i|im|my|me|bro|mhm)\b", line, re.I):
            rants.append(entry)
        for (lo, hi), pool in buckets.items():
            if lo <= size <= hi:
                pool.append(entry)

    sizes = [syllables(t) for _, t, _ in rows if t]
    total_sizes = len(sizes) or 1
    bursts = [
        ("1-4", sum(s <= 4 for s in sizes)),
        ("5-9", sum(5 <= s <= 9 for s in sizes)),
        ("10-15", sum(10 <= s <= 15 for s in sizes)),
        ("16+", sum(s >= 16 for s in sizes)),
    ]
    hours = Counter(m["ts"][11:13] for m in mine)

    out = [f"# Voice sheet: {chatter}", ""]
    out.append(f"{n} messages, {mine and min(m['ts'] for m in mine)[:10]} to {max(m['ts'] for m in mine)[:10]}.")
    if n < 1000:
        out.append(
            f"**Thin data.** Backfill before writing: `python personas/ingest.py --users {chatter} --full`"
        )
    out += [
        "",
        "## Talking rhythm (syllables per message)",
        ", ".join(f"{label}: {100 * c // total_sizes}%" for label, c in bursts),
        f"Busiest hours (site time): {', '.join(h + ':00' for h, _ in hours.most_common(4))}",
        "",
        "## Temperament (share of messages, and multiple of the chat average)",
    ]
    for k in [*TEMPER, "shouting"]:
        mine_rate = temper_me[k] / n
        other_rate = temper_rest[k] / n_rest if n_rest else 0
        ratio = f"{mine_rate / other_rate:.1f}x" if other_rate else "-"
        out.append(f"- {k}: {100 * mine_rate:.1f}% ({ratio})")
    out += ["", "## Swear words", ", ".join(f"{w} {c}" for w, c in swears.most_common(12)) or "none"]
    out += [
        "",
        "## Signature words (theirs far more than anyone's)",
        ", ".join(f"{w} {c}" for w, c, z in sig_words[:80] if z > 0 and not SLUR_RE.search(w)),
        "",
        "## Signature phrases",
        ", ".join(f'"{g}" {c}' for g, c, _ in sig_grams) or "none",
        "",
        "## Things they post over and over",
    ]
    out += [f"- {c}x {t}" for t, c in repeated.most_common(20) if c >= 3] or ["none"]
    out += ["", "## Emotes (count, multiple of chat usage, in context)"]
    for e, c in emo.most_common(25):
        other = emo_rest.get(e, 0) / n_rest if n_rest else 0
        ratio = f"{(c / n) / other:.1f}x" if other else "only them"
        example = " / ".join(emo_examples.get(e, []))
        out.append(f"- {e} {c} ({ratio}){': ' + example if example else ''}")
    out += ["", "## Who they talk to", ", ".join(f"{u} {c}" for u, c in mentions.most_common(10)) or "nobody"]
    out += ["", "## Lines chat reacted to (replies or laughs right after; the ones people remember)"]
    out += [f"- {line}  `{mid} {day}`" for line, mid, day in reacted(chatter, msgs, 40)]
    out += ["", "## What they say about themselves (look for claims they later contradict)"]
    selves = [(len(t), m["id"], m["ts"][:10], t) for m, t, _ in rows if SELF_RE.search(t) and usable(t)]
    seen_self: set[str] = set()
    for size, mid, day, line in sorted(selves, key=lambda r: -r[1]):
        if 12 <= size <= 110 and line.lower() not in seen_self and not BOT_PROMPT_RE.search(line):
            seen_self.add(line.lower())
            out.append(f"- {line}  `{mid} {day}`")
            if len(seen_self) == 60:
                break
    out += ["", "## Quote bank (real messages, by syllables; already bar-sized)"]
    for (lo, hi), pool in buckets.items():
        out += ["", f"### {lo}-{hi} syllables"]
        for _, size, line, mid, day, _ in varied(pool, 30):
            out.append(f"- ({size}) {line}  `{mid} {day}`")
    out += ["", "## Long rants (story and premise material; skip pasted articles)"]
    for _, size, line, mid, day, _ in varied(rants, 25):
        out.append(f"- {line}  `{mid} {day}`")
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("chatter", nargs="?")
    ap.add_argument("--about", help="print this chatter's messages containing WORD (newest last)")
    ap.add_argument("--limit", type=int, default=60)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    msgs = load()
    if not args.chatter:
        for user, count in Counter(m["user"] for m in msgs).most_common():
            print(f"{count:7d}  {user}")
        return 0
    if args.about:
        needle = args.about.lower()
        hits = [
            m
            for m in msgs
            if m["user"].lower() == args.chatter.lower()
            and needle in m["text"].lower()
            and usable(clean(m["text"]))
        ]
        for m in sorted(hits, key=lambda m: m["ts"])[-args.limit :]:
            print(f"{m['id']} {m['ts'][:10]}  {clean(m['text'])}")
        print(f"-- {len(hits)} matches")
        return 0
    report = analyse(args.chatter, msgs)
    path = OUT / args.chatter.lower() / "voice.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
