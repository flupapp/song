"use strict";
const I = window.INDEX;
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = v => String(v).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const clock = t => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
const NOTES = ["C", "C#", "D", "E♭", "E", "F", "F#", "G", "A♭", "A", "B♭", "B"];
const RANK = { words: 0, timing: 1, audio: 2, file: 2 };
const HAVE = { audio: "Audio, layers, timings and lyrics", timing: "Word and beat timings and lyrics; no audio downloaded", words: "Lyrics only; no timings", file: "Your own audio file: measurements from the mix only" };
/* Canvas cannot parse light-dark(), so let an element resolve the theme colour first. */
const css = name => {
  const probe = document.body.appendChild(document.createElement("i"));
  probe.style.color = `var(${name})`;
  const colour = getComputedStyle(probe).color;
  probe.remove();
  return colour;
};
const audio = $("#audio"), panel = $("#panel");
let S = null, tab = "ai", stopAt = null;

const needs = (kind, why) => `<p>This view needs ${why}. ${esc(S.title)} has: ${HAVE[kind].toLowerCase()}.</p>`;

function play(from, until) {
  if (!audio.getAttribute("src")) return;
  stopAt = until ?? null;
  audio.currentTime = from;
  audio.play();
}

/* ---------- library ---------- */
const sort = { by: "likes", down: true, text: "" };
const COLUMNS = [["title", "Song"], ["plays", "Plays"], ["likes", "Likes"], ["seconds", "Length"], ["bpm", "BPM"], ["key", "Key"], ["ai", "AI score"], ["noise", "Noise"]];

function libraryRows() {
  const words = sort.text.toLowerCase().split(/\s+/);
  const rows = I.songs.filter(s => words.every(w => `${s.title} ${s.key ?? ""}`.toLowerCase().includes(w)));
  const value = s => s[sort.by] ?? (sort.by === "title" || sort.by === "key" ? "" : -1);
  rows.sort((a, b) => (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0) * (sort.down ? -1 : 1));
  return rows.map(s => `<tr data-song="${s.id}" tabindex="0" aria-selected="${S.id === s.id}"><td>${esc(s.title)}</td><td>${s.plays ?? ""}</td><td>${s.likes ?? ""}</td>
    <td>${s.seconds ? clock(s.seconds) : ""}</td><td>${s.bpm ?? ""}</td><td>${esc(s.key ?? "")}</td><td>${s.ai ?? ""}</td><td>${s.noise ?? ""}</td></tr>`).join("");
}

function library() {
  return `<p>${I.songs.length} songs. Click one to load it: its player appears above and every tab shows it. Click a column name to sort. AI score and noise are Suno's listener, 1 to 10, lower is better; blank means not asked yet.</p>
    <input type="search" id="find" value="${esc(sort.text)}" placeholder="Filter by title or key" aria-label="Filter songs">
    <div class="scroll"><table><thead><tr>${COLUMNS.map(([k, name]) => `<th scope="col"><button type="button" data-sort="${k}">${name}</button></th>`).join("")}</tr></thead><tbody id="rows">${libraryRows()}</tbody></table></div>`;
}

/* ---------- profile ---------- */
function profile() {
  const groups = [...new Set(I.aspects.map(a => a[0]))];
  const known = I.aspects.filter(a => S.facts[a[1]]).length;
  return `<p>${known} of ${I.aspects.length} measurable aspects are filled in for this song. ${I.cannot.length} more parts of the theory cannot be measured from a recording; see the last tab.</p>` +
    groups.map(g => `<h2 class="group">${esc(g)}</h2><div class="scroll"><table><tbody>${I.aspects.filter(a => a[0] === g).map(([, name, need, meaning]) => {
      const value = S.facts[name];
      return `<tr><td style="width:210px"><b>${esc(name)}</b><br><small>${esc(meaning)}</small></td>` +
        (value ? `<td>${esc(value)}</td>` : `<td class="na">needs ${need === "audio" ? "the audio" : "word timings"}</td>`) + "</tr>";
    }).join("")}</tbody></table></div>`).join("");
}

/* ---------- AI check ---------- */
function ai() {
  const a = S.ai, f = S.facts;
  const flagged = (who, listener) => !listener ? "" : `<h3>${who}</h3><p>Score ${listener.ai_sounding}/10 AI, noise ${listener.noise}/10. ${esc(listener.verdict)}</p>
    <div class="scroll"><table><tbody>${listener.problems.map(p => `<tr data-go data-from="${p.time_s}" data-until="${p.time_s + 6}" tabindex="0"><td style="width:70px">${clock(p.time_s)}</td><td>${esc(p.what)}</td></tr>`).join("")}</tbody></table></div>`;
  const table = (title, rows) => `<h3>${title}</h3><div class="scroll"><table><thead><tr><th>Measure</th><th>This song</th><th>Human recordings</th><th>Result</th></tr></thead><tbody>${rows.map(r =>
    `<tr><td><b>${r.name}</b><br><small>${esc(r.meaning)} (${esc(r.unit)}); ${r.higher_is_worse ? "lower" : "higher"} is cleaner</small></td><td>${r.value}</td><td>${r.low} to ${r.high}</td><td>${r.worse ? "<b>noisier than all of them</b>" : "within or better"}</td></tr>`).join("")}</tbody></table></div>`;
  return `<h2>Does it sound too AI?</h2><p style="font-size:1.2rem"><b>${esc(f["Sounds too AI?"] ?? "Not judged for your own files; the noise measures are below.")}</b></p>
    ${a.measured ? `<h2>Measured noise</h2><p>The same measurements run on 6 human music recordings and 3 clips of human speech. The voice is a layer Suno separated, which adds some noise of its own, and the speech is spoken, not sung. Treat a flag as a place to listen, not a verdict.</p>${table("Whole song", a.measured.mix)}${a.measured.voice ? table("Voice", a.measured.voice) : ""}` : "<p>No audio downloaded for this song, so noise is not measured.</p>"}
    ${a.mix ? `<h2>What Suno's listener heard</h2><p>A model judging a model, and it was asked to look for problems. Click a row to hear the spot.${a.again ? ` Asked the same question twice about the whole song, it scored ${a.mix.ai_sounding}/10 and then ${a.again.ai_sounding}/10.` : ""}</p>${flagged("Whole song", a.mix)}${flagged("Voice alone", a.voice)}` : ""}
    <h2>Stock AI phrasing in the lyrics</h2>${a.stock.length ? `<ul>${a.stock.map(x => `<li>${esc(x.text)} <small>(${esc(x.hits.join(", "))})</small></li>`).join("")}</ul>` : "<p>None of the listed words, phrases or sentence shapes.</p>"}`;
}

/* ---------- lines ---------- */
function marked(line) {
  if (!line.words.length) return esc(line.text);
  return line.words.map(w => {
    const word = w.stress ? `<b>${esc(w.w)}</b>` : esc(w.w);
    return w.focus ? `<mark>${word}</mark>` : word;
  }).join(" ");
}

/* One row per line: the beats it covers, with each word where it is sung. */
function strip(line) {
  if (!line.words.length) return "";
  const before = S.beats.filter(b => b[0] <= line.start), after = S.beats.filter(b => b[0] > line.start && b[0] < line.end + 0.6);
  const shown = [...before.slice(-2), ...after];
  if (shown.length < 2) return "";
  const from = shown[0][0], to = Math.max(line.end + 0.3, shown.at(-1)[0]);
  const at = t => `${(100 * (t - from)) / (to - from)}%`;
  return `<div class="strip">${shown.map(([t, p]) => `<i class="${p === 1 ? "one" : ""}" style="left:${at(t)}"><span>${p}</span></i>`).join("")}${line.words.map((w, i) =>
    `<b class="${w.focus ? "focus" : w.stress ? "stress" : ""}" style="left:${at(w.s)};top:${(i % 2) * 15}px">${esc(w.w)}</b>`).join("")}</div>`;
}

function lines() {
  let out = `<p><b>Underlined</b> words carry a stress. <mark>Highlighted</mark> words are where the focus falls: stress, strong beat, length${S.kind === "audio" ? ", volume and pitch" : ""}. In the stress pattern <code>/</code> is strong and <code>x</code> is weak.${S.beats ? " The strip shows beats; the thick line is beat 1 of a bar." : ""}</p>`;
  let section = null;
  S.lines.forEach((l, i) => {
    if (l.section !== section) { section = l.section; out += `<h3>${esc(section)}</h3>`; }
    const nums = [];
    if (l.direction) nums.push("a direction, not counted");
    else {
      if (l.seconds !== undefined) nums.push(`${clock(l.start)}`, `${l.seconds} s`, `${l.beats} beats`, `${l.bars} bars`, `starts on beat ${l.starts_on}${l.pickup ? " (pickup)" : ""}`, `rest before ${l.rest} beats`);
      nums.push(`${l.syllables} syllables`);
      if (l.per_beat !== undefined) nums.push(`${l.per_beat} per beat`, `${l.per_second} per second`, `${l.on_beat}% of stresses on a beat`);
      nums.push(`<code>${l.stress}</code>`, l.foot);
      if (l.rhyme) nums.push(`rhyme ${l.rhyme}${l.rhyme_kind ? ` (${l.rhyme_kind})` : ""}`);
      if (l.contour) nums.push(`melody ${l.contour}`);
      if (l.internal.length) nums.push(`internal rhyme ${esc(l.internal.join(", "))}`);
      if (l.alliteration.length) nums.push(`alliteration ${esc(l.alliteration.join(", "))}`);
    }
    out += `<div class="line" data-line="${i}" tabindex="0"><div class="text">${marked(l)}</div><div class="nums">${nums.join(" · ")}</div>${S.beats ? strip(l) : ""}</div>`;
  });
  return out;
}

/* ---------- bars ---------- */
function bars() {
  if (!S.bars) return needs(S.kind, "the audio");
  const rows = S.bars.map(b => {
    const c = b.chord;
    return `<tr data-from="${b.start}" data-until="${b.end}" data-go tabindex="0"><td>${b.n}<br><small>${clock(b.start)}</small></td><td>${esc(b.section)}</td>
      <td>${c ? `<b>${esc(c.name)}</b> ${esc(c.roman)}<br><small>${esc(c.function)}${c.move ? `, ${esc(c.move)}` : ""}</small>` : "no bass note"}</td>
      <td>${b.mark}<br><small>${b.db} dB</small></td><td><small>${esc(b.layers.join(", ").replaceAll("_", " "))}</small></td>
      <td>${esc(b.words)}<br><small>${esc(b.notes)}</small></td></tr>`;
  }).join("");
  return `<p>A lead sheet: one row per bar. Click a row to hear it. Chord roots follow the bass and the colour (major, minor, seventh, or <b>5</b> when no third is heard) is an estimate. <a href="${S.midi}" download>Download the melody and chords as MIDI</a>.</p>
    <div class="scroll"><table><thead><tr><th>Bar</th><th>Section</th><th>Chord</th><th>Loudness</th><th>Layers</th><th>Words and sung notes</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

/* ---------- zoom: one bar at a time, compared like speedrun splits ---------- */
let zoomBar = 0, metric = "hits";
const METRICS = {
  hits: ["Notes struck", b => Object.values(b.steps).join("").replace(/\./g, "").length],
  syncopation: ["Off-beat share (%)", b => {
    let all = 0, off = 0;
    for (const row of Object.values(b.steps)) [...row].forEach((c, i) => { if (c !== ".") { all++; if (i % 4) off++; } });
    return all ? Math.round((100 * off) / all) : 0;
  }],
  loudness: ["Loudness (dB)", b => b.db],
  brightness: ["Brightness (Hz)", b => b.brightness],
  layers: ["Layers playing", b => b.layers.length],
  words: ["Words sung", b => (b.words ? b.words.split(" ").length : 0)],
  width: ["Stereo width", b => b.width],
};

/* Bars sharing a pattern for one instrument get the same letter: A is its most used groove. */
function grooves(name) {
  const seen = {};
  for (const b of S.bars) if (b.steps[name]) { const key = b.steps[name].replace(/o/g, "x"); seen[key] = (seen[key] || 0) + 1; }
  const order = Object.keys(seen).sort((a, b) => seen[b] - seen[a]);
  return { count: order.length, label: row => { const i = order.indexOf(row.replace(/o/g, "x")); return seen[order[i]] > 1 ? `${String.fromCharCode(65 + Math.min(i, 25))} ×${seen[order[i]]}` : "once"; } };
}

function zoom() {
  if (!S.bars) return needs(S.kind, "the audio");
  zoomBar = Math.min(zoomBar, S.bars.length - 1);
  return `<p>Each block is one bar, taller and brighter means more of the chosen measure. Click a block to open it. Arrow keys step through bars.</p>
    <div class="controls"><label>Measure <select id="metric">${Object.entries(METRICS).map(([k, [n]]) => `<option value="${k}" ${k === metric ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
    <div id="splits"></div><div id="bar"></div>`;
}

function drawSplits() {
  const values = S.bars.map(METRICS[metric][1]), low = Math.min(...values), high = Math.max(...values);
  let section = "";
  $("#splits").innerHTML = S.bars.map((b, i) => {
    const h = 8 + (52 * (values[i] - low)) / (high - low || 1), start = b.section !== section;
    section = b.section;
    return `<button type="button" data-bar="${i}" class="${i === zoomBar ? "on" : ""} ${start ? "first" : ""}" title="Bar ${b.n}, ${esc(b.section)}: ${values[i]}"><i style="height:${h}px"></i></button>`;
  }).join("");
}

function drawBar() {
  const b = S.bars[zoomBar], mates = S.bars.filter(x => x.section === b.section);
  const names = [...new Set(["kick", "snare", "hats", "bass", ...Object.keys(b.steps)])].filter(n => b.steps[n]);
  const size = names.length ? b.steps[names[0]].length : 16;
  const cells = row => [...row].map((c, i) => `<td class="${c === "x" ? "hit" : c === "o" ? "soft" : ""} ${i % 4 ? "" : "beat"}"></td>`).join("");
  const split = ([name, get]) => {
    const value = get(b), mean = mates.reduce((t, x) => t + get(x), 0) / mates.length, song = S.bars.reduce((t, x) => t + get(x), 0) / S.bars.length;
    const delta = v => `${value - v >= 0 ? "+" : "−"}${Math.abs(value - v).toFixed(name === "Stereo width" ? 2 : 1)}`;
    return `<tr><td>${name}</td><td>${value}</td><td>${delta(mean)}</td><td>${delta(song)}</td></tr>`;
  };
  $("#bar").innerHTML = `<h2>Bar ${b.n} of ${S.bars.length}, ${esc(b.section)}, ${clock(b.start)}${b.chord ? `, chord ${esc(b.chord.name)}` : ""}</h2>
    <button type="button" data-go data-from="${b.start}" data-until="${b.end}">Play this bar</button>
    <p>${esc(b.words) || "No words in this bar."} <small>${esc(b.notes)}</small></p>
    <div class="scroll"><table class="steps"><thead><tr><th>Layer</th>${Array.from({ length: size }, (_, i) => `<th>${i % 4 ? ["", "e", "&amp;", "a"][i % 4] : i / 4 + 1}</th>`).join("")}<th>Groove</th></tr></thead>
    <tbody>${names.map(n => `<tr><th>${esc(n.replaceAll("_", " "))}</th>${cells(b.steps[n])}<td>${grooves(n).label(b.steps[n])}</td></tr>`).join("")}</tbody></table></div>
    <p><small>Columns are sixteenth notes: count "1 e &amp; a". Solid is a strong hit, faint a soft one. Kick, snare and hats are told apart by pitch range, so treat them as close guesses.</small></p>
    <h3>Splits</h3><div class="scroll"><table><thead><tr><th>Measure</th><th>This bar</th><th>Against its section</th><th>Against the song</th></tr></thead><tbody>${Object.values(METRICS).map(split).join("")}</tbody></table></div>
    <h3>How many different grooves</h3><p>${["kick", "snare", "hats", "bass"].map(n => `${n}: ${grooves(n).count} patterns`).join(" · ")}. Few patterns feel steady; many feel busy or unsettled.</p>`;
}

function openBar(i) {
  zoomBar = Math.max(0, Math.min(S.bars.length - 1, i));
  drawSplits();
  drawBar();
}

/* ---------- melody ---------- */
const SCALE = 60, ROW = 8;
function melody() {
  if (!S.notes) return needs(S.kind, "the audio");
  return `<p>The sung notes as a piano roll. Higher is higher pitch, longer is longer. Chord names sit above each bar. Click to play from a point. Talk-sung and chopped voices give scattered dots.</p><div id="roll"><canvas></canvas></div>`;
}

function drawRoll() {
  const canvas = $("#roll canvas");
  if (!canvas) return;
  const pitches = S.notes.map(n => n[2]).sort((a, b) => a - b);
  const low = pitches[Math.floor(pitches.length * 0.01)] - 2, high = pitches[Math.floor(pitches.length * 0.99)] + 2;
  const width = Math.min(30000, Math.ceil(S.duration * SCALE)), height = (high - low + 1) * ROW + 44, ratio = width / S.duration;
  canvas.width = width; canvas.height = height; canvas.style.width = `${width}px`;
  const g = canvas.getContext("2d");
  const y = m => 22 + (high - m) * ROW;
  const ink = css("--ink"), dim = css("--dim"), line = css("--line"), voice = css("--verse"), accent = css("--chorus");
  g.font = '12px "Segoe UI", sans-serif';
  for (let m = low; m <= high; m++) if (m % 12 === 0) { g.fillStyle = line; g.fillRect(0, y(m) + ROW / 2, width, 1); g.fillStyle = dim; g.fillText(`C${m / 12 - 1}`, 2, y(m)); }
  for (const bar of S.bars) {
    g.fillStyle = line; g.fillRect(bar.start * ratio, 0, 1, height);
    if (bar.chord) { g.fillStyle = ink; g.fillText(bar.chord.name, bar.start * ratio + 3, 12); }
  }
  g.fillStyle = voice;
  for (const [a, b, m] of S.notes) if (m >= low && m <= high) g.fillRect(a * ratio, y(m), Math.max(2, (b - a) * ratio), ROW - 1);
  let row = 0;
  for (const l of S.lines) for (const w of l.words) { g.fillStyle = w.focus ? accent : dim; g.fillText(w.w, w.s * ratio, height - 4 - (row++ % 2) * 13); }
  const box = $("#roll");
  canvas.onclick = e => play(e.offsetX / ratio);
  audio.ontimeupdate = () => {
    if (stopAt !== null && audio.currentTime >= stopAt) { audio.pause(); stopAt = null; }
    if (tab === "melody" && !audio.paused) box.scrollLeft = audio.currentTime * ratio - box.clientWidth / 3;
  };
}

/* ---------- sound ---------- */
const CURVES = [["loudness", "Loudness (dB)"], ["brightness", "Brightness (Hz)"], ["width", "Stereo width"], ["layers", "Layers playing"]];
function sound() {
  if (!S.curves) return needs(S.kind, "the audio");
  const sections = S.sectionStats.map(s => `<tr><td>${esc(s.name)}</td><td>${s.mark} (${s.db} dB)</td><td>${s.brightness} Hz</td><td>${s.width}</td><td>${s.layers}</td><td>${esc(s.cadence)}</td></tr>`).join("");
  const tones = Object.entries(S.tones).map(([n, t]) => `<tr><td>${esc(n.replaceAll("_", " "))}</td><td>${t.brightness} Hz</td><td>${t.low} / ${t.mid} / ${t.high}%</td><td>${t.noisiness}</td><td>${t.attack_ms ?? ""} ms</td></tr>`).join("");
  return `<p>Each curve has one point per bar, start to end.</p>${CURVES.map(([k, name]) => `<h3>${name}</h3><canvas class="curve" data-curve="${k}" role="img" aria-label="${name} per bar"></canvas>`).join("")}
    <h2>By section</h2><div class="scroll"><table><thead><tr><th>Section</th><th>Dynamic</th><th>Brightness</th><th>Width</th><th>Layers</th><th>Ending</th></tr></thead><tbody>${sections}</tbody></table></div>
    <h2>Tone of each layer</h2><div class="scroll"><table><thead><tr><th>Layer</th><th>Brightness</th><th>Low / middle / high</th><th>Noisiness</th><th>Attack</th></tr></thead><tbody>${tones}</tbody></table></div>`;
}

function drawCurves() {
  $$("canvas[data-curve]").forEach(c => {
    const values = S.curves[c.dataset.curve], d = devicePixelRatio || 1, r = c.getBoundingClientRect();
    c.width = r.width * d; c.height = r.height * d;
    const g = c.getContext("2d");
    g.setTransform(d, 0, 0, d, 0, 0);
    const low = Math.min(...values), high = Math.max(...values), step = r.width / values.length;
    g.fillStyle = css("--link");
    values.forEach((v, i) => { const h = 4 + ((v - low) / (high - low || 1)) * (r.height - 20); g.fillRect(i * step, r.height - h, Math.max(1, step - 1), h); });
    g.fillStyle = css("--ink");
    g.font = '12px "Segoe UI", sans-serif';
    g.fillText(`${low} to ${high}`, 6, 12);
  });
}

/* ---------- compare and limits ---------- */
function compare() {
  const picked = I.songs.filter(s => !s.library || s.id === S.id);
  const head = picked.map(s => `<th scope="col">${esc(s.title)}</th>`).join("");
  const rows = I.aspects.map(([, name, need]) => `<tr><td>${esc(name)}</td>${picked.map(s => {
    const v = I.facts[s.id][name];
    return v ? `<td>${esc(v.length > 140 ? `${v.slice(0, 140)}…` : v)}</td>` : `<td class="na">${RANK[s.kind] < RANK[need] ? `needs ${need === "audio" ? "audio" : "timings"}` : ""}</td>`;
  }).join("")}</tr>`).join("");
  return `<p>Every aspect side by side: our songs, the downloaded ones, and whichever library song is loaded. Scroll sideways.</p><div id="compare" class="scroll"><table><thead><tr><th>Aspect</th>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

const limits = () => `<p>The article also covers things no analysis of one recording can produce. They are listed so nothing is silently missing.</p>
  <div class="scroll"><table><thead><tr><th>Part of the theory</th><th>Why it is not measured</th></tr></thead><tbody>${I.cannot.map(([, n, why]) => `<tr><td><b>${esc(n)}</b></td><td>${esc(why)}</td></tr>`).join("")}</tbody></table></div>
  <h2>How far to trust the rest</h2><p>Words, stresses and rhymes come from a pronouncing dictionary; chat slang is guessed from spelling. Word times come from Suno's alignment, and syllables inside a word are spaced evenly. Beats come from Suno's analysis. Key, chords, melody and tone are computed on this PC from the audio and its separated layers, which is an estimate, not a score.</p>`;

/* ---------- shell ---------- */
const TABS = { library: ["Library", library], ai: ["AI check", ai], profile: ["Profile", profile], lines: ["Lines", lines], bars: ["Bars", bars], zoom: ["Bar zoom", zoom], melody: ["Melody", melody], sound: ["Sound", sound], compare: ["Compare songs", compare], limits: ["Not measurable", limits] };

function open(name) {
  tab = name;
  $$("#tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  panel.innerHTML = TABS[name][1]();
  if (name === "melody") drawRoll();
  if (name === "sound") drawCurves();
  if (name === "zoom" && S.bars) openBar(zoomBar);
}

function load(id) {
  const script = document.createElement("script");
  script.src = `data/${id}.js`;
  script.onload = () => {
    script.remove();
    S = window.SONG;
    audio.pause();
    if (S.src) audio.src = `../${S.src}`; else audio.removeAttribute("src");
    audio.hidden = !S.src;
    /* Songs without a local file play in Suno's own player; it cannot be driven from the tables. */
    const embed = !S.src && S.url;
    $("#embed").hidden = !embed;
    $("#embed").innerHTML = embed ? `<iframe src="${esc(S.url.replace("/song/", "/embed/"))}" title="Suno player for ${esc(S.title)}" allow="autoplay; encrypted-media"></iframe>` : "";
    $("#song").value = S.id;
    $("#have").innerHTML = `${HAVE[S.kind]}.${S.url ? ` <a href="${esc(S.url)}" target="_blank" rel="noopener">On Suno</a>` : ""}`;
    open(tab);
  };
  script.onerror = () => { panel.textContent = `No data for ${id}. Run songs/analyze.py.`; };
  document.body.appendChild(script);
}

$("#tabs").innerHTML = Object.entries(TABS).map(([k, [label]]) => `<button type="button" role="tab" data-tab="${k}">${label}</button>`).join("");
$("#song").innerHTML = [["Our songs and downloads", false], ["Public library", true]].map(([label, lib]) =>
  `<optgroup label="${label}">${I.songs.filter(s => Boolean(s.library) === lib).map(s => `<option value="${s.id}">${esc(s.title)}</option>`).join("")}</optgroup>`).join("");
document.addEventListener("input", e => {
  if (e.target.id !== "find") return;
  sort.text = e.target.value;
  $("#rows").innerHTML = libraryRows();
});
$("#song").addEventListener("change", e => load(e.target.value));
document.addEventListener("click", e => {
  const el = e.target.closest("[data-tab],[data-go],[data-line],[data-song],[data-sort],[data-bar]");
  if (!el) return;
  if (el.dataset.bar !== undefined) return openBar(Number(el.dataset.bar));
  if (el.dataset.tab) return open(el.dataset.tab);
  if (el.dataset.song) return load(el.dataset.song);
  if (el.dataset.sort) {
    sort.down = sort.by === el.dataset.sort ? !sort.down : true;
    sort.by = el.dataset.sort;
    $("#rows").innerHTML = libraryRows();
    return;
  }
  if (el.dataset.line !== undefined) {
    const l = S.lines[el.dataset.line];
    $$(".line").forEach(x => x.classList.toggle("on", x === el));
    if (l.start !== undefined) play(l.start, l.end + 0.2);
    return;
  }
  play(Number(el.dataset.from), Number(el.dataset.until));
});
document.addEventListener("change", e => { if (e.target.id === "metric") { metric = e.target.value; drawSplits(); } });
document.addEventListener("keydown", e => {
  if (tab === "zoom" && S.bars && (e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest("select, input")) {
    e.preventDefault();
    return openBar(zoomBar + (e.key === "ArrowRight" ? 1 : -1));
  }
  const el = e.target.closest("[data-line],[data-go],[data-song]");
  if (el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); el.click(); }
});
audio.addEventListener("timeupdate", () => { if (stopAt !== null && audio.currentTime >= stopAt) { audio.pause(); stopAt = null; } });
addEventListener("resize", () => { if (tab === "sound") drawCurves(); });
load(I.songs[0].id);
