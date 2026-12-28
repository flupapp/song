#!/usr/bin/env python3
"""Build songs/dashboard.html: how a chat song gets made on Suno through the MCP server.

    python songs/dashboard.py [--open]

Reads the ledger, payloads, genres, forms and data/suno.json (a snapshot of the account and the
MCP tool list; ask omp to refresh it). The page is one offline file, apart from cover art.
"""

import json
import sys
import webbrowser
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dashboard.html"
CREDITS_PER_CREATE = 10


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# (name, lane, cost, what happens, command or call, what to look for)
STEPS = [
    ("Logs", "pc", "free", "Store the chatter's messages. Skip if voice.py already lists them with 1000 or more.",
     "python songs/voice.py\npython personas/ingest.py --users <name> --full",
     "Thin or old logs give generic lyrics. Refresh before writing."),
    ("Voice", "pc", "free", "Build their voice sheet: vocabulary, temper, emotes, real lines sorted by syllable count.",
     "python songs/voice.py <name>\npython songs/voice.py <name> --about <word>",
     "Read songs/out/<name>/voice.md in full. Never invent facts about the person."),
    ("Premise", "pc", "free", "One sentence built from something they keep doing. Pick 8 to 20 messages and drop the rest.",
     "",
     "The hook is a sentence they really typed, ideally making fun of themselves."),
    ("Music", "pc", "free", "Choose a song shape and a genre from how they talk. One genre unless you ask for a blend.",
     "python songs/compose.py menu --chatter <name>",
     "Starred entries were used recently. Pick something else."),
    ("Sheet", "pc", "free", "Lay out empty bar slots with a syllable range for every line.",
     "python songs/compose.py sheet <name> <slug> --form F --genre G [--hook G2] [--bpm N]",
     "Fix tempo-clash and length warnings before writing a word."),
    ("Write", "pc", "free", "Fill song.txt: title, vocal, one line per slot, style box, exclude box.",
     "songs/out/<name>/<slug>/song.txt",
     "Style near 800 characters with BPM first. Exclude under ten short nouns. No artist names."),
    ("Check", "pc", "free", "Run the checker until there are no errors, then do one rewrite pass for the best lines.",
     "python songs/compose.py check songs/out/<name>/<slug>",
     "It catches bad songs. It cannot make a good one."),
    ("Payload", "pc", "free", "Turn song.txt into the exact Suno settings, with names and emotes spelled how they sound.",
     "python songs/compose.py payload songs/out/<name>/<slug>",
     "Never send song.txt lyrics: Suno sings digits in a username as numbers."),
    ("Account", "suno", "free", "See remaining credits and which models the plan allows.",
     "account-usage",
     "Without v6.1, leave model out and take the plan default."),
    ("Create", "suno", "spend", "Send payload.json. One call makes two takes. omp asks you before it spends.",
     "audio-create  { idempotency_key, ...payload.json }",
     "New key for each new song. Reuse a key only to retry a call that timed out."),
    ("Wait", "suno", "free", "Block until both takes are finished.",
     'audio-wait  { "ids": [take1, take2], "until": "complete" }',
     "Returns after about 50 seconds even if pending. Call it again."),
    ("Listen", "suno", "free", "Check each take twice: listen judges the words and the groove, alignment times "
     "every line. Save each alignment answer to the song's takes folder, then run flow.",
     'audio-listen  { "id": take, "question": "Which lyric lines are rushed, dragged, started late, cut off, '
     'skipped or changed? Does the tempo match <bpm> BPM? Does it end cold? Give timestamps." }\n'
     'audio-listen-wait  { "id": listen_id }\n'
     'audio-lyrics-alignment  { "id": take }\n'
     "python songs/compose.py flow songs/out/<name>/<slug>",
     "All free. Alignment can report a garbled word as placed, so trust listen and your ears for words."),
    ("Fix", "suno", "spend", "Change song.txt, check, build the payload and create again.",
     'audio-create  { idempotency_key, ...payload.json }',
     "Ask before every regeneration. Small edits of a take are on hold for now."),
    ("Record", "pc", "free", "Log the song and your verdict so the next one differs.",
     "python songs/compose.py record songs/out/<name>/<slug> --verdict keep|meh|bad|untested --suno <id> <id>",
     "Say how it sounded. The note is read before the next song."),
]

# (setting, value used here, what it does)
SETTINGS = [
    ("idempotency_key", "new per song", "Required. Same key within 24 hours returns the first result instead of charging again."),
    ("title", "from song.txt", "Song name."),
    ("lyrics", "up to 5000 characters", "Custom mode. [Name | cue] headers, repeats written out, parentheses are sung, [End | ...] last."),
    ("style", "up to 1000 characters", "Genre, BPM, voice, drums, bass, one lead instrument, arrangement by section, ending. Front counts most."),
    ("negative_style", "under 10 nouns", "What to steer away from. Only what the genre tends to drift into."),
    ("model", "v6.1", "Leave out for the plan default."),
    ("vocal_gender", "male, female or omit", "Omit to let Suno choose."),
    ("controls.weirdness", "0.40 to 0.60", "Low stays conventional, high experiments. The API takes 0 to 1; song.txt takes 0 to 100."),
    ("controls.style_influence", "0.70 to 0.85", "How closely the style box is followed."),
    ("controls.variety", "0", "Above 0, Suno rewrites your style box before making the song."),
    ("duration", "usually omitted", "15 to 360 seconds. Strict by default when set, so a long song gets cut off."),
    ("voice_id", "on hold", "Sing in one of your Suno voices, once there is a set worth using."),
    ("custom_model_id", "on hold", "Use a custom model instead of model, once we know how to train one well."),
    ("max_mode", "never unasked", "Costs a multiple of the credits."),
]

# (what you hear, what to do)
FIXES = [
    ("A name or emote is said wrong", "Add the spelling to songs/data/say_as.json, run payload again, create again."),
    ("Lines rushed or dragged", "Correct that genre's syllables per beat in songs/data/genres.json, or lower the BPM."),
    ("A line sounds AI-written", "Add the phrase to songs/data/slop.json and replace the line with one of theirs."),
    ("A backing answer vanished", "Put ad-libs at the end of a sung line. Give punchlines to the lead voice."),
    ("gn or gm disappeared in a quiet part", "Write the words out: good night, friends."),
    ("Intro has no drums", "Say full band from the very first beat in the style box."),
    ("Genre sounds like neither", "Use one familiar genre instead of a blend."),
    ("Instrumental tail after the last line", "[End | cold stop] is not enough on its own. Crop it on suno.com."),
    ("Final word clipped", "End the line on an open vowel (go, day, mhm), not on -ct, -ks or a hard stop."),
]


def tag(name: str, body: str, **attrs: str) -> str:
    extra = "".join(f' {k.rstrip("_").replace("_", "-")}="{escape(v)}"' for k, v in attrs.items())
    return f"<{name}{extra}>{body}</{name}>"


def table(head: list[str], rows: list[list[str]], **attrs: str) -> str:
    """Cells are already HTML."""
    thead = tag("tr", "".join(tag("th", escape(h), scope="col") for h in head))
    body = "".join(tag("tr", "".join(tag("td", c) for c in row)) for row in rows)
    return tag("div", tag("table", tag("thead", thead) + tag("tbody", body), **attrs), class_="scroll")


def copyable(label: str, text: str) -> str:
    return (
        f'<div class="copy"><div class="copyhead"><h4>{escape(label)}</h4>'
        f'<button type="button" data-copy>Copy</button></div><pre>{escape(text)}</pre></div>'
    )


def workflow() -> str:
    lanes = '<span class="lane" style="grid-row:1">This PC</span><span class="lane" style="grid-row:2">Suno</span>'
    regions, details = [], []
    for i, (name, lane, cost, what, call, look) in enumerate(STEPS):
        regions.append(
            f'<button type="button" class="region {cost} {lane}" style="--col:{i + 2}" data-step="{i}" '
            f'aria-pressed="{"true" if i == 0 else "false"}"><b>{i + 1}</b>{escape(name)}</button>'
        )
        price = f"spends {CREDITS_PER_CREATE} credits" if cost == "spend" else "free"
        details.append(
            f'<article class="step" data-detail="{i}"{"" if i == 0 else " hidden"}>'
            f"<h3>{i + 1}. {escape(name)} <small class='{cost}'>{price}</small></h3><p>{escape(what)}</p>"
            + (copyable("Run" if lane == "pc" else "MCP call", call) if call else "")
            + f"<p class='look'>{escape(look)}</p></article>"
        )
    return (
        "<p>The short way: in an omp session started in this folder, type the line below. "
        "omp runs every step and asks before it spends credits.</p>"
        + copyable("Say to omp", "make a song for <chatter>")
        + "<p>The long way, to see or check each step. Pick one.</p>"
        + f'<div class="timeline">{lanes}{"".join(regions)}</div>'
        + '<p class="key"><span class="free">free</span><span class="spend">spends credits</span></p>'
        + "".join(details)
        + '<p class="note">If the Suno tools are missing or refuse the sign-in, run '
        "<code>/mcp reauth suno</code> once and sign in.</p>"
    )


def payload_of(entry: dict) -> dict | None:
    path = Path(entry["dir"]) / "payload.json"
    return load(path) if path.exists() else None


def as_call(data: dict, slug: str) -> str:
    return json.dumps({"idempotency_key": f"{slug}-1", **data}, indent=1, ensure_ascii=False)


def create_call(ledger: list[dict]) -> str:
    rows = [[tag("code", escape(k)), escape(v), escape(d)] for k, v, d in SETTINGS]
    html = (
        "<p>Two modes, never mixed. <b>Custom</b> sends your lyrics and style; chat songs always use it. "
        "<b>Simple</b> sends only <code>description</code> and Suno writes everything.</p>"
        + table(["Setting", "Used here", "What it does"], rows)
    )
    for entry in reversed(ledger):
        data = payload_of(entry)
        if data and entry["suno"]:
            html += f"<h3>A real call: {escape(entry['title'])}, sent {escape(entry['date'])}</h3>"
            html += copyable("audio-create arguments", as_call(data, Path(entry["dir"]).name))
            break
    return html


def fix_take() -> str:
    rows = [[escape(a), escape(b)] for a, b in FIXES]
    routes = [
        ("audio-covers-create", "Same song, new style. Pass the lyrics again or the cover has no vocals."),
        ("audio-create with reference_audio_ids", "On hold: small edits to words or sections of a take."),
        ("audio-extensions-create", "Continue a song from a point."),
        ("audio-mashups-create", "Blend two finished songs."),
        ("audio-lyrics-alignment", "Word timings, to find where a line lands. Free."),
        ("audio-stems-create", "Split vocals and instruments. 10 credits for two stems, 50 for twelve."),
        ("audio-download", "MP3 or WAV. May need a download credit; approve before confirm: true."),
        ("audio-settings", "Publish or unpublish. Only when you ask: songs quote real people."),
    ]
    return (
        table(["What you hear", "What to do"], rows)
        + "<h3>Other ways to change or take a song</h3>"
        + table(["Tool", "Use"], [[tag("code", escape(a)), escape(b)] for a, b in routes])
    )


def songs(ledger: list[dict], takes: dict) -> str:
    if not ledger:
        return "<p>No songs yet. Ask omp: make a song for a chatter.</p>"
    out = []
    for entry in reversed(ledger):
        blend = ", ".join(f"{r} {g}" for r, g in entry["blend"].items() if r != "default")
        sound = entry["blend"]["default"] + (f" with {blend}" if blend else "")
        head = (
            f"<summary><span class='title'>{escape(entry['title'])}</span>"
            f"<span>{escape(entry['chatter'])}</span><span>{escape(sound)}, {entry['bpm']} BPM</span>"
            f"<span class='verdict {escape(entry['verdict'])}'>{escape(entry['verdict'])}</span></summary>"
        )
        body = f"<p>{escape(entry['date'])}, shape {escape(entry['form'])}. {escape(entry['note'])}</p>"
        links = []
        for n, clip in enumerate(entry["suno"], 1):
            take = takes.get(clip)
            url = take["url"] if take else f"https://suno.com/song/{clip}"
            art = f'<img src="{escape(take["cover"])}" alt="" loading="lazy">' if take else ""
            length = f", {take['seconds'] // 60}:{take['seconds'] % 60:02d}" if take else ""
            links.append(f'<a class="take" href="{escape(url)}" target="_blank" rel="noopener">{art}Open take {n}{length}</a>')
        if links:
            body += f"<div class='takes'>{''.join(links)}</div>"
        data = payload_of(entry)
        if data:
            body += copyable("Style", data["style"]) + copyable("Exclude styles", data["negative_style"])
            body += copyable("Lyrics", data["lyrics"])
            body += copyable("audio-create arguments", as_call(data, Path(entry["dir"]).name))
        else:
            body += "<p class='note'>No payload.json yet. Run compose.py payload on this folder.</p>"
        out.append(f"<details class='song'>{head}<div>{body}</div></details>")
    return "".join(out)


def sounds(genres: dict, forms: dict) -> str:
    genre_rows = [
        [tag("b", escape(k)), f"{g['bpm'][0]} to {g['bpm'][1]}", escape(g["delivery"]), escape(g["suits"]), escape(g["sound"])]
        for k, g in genres.items()
    ]
    form_rows = [
        [tag("b", escape(k)), escape(f["idea"]), escape(", ".join(s["name"] for s in f["sections"]))]
        for k, f in forms.items()
    ]
    return (
        f"<h3>{len(genres)} genres</h3>"
        + '<input type="search" data-filter="#genres" placeholder="Filter genres: rap, 140, deadpan" aria-label="Filter genres">'
        + table(["Genre", "BPM", "Delivery", "Suits", "Sound"], genre_rows, id="genres")
        + f"<h3>{len(forms)} song shapes</h3>"
        + table(["Shape", "Idea", "Sections"], form_rows)
    )


def tools(snapshot: list[dict]) -> str:
    rows = [[tag("code", escape(t["name"])), escape(t["group"]), escape(t["does"])] for t in snapshot]
    return (
        f"<p>All {len(snapshot)} tools the Suno server offers. Chat songs need only account-usage, audio-create, "
        "audio-wait, audio-listen and audio-listen-wait.</p>"
        '<input type="search" data-filter="#tools" placeholder="Filter tools: stems, video, playlist" aria-label="Filter tools">'
        + table(["Tool", "Group", "What it does"], rows, id="tools")
    )


CSS = """
:root{color-scheme:light dark;
 --bg:light-dark(#e8ecf3,#151c2b);--panel:light-dark(#fff,#1d263a);--ink:light-dark(#17233a,#e6ebf5);
 --dim:light-dark(#53607a,#9aa6bf);--line:light-dark(#c6cedd,#35415c);--free:light-dark(#11705f,#5fd0b8);
 --spend:light-dark(#a91f5b,#ff82b2);--link:light-dark(#2a44c0,#9db0ff)}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
header,nav,main{max-width:1160px;margin:0 auto;padding:0 20px}
header{display:flex;flex-wrap:wrap;gap:12px 40px;align-items:end;justify-content:space-between;padding-top:28px}
h1,h2,h3,summary .title{font-family:Bahnschrift,"DIN Alternate","Segoe UI",sans-serif;font-stretch:condensed;line-height:1.15}
h1{font-size:2.6rem;margin:0}h2{font-size:1.7rem}h3{font-size:1.3rem;margin-top:1.8em}h4{margin:0;font-size:.9rem}
header p{margin:0;color:var(--dim)}header strong{color:var(--ink);font-size:1.25rem}
nav{display:flex;flex-wrap:wrap;gap:4px;margin-top:20px;border-bottom:2px solid var(--line)}
nav a{padding:8px 14px;color:var(--dim);text-decoration:none;border-bottom:3px solid transparent;margin-bottom:-2px}
nav a[aria-current=page]{color:var(--ink);border-color:var(--link)}
main{padding-bottom:60px}p{max-width:75ch}a{color:var(--link)}
.pages{max-width:1160px;margin:12px auto 0;padding:0 20px;display:flex;gap:18px}
code,pre{font-family:"Cascadia Code",Consolas,monospace;font-size:.86em}
button,input{font:inherit;color:inherit}
:focus-visible{outline:3px solid var(--link);outline-offset:2px}
.timeline{display:grid;grid-template-columns:72px repeat(14,minmax(0,1fr));grid-template-rows:56px 56px;gap:4px;
 background:var(--panel);padding:10px;border:1px solid var(--line);border-radius:6px}
.lane{grid-column:1;align-self:center;color:var(--dim);font-size:.85rem}
.region{grid-column:var(--col);grid-row:1;cursor:pointer;border:0;border-top:5px solid var(--free);border-radius:3px;
 background:color-mix(in srgb,var(--free) 14%,var(--panel));padding:2px 0;font-size:.78rem;line-height:1.2;overflow:hidden}
.region b{display:block;font-size:1rem}.region.suno{grid-row:2}
.region.spend{border-color:var(--spend);background:color-mix(in srgb,var(--spend) 16%,var(--panel))}
.region[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.key span{margin-right:18px;font-size:.85rem}.key span::before{content:"";display:inline-block;width:14px;height:5px;margin:0 6px 2px 0;background:currentColor}
.free{color:var(--free)}.spend{color:var(--spend)}
.step small{font:600 .85rem "Segoe UI",sans-serif;margin-left:8px}
.look{border-left:4px solid var(--line);padding-left:12px;color:var(--dim)}
.copy{margin:14px 0;background:var(--panel);border:1px solid var(--line);border-radius:6px}
.copyhead{display:flex;justify-content:space-between;align-items:center;padding:6px 8px 6px 12px;border-bottom:1px solid var(--line)}
.copyhead button{cursor:pointer;background:none;border:1px solid var(--line);border-radius:4px;padding:2px 12px;font-size:.85rem}
pre{margin:0;padding:12px;white-space:pre-wrap;overflow-wrap:anywhere;max-height:340px;overflow:auto}
.scroll{overflow-x:auto;margin:14px 0}
table{width:100%;border-collapse:collapse;background:var(--panel);font-size:.92rem}
th,td{text-align:left;vertical-align:top;padding:8px 12px;border-bottom:1px solid var(--line)}
th{color:var(--dim);font-weight:600}td code{white-space:nowrap}
input[type=search]{width:min(420px,100%);padding:8px 12px;background:var(--panel);border:1px solid var(--line);border-radius:6px}
.song{background:var(--panel);border:1px solid var(--line);border-radius:6px;margin:10px 0}
summary{cursor:pointer;padding:12px 16px;display:flex;flex-wrap:wrap;gap:4px 20px;align-items:baseline;color:var(--dim)}
summary .title{font-size:1.3rem;color:var(--ink)}.verdict{margin-left:auto}
.verdict.keep{color:var(--free)}.verdict.bad,.verdict.meh{color:var(--spend)}
.song>div{padding:0 16px 8px}.song .copy{background:var(--bg)}
.takes{display:flex;flex-wrap:wrap;gap:16px}.take{display:flex;flex-direction:column;gap:6px;width:160px}
.take img{width:160px;aspect-ratio:1;object-fit:cover;border-radius:6px;background:var(--line)}
.note{color:var(--dim);font-size:.9rem}
[hidden]{display:none!important}
@media (max-width:820px){
 .timeline{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:none;grid-auto-rows:52px}
 .lane{display:none}.region,.region.suno{grid-column:auto;grid-row:auto}}
"""

JS = """
const all=(s,r=document)=>[...r.querySelectorAll(s)];
function show(){
  const tabs=all('main>section'), id=tabs.some(s=>s.id===location.hash.slice(1))?location.hash.slice(1):tabs[0].id;
  tabs.forEach(s=>s.hidden=s.id!==id);
  all('nav a').forEach(a=>a.hash==='#'+id?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
}
addEventListener('hashchange',show);show();
document.addEventListener('click',e=>{
  const step=e.target.closest('[data-step]');
  if(step){
    all('[data-step]').forEach(b=>b.setAttribute('aria-pressed',b===step));
    all('[data-detail]').forEach(d=>d.hidden=d.dataset.detail!==step.dataset.step);
  }
  const copy=e.target.closest('[data-copy]');
  if(copy){
    navigator.clipboard.writeText(copy.closest('.copy').querySelector('pre').textContent)
      .then(()=>copy.textContent='Copied',()=>copy.textContent='Select and copy by hand')
      .finally(()=>setTimeout(()=>copy.textContent='Copy',1500));
  }
});
all('[data-filter]').forEach(input=>input.addEventListener('input',()=>{
  const words=input.value.toLowerCase().split(/\\s+/);
  all(input.dataset.filter+' tbody tr').forEach(r=>{
    const text=r.textContent.toLowerCase();r.hidden=!words.every(w=>text.includes(w));
  });
}));
"""


def build() -> str:
    ledger = load(ROOT / "ledger.json") if (ROOT / "ledger.json").exists() else []
    snapshot = ROOT / "data" / "suno.json"
    snap = load(snapshot) if snapshot.exists() else {"account": None, "takes": {}, "tools": [], "captured": ""}
    account = snap["account"]
    tabs = [
        ("steps", "Make a song", workflow()),
        ("create", "The create call", create_call(ledger)),
        ("fix", "Fix a take", fix_take()),
        ("songs", f"Songs ({len(ledger)})", songs(ledger, snap["takes"])),
        ("styles", "Genres and shapes", sounds(load(ROOT / "data" / "genres.json"), load(ROOT / "data" / "forms.json"))),
        ("tools", "All tools", tools(snap["tools"])),
    ]
    nav = "".join(f'<a href="#{i}">{escape(label)}</a>' for i, label, _ in tabs)
    main = "".join(f'<section id="{i}"><h2>{escape(label)}</h2>{body}</section>' for i, label, body in tabs)
    credits = (
        f"<p><strong>{account['credits']:,} credits</strong> of {account['monthly_limit']:,}, "
        f"about {account['credits'] // CREDITS_PER_CREATE} create calls.<br>"
        f"{escape(account['plan'])}, renews {escape(account['renews'])}. Read {escape(snap['captured'])}.</p>"
        if account
        else "<p>No account snapshot (data/suno.json) on this PC.</p>"
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Chat songs on Suno</title><style>{CSS}</style></head><body>"
        f"<header><h1>Chat songs on Suno</h1>{credits}</header>"
        '<p class="pages"><a href="guide/index.html">Song anatomy</a> <a href="analysis/index.html">Analysis</a> '
        '<a href="topics/index.html">Chat topics</a> '
        '<a href="training/index.html">Training</a> <a href="studies/index.html">Studies</a> <a href="catalog/index.html">Catalogs</a></p>'
        f"<nav>{nav}</nav><main>{main}</main><script>{JS}</script></body></html>"
    )


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT}")
    if "--open" in sys.argv[1:]:
        webbrowser.open(OUT.as_uri())
