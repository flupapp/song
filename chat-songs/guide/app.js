"use strict";
const S = window.SONG;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = v => String(v).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const clock = t => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
const pct = t => `${(100 * t) / S.duration}%`;
/* Canvas cannot parse light-dark(), so let an element resolve the theme colour first. */
const css = name => {
  const probe = document.body.appendChild(document.createElement("i"));
  probe.style.color = `var(${name})`;
  const colour = getComputedStyle(probe).color;
  probe.remove();
  return colour;
};
const audio = $("#audio"), stage = $("#stage"), wave = $("#wave"), overlay = $("#overlay"), panel = $("#panel");
const RHYME = { A: "--verse", B: "--chorus", C: "--bridge", D: "--pre" };
const NAMES = { full: "full mix", backing_vocals: "backing vocals", fx: "effects" };
const trackName = k => NAMES[k] || k;
const downbeats = S.beats.filter(b => b[1] === 1).map(b => b[0]);
const section = id => S.sections.find(s => s.id === id);

let track = "full", tab = "structure", stopAt = null, extendAt = 135.2, picked = 0, command = 0;

/* ---------- drawing ---------- */
function fit(canvas) {
  const r = canvas.getBoundingClientRect(), d = devicePixelRatio || 1;
  canvas.width = Math.max(1, r.width * d);
  canvas.height = Math.max(1, r.height * d);
  const g = canvas.getContext("2d");
  g.setTransform(d, 0, 0, d, 0, 0);
  return [g, r.width, r.height];
}

/* Draw peaks of one track between from and to (seconds) into a horizontal band. */
function drawPeaks(g, peaks, from, to, width, mid, half, colour) {
  g.fillStyle = colour;
  const per = ((to - from) * 100) / width;
  for (let x = 0; x < width; x++) {
    const a = Math.floor(from * 100 + x * per), b = Math.max(a + 1, Math.floor(from * 100 + (x + 1) * per));
    let v = 0;
    for (let i = Math.max(0, a); i < b && i < peaks.length; i++) v = Math.max(v, peaks[i]);
    const h = Math.max(0.5, (v / 70) * half);
    g.fillRect(x, mid - Math.min(h, half), 1, Math.min(h, half) * 2);
  }
}

function drawMain() {
  const [g, w, h] = fit(wave);
  drawPeaks(g, S.tracks[track].peaks, 0, S.duration, w, h / 2, h / 2 - 8, css("--dim"));
}

const box = (start, end, colour, label = "", cls = "", title = "") =>
  `<div class="box ${cls}" style="left:${pct(start)};width:${pct(end - start)};--c:var(${colour})" title="${esc(title || label)}">${esc(label)}</div>`;

const sectionBoxes = () => S.sections.map(s => box(s.start, s.end, `--${s.type}`, s.name)).join("");

/* ---------- playback ---------- */
function seek(t, play = false, until = null) {
  audio.currentTime = Math.max(0, Math.min(S.duration - 0.05, t));
  stopAt = until;
  if (play) audio.play();
  tick();
}

function listenTo(name) {
  if (name === track) return;
  const t = audio.currentTime, playing = !audio.paused;
  track = name;
  audio.src = S.tracks[name].src;
  audio.addEventListener("loadedmetadata", () => { audio.currentTime = t; if (playing) audio.play(); }, { once: true });
  $("#hearing").textContent = trackName(name);
  $("#full").hidden = name === "full";
  $$("[data-track]").forEach(b => b.setAttribute("aria-pressed", b.dataset.track === name));
  drawMain();
}

function tick() {
  const t = audio.currentTime;
  if (stopAt !== null && t >= stopAt) { audio.pause(); stopAt = null; }
  $("#head").style.left = pct(t);
  $("#clock").textContent = `${clock(t)} / ${clock(S.duration)}`;
  const s = S.sections.find(x => t >= x.start && t < x.end);
  const i = S.lines.findIndex(l => !l.direction && t >= l.start && t < l.end);
  const bar = downbeats.filter(d => d <= t).length;
  const beat = S.beats.filter(b => b[0] <= t).at(-1);
  $("#now").textContent = `${s ? s.name : ""}${bar ? `, bar ${bar} beat ${beat[1]}` : ""}${i >= 0 ? `: ${S.lines[i].text}` : ""}`;
  $$(".lyric").forEach(el => el.classList.toggle("on", Number(el.dataset.line) === i));
  if (tab === "theory") drawZoom();
}

function loop() {
  tick();
  if (!audio.paused) requestAnimationFrame(loop);
}

/* ---------- tab: structure ---------- */
function energy(s) {
  const p = S.tracks.full.peaks.slice(Math.floor(s.start * 100), Math.floor(s.end * 100));
  return p.reduce((a, b) => a + b, 0) / p.length;
}

const level = (name, s) => {
  const p = S.tracks[name].peaks.slice(Math.floor(s.start * 100), Math.floor(s.end * 100));
  return p.reduce((a, b) => a + b, 0) / p.length;
};

function structure() {
  const loudest = Math.max(...S.sections.map(energy));
  /* A layer counts as playing when it is audible and near its own usual strength. */
  const peak = Object.fromEntries(Object.keys(S.tracks).map(k => [k, Math.max(...S.sections.map(s => level(k, s)))]));
  const rows = S.sections.map(s => {
    const playing = Object.keys(S.tracks).filter(k => k !== "full" && level(k, s) >= Math.max(2, 0.3 * peak[k])).map(trackName);
    const bars = Math.round(((s.end - s.start) * S.bpm) / 240);
    const e = Math.round((10 * energy(s)) / loudest);
    return `<tr data-go="${s.start}" data-until="${s.end}" tabindex="0">
      <td><span class="chip" style="--c:var(--${s.type})">${esc(s.name)}</span><br>${clock(s.start)} to ${clock(s.end)}, about ${bars} bars</td>
      <td>${esc(s.job)}</td><td>${esc(playing.join(", "))}</td>
      <td aria-label="loudness ${e} of 10"><div style="width:${e * 8}px;height:10px;background:var(--${s.type})"></div>${e}/10</td></tr>`;
  }).join("");
  const moments = S.moments.map((m, i) =>
    `<tr data-go="${m.t}" tabindex="0"><td><b>${i + 1}</b></td><td>${clock(m.t)}</td><td><b>${esc(m.label)}</b></td><td>${esc(m.explain)}</td></tr>`).join("");
  return `<h2>The shape of the song</h2>
    <p>Each coloured box on the wave is a section. Click a row to hear just that part. Loudness and instruments are measured from the audio.</p>
    <div class="scroll"><table><thead><tr><th>Section</th><th>What it does</th><th>Layers playing</th><th>Loudness</th></tr></thead><tbody>${rows}</tbody></table></div>
    <h2>Moments to hear</h2><p>The numbered circles on the wave.</p>
    <div class="scroll"><table><tbody>${moments}</tbody></table></div>`;
}

/* ---------- tab: layers ---------- */
function layers() {
  const lanes = Object.entries(S.tracks).map(([name, t]) => {
    const top = Math.max(...t.peaks);
    const mean = t.peaks.reduce((a, b) => a + b, 0) / t.peaks.length;
    const note = mean < 0.6 ? "<small>almost silent</small>" : "";
    return `<button type="button" data-track="${name}" aria-pressed="${name === track}" title="Play only this layer">${esc(trackName(name))}${note}</button>
      <canvas data-lane="${name}" role="img" aria-label="${esc(trackName(name))} waveform, loudest ${top} of 100"></canvas>`;
  }).join("");
  return `<h2>The song pulled apart</h2>
    <p>Suno split the song into 12 layers, called stems. Press a name to hear only that layer from the current spot. A flat lane means the instrument is not in the song.</p>
    <p>The split is a model's guess, so a sound can land in the wrong lane.</p>
    <div class="lanes">${lanes}</div>`;
}

function drawLanes() {
  $$("canvas[data-lane]").forEach(c => {
    const [g, w, h] = fit(c);
    drawPeaks(g, S.tracks[c.dataset.lane].peaks, 0, S.duration, w, h / 2, h / 2 - 1, css("--link"));
  });
}

/* ---------- tab: songwriting ---------- */
function writing() {
  let out = "", current = null;
  S.lines.forEach((l, i) => {
    const s = S.sections.find(x => l.start >= x.start - 0.2 && l.start < x.end - 0.2);
    if (s && s !== current) {
      current = s;
      out += `<h3 class="chip" style="--c:var(--${s.type})">${esc(s.name)}</h3>`;
    }
    const [letter, kind, word] = l.rhyme || [];
    let text = esc(l.text);
    if (word) {
      const at = text.toLowerCase().lastIndexOf(word.toLowerCase());
      if (at >= 0) text = `${text.slice(0, at)}<em>${text.slice(at, at + word.length)}</em>${text.slice(at + word.length)}`;
    }
    const length = l.end - l.start;
    out += `<div class="lyric" data-line="${i}" data-go="${l.start}" data-until="${l.end}" tabindex="0" style="--c:var(${RHYME[letter] || "--line"})">
      <time>${clock(l.start)}</time><span class="letter">${letter || ""}</span>
      <span class="${l.direction ? "dir" : ""}">${text}</span>
      <span class="n" title="syllables">${l.direction ? "direction" : `${l.syllables} syl`}</span>
      <span class="n" title="syllables per second">${l.direction || !length ? "" : `${(l.syllables / length).toFixed(1)}/s`}</span></div>`;
  });
  return `<h2>Lyrics, rhyme and line length</h2>
    <p>The letter is the rhyme group inside that section, so AABB means two rhyming pairs. The underlined word is the rhyme. <b>syl</b> is the syllable count and <b>/s</b> is how fast the line is sung. Click a line to hear it.</p>
    <p>Lines in brackets are directions to Suno. Brackets can be sung out loud, so square section tags are safer.</p>${out}`;
}

const writingBoxes = () => sectionBoxes() + S.lines.map((l, i) => l.direction || !l.rhyme ? "" :
  box(l.start, l.end, RHYME[l.rhyme[0]], l.rhyme[0], `thin ${i % 2 ? "row1" : ""}`, l.text)).join("");

/* ---------- tab: music theory ---------- */
function theory() {
  const chords = [["Cm", "i", "home, minor"], ["A♭", "VI", "warm lift"], ["E♭", "III", "bright"], ["B♭", "VII", "pulls back home"]];
  return `<h2>Under the hood</h2>
    <p><b>Tempo</b> ${S.bpm} beats per minute. <b>Time signature</b> 4/4: four beats to a bar. <b>Key</b> ${esc(S.key)}: the song's home note is C and it has a darker, minor colour.</p>
    <h3>Four bars under the playhead</h3>
    <p>Press play and watch. Tall vertical lines start a bar, faint ones are beats 2, 3 and 4. A kick on every beat is called four-on-the-floor. Words sit where they are sung, so you can see which land on a beat and which land between.</p>
    <canvas id="zoom" role="img" aria-label="Drums, bass and vocals around the playhead with beat lines and words"></canvas>
    <h3>Chord loop</h3>
    <p>A chord is several notes at once. The roman numeral is its step in the key. Suno's listener heard this one loop all the way through; treat it as an estimate by ear.</p>
    <div class="chords">${chords.map(([c, n, feel]) => `<div><b>${c}</b><span>${n}, ${feel}</span></div>`).join("")}</div>
    <h3>Blocks Suno's analysis found</h3>
    <p>Suno labels stretches that sound alike with the same letter. The letters on the wave come from that, not from the lyrics, so they do not always line up with verse and chorus.</p>`;
}

function theoryBoxes() {
  const shades = { A: "--verse", B: "--chorus", C: "--solo", D: "--intro" };
  return S.blocks.map(b => box(b.start_s, b.end_s, shades[b.label] || "--intro", b.label, "low", `Block ${b.label}`)).join("") +
    downbeats.map(d => `<div class="tick" style="left:${pct(d)}"></div>`).join("");
}

function drawZoom() {
  const c = $("#zoom");
  if (!c) return;
  const [g, w, h] = fit(c);
  const t = audio.currentTime;
  let first = 0;
  while (first + 1 < downbeats.length && downbeats[first + 1] <= t) first++;
  first -= first % 4;
  const from = downbeats[first], to = downbeats[first + 4] ?? Math.min(S.duration, from + 240 / S.bpm * 4);
  const x = s => ((s - from) / (to - from)) * w;
  const ink = css("--ink"), dim = css("--dim"), line = css("--line");
  g.font = '12px "Segoe UI", sans-serif';
  for (const [time, pos] of S.beats) {
    if (time < from - 0.01 || time > to) continue;
    g.fillStyle = pos === 1 ? ink : line;
    g.fillRect(x(time), 16, pos === 1 ? 2 : 1, h - 16);
    g.fillStyle = dim;
    g.fillText(pos, x(time) + 3, 12);
  }
  [["drums", "--chorus"], ["bass", "--bridge"], ["vocals", "--verse"]].forEach(([name, colour], i) => {
    const mid = 46 + i * 52;
    drawPeaks(g, S.tracks[name].peaks, from, to, w, mid, 24, css(colour));
    g.fillStyle = ink;
    g.fillText(name, 6, mid - 18);
  });
  let row = 0;
  for (const [a, b, word] of S.words) {
    if (b < from || a > to) continue;
    g.fillStyle = t >= a && t < b ? css("--chorus") : ink;
    g.fillText(word, x(a), 188 + (row++ % 3) * 15);
  }
  g.fillStyle = css("--pre");
  g.fillRect(x(t), 0, 2, h);
}

/* ---------- tab: recipe ---------- */
function recipeRows() {
  const c = S.recipe.controls;
  const control = (key, what, value) => ({ key: `controls.${key}`, value, what, track: "full", sections: [] });
  return [
    ...S.style.map(p => ({ key: "style", value: p.text, what: p.controls, heard: p.heard, track: p.track, sections: p.sections })),
    ...S.sections.filter(s => s.type !== "solo").map(s => ({ key: "lyrics", value: `[${s.name === "Chorus again" ? "Chorus" : s.name}]`, what: "A square-bracket tag tells Suno where a section starts and what kind it is.", track: "full", sections: [s.id] })),
    { key: "model", value: S.recipe.model, what: "Which engine sings it. This song used a custom model; training your own is on hold.", track: "full", sections: [] },
    { key: "cover_audio_id", value: S.recipe.cover_audio_id, what: "This song is a cover: Suno started from an earlier song and kept its musical ideas.", track: "full", sections: [] },
    control("audio_influence", "For covers: how close to stay to the source song. 0 is loose, 1 is near-identical.", c.audio_influence),
    control("style_influence", "How strictly the style text is followed. 0 to 1.", c.style_influence),
    control("variety", "How much Suno rewrites your style text before making the song. 0 keeps it as written, 4 is a big departure. Our chat songs use 0.", c.variety),
    control("weirdness", "How far from the expected the result may drift. 0 is safe, 1 is experimental.", c.weirdness),
  ];
}

function recipe() {
  const rows = recipeRows().map((r, i) =>
    `<tr data-pick="${i}" tabindex="0" aria-selected="${i === picked}"><td><code>${esc(r.key)}</code></td><td>${esc(r.value)}</td></tr>`).join("");
  return `<h2>The settings that forged it</h2>
    <p>A song request is a list of <code>key: value</code> pairs. These are this song's real ones. Pick a row to see what it controls, where it shows on the wave, and to switch to the matching layer.</p>
    <div class="pair"><div class="scroll"><table><thead><tr><th>Key</th><th>Value</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="card" id="detail"></div></div>`;
}

function recipeDetail() {
  const r = recipeRows()[picked];
  $("#detail").innerHTML = `<h3><code>${esc(r.key)}</code></h3><p><b>${esc(r.value)}</b></p><p>${esc(r.what)}</p>` +
    (r.heard ? `<p><b>In the result:</b> ${esc(r.heard)}</p>` : "") +
    (r.sections.length ? `<p>Highlighted on the wave: ${r.sections.map(id => esc(section(id).name)).join(", ")}.</p>` : "<p>Applies to the whole song.</p>");
}

function recipeBoxes() {
  const r = recipeRows()[picked];
  const ids = r.sections.length ? r.sections : S.sections.map(s => s.id);
  return ids.map(id => box(section(id).start, section(id).end, "--chorus", r.sections.length ? section(id).name : "")).join("");
}

/* ---------- tab: commands ---------- */
const COMMANDS = [
  { name: "audio-create", cost: "10 credits for two takes", does: "Makes the whole song from your lyrics, style and settings. Everything on the wave is new.", area: () => box(0, S.duration, "--chorus", "new audio") },
  { name: "audio-covers-create", cost: "spends credits", does: "Keeps the musical idea and sings it in a new style. The whole wave changes; pass the lyrics again or it comes out instrumental. This song was made this way.", area: () => box(0, S.duration, "--solo", "same song, new sound") },
  { name: "audio-extensions-create, then audio-full-song", cost: "extending spends credits, joining is free", does: "Click the wave to choose where to continue from. Everything before stays, everything after is written fresh, and full-song joins the two.", area: () => box(0, extendAt, "--bridge", "kept") + box(extendAt, S.duration, "--chorus", `new from ${clock(extendAt)}`) },
  { name: "audio-create with reference_audio_ids", cost: "on hold", does: "Rewrites one stretch, such as a single line of the chorus, and leaves the rest. Parked until you want small edits.", area: () => box(S.lines[15].start, S.lines[15].end, "--pre", "redone") },
  { name: "audio-stems-create", cost: "10 credits for 2 layers, 50 for 12", does: "Splits the song into layers. See the Layers tab; that is its output.", area: () => box(0, S.duration, "--verse", "split into layers") },
  { name: "audio-lyrics-alignment", cost: "free", does: "Returns the start and end of every word. The ticks are words. It times words well but does not tell you when one is sung wrong.", area: () => S.words.map(w => `<div class="tick" style="left:${pct(w[0])};background:var(--verse);height:26px"></div>`).join("") },
  { name: "audio-analysis", cost: "free", does: "Returns tempo, key, every beat and blocks of similar material. The ticks are bar starts.", area: () => theoryBoxes() },
  { name: "audio-listen, then audio-listen-wait", cost: "free", does: "Ask a question and Suno's listener answers in words: rushed lines, ending, instruments. It changes nothing, and its timestamps can be off by several seconds.", area: () => box(0, S.duration, "--intro", "heard, not changed") },
];

function commands() {
  const rows = COMMANDS.map((c, i) =>
    `<tr data-pick="${i}" tabindex="0" aria-selected="${i === command}"><td><code>${esc(c.name)}</code></td><td>${esc(c.cost)}</td></tr>`).join("");
  return `<h2>Which part each command touches</h2><p>Pick a command; the wave shows what it affects.</p>
    <div class="pair"><div class="scroll"><table><thead><tr><th>Command</th><th>Cost</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="card" id="detail"></div></div>`;
}

function commandDetail() {
  const c = COMMANDS[command];
  $("#detail").innerHTML = `<h3><code>${esc(c.name)}</code></h3><p>${esc(c.does)}</p>`;
}

/* ---------- tab: words ---------- */
function glossary() {
  const groups = [...new Set(S.glossary.map(g => g.group))];
  return `<h2>The words for things</h2><p>Click a term to see and hear an example from this song.</p>` + groups.map(group =>
    `<h3>${esc(group)}</h3><div class="scroll"><table><tbody>${S.glossary.filter(g => g.group === group).map(g =>
      `<tr data-go="${g.show[0]}" data-until="${g.show[1]}" data-term="${esc(g.term)}" tabindex="0"><td style="width:180px"><b>${esc(g.term)}</b></td><td>${esc(g.means)}</td></tr>`).join("")}</tbody></table></div>`).join("");
}

/* ---------- tabs ---------- */
const TABS = {
  structure: ["Structure", structure, () => sectionBoxes() + S.moments.map((m, i) =>
    `<button type="button" class="dot" style="left:${pct(m.t)}" data-go="${m.t}" title="${esc(m.label)}">${i + 1}</button>`).join("")],
  layers: ["Layers", layers, sectionBoxes],
  writing: ["Songwriting", writing, writingBoxes],
  theory: ["Music theory", theory, theoryBoxes],
  recipe: ["Recipe", recipe, recipeBoxes],
  commands: ["Commands", commands, () => COMMANDS[command].area()],
  words: ["Words", glossary, sectionBoxes],
};

function paint() {
  overlay.innerHTML = TABS[tab][2]();
}

function open(name) {
  tab = name;
  $$("#tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === name));
  panel.innerHTML = TABS[name][1]();
  if (name === "layers") drawLanes();
  if (name === "recipe") recipeDetail();
  if (name === "commands") commandDetail();
  paint();
  tick();
}

/* ---------- events ---------- */
$("#title").textContent = `How "${S.title}" is built`;
$("#facts").innerHTML = `${clock(S.duration)}, ${S.bpm} BPM, ${esc(S.key)}. Your public song, <a href="${esc(S.url)}" target="_blank" rel="noopener">open it on Suno</a>.`;
$("#tabs").innerHTML = Object.entries(TABS).map(([k, [label]]) => `<button type="button" role="tab" data-tab="${k}">${label}</button>`).join("");

document.addEventListener("click", e => {
  const el = e.target.closest("[data-tab],[data-track],[data-pick],[data-go]");
  if (e.target.closest("#play")) return audio.paused ? audio.play() : audio.pause();
  if (e.target.closest("#full")) return listenTo("full");
  if (!el) {
    const target = e.target.closest("#stage, canvas[data-lane]");
    if (!target) return;
    const r = target.getBoundingClientRect();
    const t = ((e.clientX - r.left) / r.width) * S.duration;
    if (tab === "commands" && command === 2 && target === stage) { extendAt = t; paint(); }
    return seek(t);
  }
  if (el.dataset.tab) return open(el.dataset.tab);
  if (el.dataset.track) return listenTo(el.dataset.track);
  if (el.dataset.pick) {
    $$("tr[data-pick]").forEach(r => r.setAttribute("aria-selected", r === el));
    if (tab === "recipe") {
      picked = Number(el.dataset.pick);
      listenTo(recipeRows()[picked].track);
      recipeDetail();
    } else {
      command = Number(el.dataset.pick);
      commandDetail();
    }
    return paint();
  }
  const from = Number(el.dataset.go), until = el.dataset.until ? Number(el.dataset.until) : null;
  seek(from, true, until);
  if (tab === "words") overlay.innerHTML = sectionBoxes() + box(from, until, "--chorus", el.dataset.term);
});

document.addEventListener("keydown", e => {
  const row = e.target.closest("tr[tabindex], .lyric");
  if (row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); row.click(); return; }
  if (e.key === " " && !e.target.closest("button, a, input")) { e.preventDefault(); $("#play").click(); }
});

audio.src = S.tracks.full.src;
audio.addEventListener("play", () => { $("#play").textContent = "Pause"; loop(); });
audio.addEventListener("pause", () => { $("#play").textContent = "Play"; });
audio.addEventListener("seeked", tick);
addEventListener("resize", () => { drawMain(); if (tab === "layers") drawLanes(); tick(); });
drawMain();
open("structure");
