#!/usr/bin/env python3
"""Plan, check and package a chatter song.

    python songs/compose.py menu [--chatter X]        # genres, forms, what was used lately
    python songs/compose.py sheet X SLUG --form F --genre G [--hook G] [--verse G]
                                 [--pre G] [--bridge G] [--switch G] [--bpm N]
    python songs/compose.py check   songs/out/X/SLUG  # exit 1 while anything is wrong
    python songs/compose.py payload songs/out/X/SLUG  # paste.txt + audio-create arguments
    python songs/compose.py record  songs/out/X/SLUG --verdict keep|meh|bad [--note ..] [--suno ID ..]
    python songs/compose.py flow    songs/out/X/SLUG  # sung timing of each take, line by line

`flow` reads SLUG/takes/*.align.json, the saved answers of the MCP audio-lyrics-alignment tool.
`sheet` writes sheet.json (the syllable target of every line) and song.txt
(fill in each `__ lo-hi` placeholder, the style box and the exclude box).
"""

import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import voice
from prosody import SAY_AS, TOKEN_RE, say, syllables

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LEDGER = ROOT / "ledger.json"
GENRES = json.loads((DATA / "genres.json").read_text(encoding="utf-8"))
FORMS = json.loads((DATA / "forms.json").read_text(encoding="utf-8"))

# Fastest each delivery stays intelligible, syllables per second.
MAX_RATE = {"sung": 4.6, "chant": 4.6, "shout": 4.6, "spoken": 5.5, "rap": 7.0}
STYLE_LIMIT, LYRIC_LIMIT, EXCLUDE_TERMS = 1000, 5000, 10
DIRECTION_WORDS = re.compile(
    r"\((?:[^)]*\b(softly|whispered?|spoken|shouted?|instrumental|solo|drop|build|fade|beat|x\d)\b[^)]*)\)", re.I
)


def read_ledger() -> list[dict]:
    return json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else []


def slot_range(kind: str, lo: int, hi: int) -> tuple[int, int]:
    if kind == "F":
        return lo, hi
    if kind == "S":
        return max(2, round(lo * 0.45)), max(3, round(hi * 0.65))
    return 1, 4  # T: a tag, a grunt, an emote


def feel_factor(bpm: float, genre: dict) -> float:
    """Half/normal/double time that puts the song tempo nearest this genre's home."""
    home = sum(genre["bpm"]) / 2
    return min((1.0, 2.0, 0.5), key=lambda f: abs(math.log(bpm / f / home)))


def build_sheet(form_id: str, blend: dict[str, str], bpm: int | None) -> tuple[dict, list[str]]:
    form = FORMS[form_id]
    base = blend["default"]
    bpm = bpm or round(sum(GENRES[blend.get("verse", base)]["bpm"]) / 2)
    warnings, sections, seconds = [], [], 0.0
    for name in sorted({*blend.values()}):
        genre = GENRES[name]
        felt = bpm / feel_factor(bpm, genre)
        lo, hi = genre["bpm"]
        if not lo * 0.92 <= felt <= hi * 1.08:
            warnings.append(
                f"tempo clash: {name} lives at {lo}-{hi} BPM, this song feels like {felt:.0f} there"
            )
    beats_per_bar = GENRES[base].get("beats_per_bar", 4)
    for spec in form["sections"]:
        section = {k: spec[k] for k in ("name", "role", "cue") if k in spec}
        if "shape" in spec:
            section["shape"] = spec["shape"]
        if spec["role"] == "instrumental":
            seconds += spec["bars"] * beats_per_bar * 60 / bpm
            section["lines"] = []
            sections.append(section)
            continue
        slot = spec.get("slot")
        genre_id = (slot and blend.get(slot)) or blend.get(spec["role"]) or base
        genre = GENRES[genre_id]
        factor = feel_factor(bpm, genre)
        role = "verse" if spec["role"] == "spoken" else spec["role"]
        line_beats, spb_lo, spb_hi = genre["roles"][role]
        line_seconds = line_beats * factor * 60 / bpm
        delivery = "spoken" if spec["role"] == "spoken" else genre["delivery"]
        cap = int(MAX_RATE[delivery] * line_seconds)
        lo, hi = round(line_beats * spb_lo), min(round(line_beats * spb_hi), cap)
        lo = min(lo, hi)
        section.update(genre=genre_id, delivery=delivery, line_seconds=round(line_seconds, 2))
        pattern = spec["lines"]
        # Where a line is one bar (most rap), verses and hooks need twice the lines to fill a phrase.
        one_bar = line_beats == genre.get("beats_per_bar", 4)
        if one_bar and spec["role"] in ("verse", "hook") and len(pattern) >= 4:
            pattern *= 2
        section["lines"] = [list(slot_range(k, lo, hi)) for k in pattern]
        seconds += line_seconds * sum(0.5 if k == "T" else 1 for k in pattern)
        sections.append(section)
    sheet = {"form": form_id, "blend": blend, "bpm": bpm, "seconds": round(seconds), "sections": sections}
    if not 100 <= seconds <= 250:
        warnings.append(f"estimated length {seconds / 60:.1f} min is outside 1:40-4:10; change BPM or form")
    return sheet, warnings


def skeleton(chatter: str, sheet: dict) -> str:
    blend = sheet["blend"]
    lead = " / ".join(dict.fromkeys(GENRES[g]["suno"] for g in blend.values()))
    exclude = list(dict.fromkeys(t for g in blend.values() for t in GENRES[g]["exclude"]))
    sounds = "; ".join(dict.fromkeys(GENRES[g]["sound"] for g in blend.values()))
    head = [
        "# title: ",
        "# vocal: ",
        "# weirdness: 50",
        "# style_influence: 75",
        f"# chatter: {chatter}",
        "=== STYLE",
        f"{lead}, {sheet['bpm']} BPM. [vocal sentence]. {sounds}. [arrangement: every section by name]. [ending]",
        "=== EXCLUDE",
        ", ".join(exclude[:EXCLUDE_TERMS]),
        "=== LYRICS",
    ]
    body = []
    for s in sheet["sections"]:
        body.append(f"[{s['name']} | {s['cue']}]")
        body += [f"__ {lo}-{hi}" for lo, hi in s["lines"]]
        body.append("")
    body.append("[End | cold stop]")
    return "\n".join(head + body) + "\n"


def parse_song(text: str) -> dict:
    meta, blocks, current = {}, {"STYLE": [], "EXCLUDE": [], "LYRICS": []}, None
    for line in text.splitlines():
        if line.startswith("=== "):
            current = line[4:].strip()
        elif current is None:
            if line.startswith("#") and ":" in line:
                key, value = line[1:].split(":", 1)
                meta[key.strip()] = value.strip()
        elif current in blocks:
            blocks[current].append(line)
    return {
        "meta": meta,
        "style": " ".join(x.strip() for x in blocks["STYLE"] if x.strip()),
        "exclude": " ".join(x.strip() for x in blocks["EXCLUDE"] if x.strip()),
        "lyrics": "\n".join(blocks["LYRICS"]).strip(),
    }


def lyric_sections(lyrics: str, names: set[str]) -> list[tuple[str, str, list[str]]]:
    """(name, header, sung lines). Bracket lines that are not sheet names are inline cues."""
    out: list[tuple[str, str, list[str]]] = []
    for raw in lyrics.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].split("|")[0].strip()
            if name in names or name == "End":
                out.append((name, line, []))
            continue
        if not out:
            out.append(("", "", []))
        out[-1][2].append(line)
    return out


def stresses(line: str) -> int:
    """Content words: roughly the syllables that want to sit on a beat."""
    words = re.findall(r"[A-Za-z']+", re.sub(r"\([^)]*\)", " ", line))
    return sum(w.lower() not in voice.STOP for w in words)


def check_slots(sheet: dict, sung: list, errors: list, warnings: list) -> None:
    planned = sheet["sections"]
    got = [s for s in sung if s[0] != "End"]
    if [s["name"] for s in planned] != [name for name, _, _ in got]:
        errors.append(
            "sections differ from the sheet: want "
            + " > ".join(s["name"] for s in planned)
            + "; got "
            + " > ".join(n or "(no header)" for n, _, _ in got)
        )
        return
    shapes: dict[str, list[tuple[dict, list[str]]]] = {}
    for spec, (name, header, lines) in zip(planned, got):
        if "|" not in header:
            warnings.append(f"[{name}] has no performance cue after a pipe")
        if len(lines) != len(spec["lines"]):
            errors.append(f"[{name}] needs {len(spec['lines'])} lines, has {len(lines)}")
            continue
        if "shape" in spec:
            shapes.setdefault(spec["shape"], []).append((spec, lines))
        for i, (line, (lo, hi)) in enumerate(zip(lines, spec["lines"]), 1):
            if line.startswith("__"):
                errors.append(f"[{name}] line {i} is still a placeholder")
                continue
            n = syllables(line)
            if not lo <= n <= hi:
                off = lo - n if n < lo else n - hi
                (warnings if off == 1 else errors).append(
                    f"[{name}] line {i}: {n} syllables, slot is {lo}-{hi} ({spec['genre']}): {line}"
                )
            rate = n / spec["line_seconds"]
            if rate > MAX_RATE[spec["delivery"]] + 0.3:
                errors.append(f"[{name}] line {i}: {rate:.1f} syllables/sec is too fast to be {spec['delivery']}")
            beats = spec["line_seconds"] * sheet["bpm"] / 60 / feel_factor(sheet["bpm"], GENRES[spec["genre"]])
            limit = round(beats * (1.75 if spec["delivery"] == "rap" else 1.0)) + 1
            if stresses(line) > limit:
                warnings.append(
                    f"[{name}] line {i}: {stresses(line)} stressed words on {beats:.0f} beats, will be mumbled: {line}"
                )
    for shape, uses in shapes.items():
        first_spec, first = uses[0]
        for j, (spec, lines) in enumerate(uses[1:], 1):
            if shape == "hook":
                if lines != first and j < len(uses) - 1:
                    errors.append(f"[{spec['name']}] differs from the first hook; only the final one may change")
                elif lines and first and sum(a != b for a, b in zip(lines, first)) > len(first) // 2:
                    errors.append(f"[{spec['name']}] rewrites most of the hook; keep it recognisable")
                continue
            for i, (a, b) in enumerate(zip(first, lines), 1):
                if abs(syllables(a) - syllables(b)) > 2:
                    warnings.append(
                        f"[{spec['name']}] line {i} has {syllables(b)} syllables but [{first_spec['name']}] "
                        f"line {i} has {syllables(a)}; same melody, make them match"
                    )


def check_writing(chatter: str, msgs: list[dict], lines: list[str], errors: list, warnings: list, info: list) -> None:
    slop = json.loads((DATA / "slop.json").read_text(encoding="utf-8"))
    emotes = voice.emote_names(msgs)
    mine = [voice.clean(m["text"]) for m in msgs if m["user"].lower() == chatter.lower()]
    if not mine:
        errors.append(f"no logs for chatter '{chatter}'")
        return
    theirs_text = "\n".join(mine).lower()
    theirs = Counter(t.lower() for text in mine for t in set(TOKEN_RE.findall(text)))
    said_by_anyone = {t.lower() for m in msgs for t in TOKEN_RE.findall(m["text"])}

    def their_own(phrase: str) -> bool:
        return len(re.findall(rf"(?<!\w){re.escape(phrase)}(?!\w)", theirs_text)) >= 2

    for line in lines:
        low = line.lower().replace("’", "'")
        for word in TOKEN_RE.findall(low):
            if word in slop["words"] and not their_own(word):
                errors.append(f"AI-lyric word '{word}' (they never say it): {line}")
        for phrase in slop["phrases"]:
            if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", low) and not their_own(phrase):
                errors.append(f"AI-lyric phrase '{phrase}': {line}")
        for label, pattern in slop["structures"].items():
            hit = re.search(pattern, low)
            if hit and not their_own(hit.group(0)):
                errors.append(f"AI sentence shape ({label}): {line}")
        if re.search(r"\d", " ".join(say(t) for t in TOKEN_RE.findall(line))):
            warnings.append(f"digits get sung unpredictably, write them out: {line}")
        if voice.SLUR_RE.search(line):
            errors.append(f"slur: Suno rejects it and it does not belong in a song: {line}")

    own_grams = set()
    for text in mine:
        toks = [t.lower() for t in TOKEN_RE.findall(text)]
        own_grams.update(tuple(toks[i : i + 3]) for i in range(len(toks) - 2))
    content, foreign, grounded = Counter(), [], 0
    emote_lower = {e.lower() for e in emotes}
    for line in lines:
        toks = [t.lower() for t in TOKEN_RE.findall(line)]
        words = [t for t in toks if t not in voice.STOP and len(t) > 1]
        content.update(words)
        quoted = any(tuple(toks[i : i + 3]) in own_grams for i in range(len(toks) - 2))
        signature = any(t in emote_lower and theirs[t] >= 3 for t in toks)
        if quoted or signature:
            grounded += 1
        foreign += [w for w in words if w not in said_by_anyone]
    total = sum(content.values()) or 1
    spoken_by_them = sum(c for w, c in content.items() if theirs[w]) / total
    share = grounded / len(lines) if lines else 0
    info.append(f"{spoken_by_them:.0%} of content words are in their own messages")
    info.append(f"{share:.0%} of lines carry their exact phrasing or their emotes")
    if spoken_by_them < 0.7:
        errors.append("under 70% of the vocabulary is theirs: this could be about anyone")
    if share < 0.4:
        errors.append("under 40% of lines carry their phrasing or emotes: pull more from the quote bank")
    if foreign:
        info.append("words nobody in chat has ever typed (check each is deliberate): " + ", ".join(sorted(set(foreign))))

    # Rhyme is wanted; only the worn-out pairs sound generated.
    last = [(re.findall(r"[a-z]+", x.lower()) or [""])[-1] for x in lines]
    for x, y in zip(last, last[1:]):
        if [x, y] in slop["rhyme_pairs"] or [y, x] in slop["rhyme_pairs"]:
            errors.append(f"stock rhyme pair: {x}/{y}")
    starts = Counter((x.split() or [""])[0].lower() for x in lines)
    word, count = starts.most_common(1)[0]
    if len(lines) >= 12 and count / len(lines) > 0.25:
        warnings.append(f"{count} of {len(lines)} lines start with '{word}'")
    sizes = [syllables(x) for x in lines]
    if len(sizes) > 8 and statistics.pstdev(sizes) < 1.5:
        warnings.append("every line is nearly the same length; the melody will loop")


def check(folder: Path) -> tuple[list[str], list[str], list[str]]:
    sheet = json.loads((folder / "sheet.json").read_text(encoding="utf-8"))
    song = parse_song((folder / "song.txt").read_text(encoding="utf-8"))
    errors, warnings, info = [], [], []
    meta, style, lyrics = song["meta"], song["style"], song["lyrics"]

    if not meta.get("title"):
        errors.append("no title")
    if meta.get("vocal") not in ("", "male", "female", None):
        errors.append("vocal must be male, female or empty")
    for key in ("weirdness", "style_influence"):
        if not re.fullmatch(r"100|\d{1,2}", meta.get(key, "")):
            errors.append(f"{key} must be a whole number 0-100")
    if len(style) > STYLE_LIMIT:
        errors.append(f"style box is {len(style)} characters, Suno cuts it at {STYLE_LIMIT}")
    if re.search(r"\[[^\]]*\]", style):
        errors.append("style box still has [placeholders]")
    if str(sheet["bpm"]) not in style[:200]:
        errors.append(f"put '{sheet['bpm']} BPM' at the start of the style box")
    if re.search(r"\b(no|without|avoid)\s+\w+", style, re.I):
        errors.append("negatives in the style box add what they name; move them to EXCLUDE")
    terms = [t for t in song["exclude"].split(",") if t.strip()]
    if len(terms) > EXCLUDE_TERMS:
        errors.append(f"{len(terms)} exclude terms; keep it to {EXCLUDE_TERMS}")
    for term in terms:
        if re.search(rf"(?<!\w){re.escape(term.strip())}(?!\w)", style, re.I):
            errors.append(f"'{term.strip()}' is both excluded and asked for in the style box")

    if len(lyrics) > LYRIC_LIMIT:
        errors.append(f"lyrics are {len(lyrics)} characters, limit {LYRIC_LIMIT}")
    if re.search(r"\[repeat|\bx\s?\d\b|\[[^\]]*x\d[^\]]*\]", lyrics, re.I):
        errors.append("write every repeat out in full; Suno does not expand 'x2' or [Repeat]")
    for hit in DIRECTION_WORDS.finditer(lyrics):
        errors.append(f"parentheses get sung; move the direction into a header cue: {hit.group(0)}")
    names = {s["name"] for s in sheet["sections"]}
    sung = lyric_sections(lyrics, names)
    if not sung or sung[-1][0] != "End" or sung[-1][2]:
        errors.append("lyrics must finish with an [End | ...] tag")
    check_slots(sheet, sung, errors, warnings)
    lines = [x for _, _, block in sung for x in block if not x.startswith("__")]
    if lines:
        unique = list(dict.fromkeys(lines))
        chatter = meta.get("chatter") or folder.parent.name
        check_writing(chatter, voice.load(), unique, errors, warnings, info)
        hooks = {x.lower() for x in unique}
        for old in read_ledger():
            if old["dir"] != folder.resolve().as_posix():
                reused = hooks & {x.lower() for x in old["lines"]}
                if len(reused) >= 2:
                    warnings.append(f"{len(reused)} lines already used in '{old['title']}' ({old['chatter']})")
    info.append(f"about {sheet['seconds'] // 60}:{sheet['seconds'] % 60:02d} at {sheet['bpm']} BPM")
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings)), info


def respell(lyrics: str, emotes: set[str]) -> str:
    """Emote and user names the way they should be sung; headers untouched."""

    known = {k.lower() for k in SAY_AS}

    def swap(match: re.Match) -> str:
        token = match.group(0)
        if token not in emotes and token.lower() not in known:
            return token
        sung = say(token)
        # Capitals are how Suno hears a shout; a respelling must not lose it.
        return sung.upper() if token.isupper() and len(token) > 2 else sung

    return "\n".join(
        line if line.lstrip().startswith("[") else TOKEN_RE.sub(swap, line) for line in lyrics.splitlines()
    )


def payload(folder: Path) -> dict:
    song = parse_song((folder / "song.txt").read_text(encoding="utf-8"))
    msgs = voice.load()
    emotes = voice.emote_names(msgs) | {m["user"] for m in msgs}
    meta = song["meta"]
    out = {
        "title": meta["title"],
        "lyrics": respell(song["lyrics"], emotes),
        "style": song["style"],
        "negative_style": song["exclude"],
        "model": "v6.1",
        "controls": {
            "weirdness": int(meta["weirdness"]) / 100,
            "style_influence": int(meta["style_influence"]) / 100,
            "variety": 0,
        },
    }
    if meta.get("vocal"):
        out["vocal_gender"] = meta["vocal"]
    return out


def sung_lines(words: list[dict]) -> list[dict]:
    """Suno's aligned word pieces joined back into lyric lines; newlines in the pieces split them."""
    out, line = [], None
    for word in words:
        for i, part in enumerate(word["word"].split("\n")):
            if i:
                line = None
            if not part.strip():
                continue
            if line is None:
                line = {"text": "", "start": word["start_s"], "end": word["end_s"], "unplaced": []}
                out.append(line)
            line["text"] += part
            line["end"] = max(line["end"], word["end_s"])
            if not word["success"]:
                line["unplaced"].append(part.strip())
    return out


def flow(folder: Path) -> None:
    sheet = json.loads((folder / "sheet.json").read_text(encoding="utf-8"))
    limit = MAX_RATE[GENRES[sheet["blend"]["default"]]["delivery"]]
    files = sorted((folder / "takes").glob("*.align.json"))
    if not files:
        sys.exit(f"save audio-lyrics-alignment answers as {folder / 'takes'}/<take>.align.json first")
    for path in files:
        answer = json.loads(path.read_text(encoding="utf-8-sig"))
        take = path.name.removesuffix(".align.json")
        if answer["status"] != "complete":
            print(f"== {take}: alignment is {answer['status']}")
            continue
        lines = sung_lines(answer["words"])
        if not lines:
            print(f"== {take}: no sung words")
            continue
        print(f"== {take}: first word at {lines[0]['start']:.1f}s, too fast above {limit} syllables/s")
        print("  start  length  syl/s  pause")
        previous = lines[0]["start"]
        for line in lines:
            length = line["end"] - line["start"]
            rate = syllables(line["text"]) / length if length > 0 else 0.0
            marks = ["FAST"] if rate > limit else []
            if line["unplaced"]:
                marks.append("UNPLACED " + " ".join(line["unplaced"]))
            print(
                f"{line['start']:7.1f} {length:6.1f}s {rate:6.1f} {line['start'] - previous:5.1f}s  "
                f"{line['text'].strip()}  {' '.join(marks)}".rstrip()
            )
            previous = line["end"]


def menu(chatter: str | None) -> None:
    ledger = read_ledger()
    recent = ledger[-6:]
    used_forms = {s["form"] for s in recent} | {s["form"] for s in ledger if s["chatter"] == chatter}
    used_genres = {g for s in recent for g in s["blend"].values()} | {
        g for s in ledger if s["chatter"] == chatter for g in s["blend"].values()
    }
    if chatter:
        print(f"# songs already made for {chatter}")
        for s in ledger:
            if s["chatter"] == chatter:
                print(f"  {s['title']}: {s['form']}, {s['blend']}, {s['bpm']} BPM, {s['verdict']}")
    print("# genres (* = used recently, pick something else)")
    for name, g in GENRES.items():
        mark = "*" if name in used_genres else " "
        print(f"{mark} {name:15s} {g['bpm'][0]:>3}-{g['bpm'][1]:<3} {g['delivery']:6s} {g['suits']}")
    print("# forms")
    for name, f in FORMS.items():
        mark = "*" if name in used_forms else " "
        print(f"{mark} {name:17s} {f['idea']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("menu").add_argument("--chatter")
    p = sub.add_parser("sheet")
    p.add_argument("chatter")
    p.add_argument("slug")
    p.add_argument("--form", required=True, choices=FORMS)
    p.add_argument("--genre", required=True, choices=GENRES, help="default genre for every section")
    for role in ("verse", "pre", "hook", "bridge", "switch"):
        p.add_argument(f"--{role}", choices=GENRES)
    p.add_argument("--bpm", type=int)
    p.add_argument("--force", action="store_true", help="overwrite an existing song.txt")
    for name in ("check", "payload", "flow"):
        sub.add_parser(name).add_argument("folder", type=Path)
    p = sub.add_parser("record")
    p.add_argument("folder", type=Path)
    p.add_argument("--verdict", required=True, choices=["keep", "meh", "bad", "untested"])
    p.add_argument("--note", default="")
    p.add_argument("--suno", nargs="*", default=[])
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if args.cmd == "menu":
        menu(args.chatter)
        return 0
    if args.cmd == "sheet":
        blend = {"default": args.genre}
        blend |= {r: v for r in ("verse", "pre", "hook", "bridge", "switch") if (v := getattr(args, r))}
        chatter = args.chatter.lower()
        folder = ROOT / "out" / chatter / args.slug
        if (folder / "song.txt").exists() and not args.force:
            sys.exit(f"{folder / 'song.txt'} exists; pass --force to discard it")
        sheet, warnings = build_sheet(args.form, blend, args.bpm)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "sheet.json").write_text(json.dumps(sheet, indent=1), encoding="utf-8")
        (folder / "song.txt").write_text(skeleton(chatter, sheet), encoding="utf-8")
        for w in warnings:
            print("WARN", w)
        for name in dict.fromkeys(blend.values()):
            print(f"flow [{name}]: {GENRES[name]['flow']}")
        print(f"wrote {folder / 'song.txt'} (about {sheet['seconds']}s at {sheet['bpm']} BPM)")
        return 0
    if args.cmd == "check":
        errors, warnings, info = check(args.folder)
        for label, rows in (("ERROR", errors), ("WARN ", warnings), ("info ", info)):
            for row in rows:
                print(label, row)
        print(f"{len(errors)} errors, {len(warnings)} warnings")
        return 1 if errors else 0
    if args.cmd == "flow":
        flow(args.folder)
        return 0

    errors, _, _ = check(args.folder)
    if errors:
        sys.exit(f"{len(errors)} errors; run check and fix them first")
    if args.cmd == "payload":
        data = payload(args.folder)
        (args.folder / "payload.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        boxes = (
            ("TITLE", data["title"]),
            ("STYLE", data["style"]),
            ("EXCLUDE STYLES", data["negative_style"]),
            ("LYRICS", data["lyrics"]),
        )
        paste = "\n\n".join(f"===== {label} =====\n{value}" for label, value in boxes)
        (args.folder / "paste.txt").write_text(paste + "\n", encoding="utf-8")
        print(json.dumps(data, indent=1, ensure_ascii=False))
        print(f"paste into suno.com from {args.folder / 'paste.txt'}")
        return 0
    sheet = json.loads((args.folder / "sheet.json").read_text(encoding="utf-8"))
    song = parse_song((args.folder / "song.txt").read_text(encoding="utf-8"))
    key = args.folder.resolve().as_posix()
    ledger = [s for s in read_ledger() if s["dir"] != key]
    ledger.append(
        {
            "date": date.today().isoformat(),
            "chatter": song["meta"].get("chatter") or args.folder.parent.name,
            "title": song["meta"]["title"],
            "dir": key,
            "form": sheet["form"],
            "blend": sheet["blend"],
            "bpm": sheet["bpm"],
            "lines": [x for x in song["lyrics"].splitlines() if x.strip() and not x.startswith("[")],
            "verdict": args.verdict,
            "note": args.note,
            "suno": args.suno,
        }
    )
    LEDGER.write_text(json.dumps(ledger, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"recorded {song['meta']['title']} ({args.verdict})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
