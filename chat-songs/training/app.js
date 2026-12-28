"use strict";
const S = window.SONG;
const audio = document.querySelector("#audio");
audio.src = `../guide/${S.tracks.full.src}`;

const q = (drill, sel) => document.querySelector(`#${drill} ${sel}`);
const esc = v => String(v).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const pick = list => list[Math.floor(Math.random() * list.length)];
const shuffle = list => list.map(v => [Math.random(), v]).sort((a, b) => a[0] - b[0]).map(v => v[1]);
const median = list => [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)];
const read = key => JSON.parse(localStorage.getItem(`songs.${key}`) || "[]");
const write = (key, value) => localStorage.setItem(`songs.${key}`, JSON.stringify(value));

let stopAt = null, stopThen = null, timer = null;
function play(from, seconds, then = null) {
  clearInterval(timer);
  audio.currentTime = from;
  stopAt = from + seconds;
  stopThen = then;
  audio.play();
  timer = setInterval(() => {
    if (audio.currentTime >= stopAt || audio.ended) {
      clearInterval(timer);
      audio.pause();
      stopAt = null;
      stopThen?.();
    }
  }, 40);
}

/* Past scores, shown like speedrun splits: last, personal best, recent run. */
function history(drill, lowerIsBetter = false) {
  const runs = read(drill).map(r => r.score);
  if (!runs.length) { q(drill, "[data-score]").textContent = "No runs yet. The first one is your baseline."; return; }
  const best = lowerIsBetter ? Math.min(...runs) : Math.max(...runs);
  q(drill, "[data-score]").textContent = `Last ${runs.at(-1)}, best ${best}, ${runs.length} runs. Recent: ${runs.slice(-6).join(", ")}`;
}

function record(drill, score) {
  write(drill, [...read(drill), { day: new Date().toISOString().slice(0, 10), score }]);
}

/* A multiple-choice drill: ask() returns {answer, show()} and the buttons are fixed. */
function quiz(drill, rounds, choices, ask) {
  let round = 0, right = 0, question = null;
  const say = text => { q(drill, "[data-say]").textContent = text; };
  const next = () => {
    if (round === rounds) {
      record(drill, right);
      history(drill);
      q(drill, "[data-answers]").innerHTML = "";
      question = null;
      say(`${say.last} Finished: ${right} of ${rounds}.`);
      return;
    }
    round++;
    question = ask();
    question.show();
  };
  q(drill, "[data-start]").addEventListener("click", () => {
    round = right = 0;
    say.last = "";
    say("");
    q(drill, "[data-answers]").innerHTML = choices.map(c => `<button type="button">${c}</button>`).join("");
    next();
  });
  q(drill, "[data-answers]").addEventListener("click", e => {
    const button = e.target.closest("button");
    if (!button || !question) return;
    const ok = button.textContent === question.answer;
    right += ok;
    say.last = ok ? "Right." : `No, it was ${question.answer}.`;
    say(`${say.last} ${round} of ${rounds} done.`);
    next();
  });
  history(drill);
}

/* ---------- section by ear ---------- */
const label = s => (s.type === "pre" ? "Pre-chorus" : s.type === "solo" ? "Solo" : s.type[0].toUpperCase() + s.type.slice(1));
const kinds = [...new Set(S.sections.map(label))];
let clip = 0;
quiz("ear", 10, kinds, () => {
  const kind = pick(kinds);
  const s = pick(S.sections.filter(x => label(x) === kind));
  clip = s.start + Math.random() * Math.max(0, s.end - s.start - 6);
  return {
    answer: kind,
    show: () => { q("ear", "[data-replay]").hidden = false; play(clip, 6); },
  };
});
q("ear", "[data-replay]").addEventListener("click", () => play(clip, 6));

/* ---------- rhyme ---------- */
const sectionOf = l => S.sections.find(s => l.start >= s.start - 0.2 && l.start < s.end - 0.2)?.id;
const rhymed = S.lines.filter(l => l.rhyme).map(l => ({ text: l.text, letter: l.rhyme[0], kind: l.rhyme[1], at: sectionOf(l) }));
const pools = { perfect: [], slant: [], "no rhyme": [] };
rhymed.forEach((a, i) => rhymed.slice(i + 1).forEach(b => {
  if (a.at !== b.at) return;
  if (a.letter === b.letter) pools[a.kind].push([a.text, b.text]);
  else pools["no rhyme"].push([a.text, b.text]);
}));
quiz("rhyme", 12, Object.keys(pools), () => {
  const answer = pick(Object.keys(pools));
  const pair = shuffle(pick(pools[answer]));
  return { answer, show: () => { q("rhyme", "[data-lines]").innerHTML = pair.map(t => `<blockquote>${esc(t)}</blockquote>`).join(""); } };
});

/* ---------- tap the beat ---------- */
let taps = null;
const beats = S.beats.map(b => b[0]);
function tap() {
  if (!taps || audio.paused) return;
  const t = audio.currentTime;
  taps.push(beats.reduce((best, b) => (Math.abs(t - b) < Math.abs(best) ? t - b : best), Infinity));
  q("tap", "[data-say]").textContent = `${taps.length} taps`;
}
function finishTaps() {
  const offsets = taps;
  taps = null;
  q("tap", "[data-tap]").hidden = true;
  if (offsets.length < 20) { q("tap", "[data-say]").textContent = `${offsets.length} taps is too few to score. Tap every beat.`; return; }
  const middle = median(offsets);
  const wobble = Math.round(1000 * median(offsets.map(o => Math.abs(o - middle))));
  record("tap", wobble);
  history("tap", true);
  q("tap", "[data-say]").textContent = `${offsets.length} taps. Wobble ${wobble} ms; on average you were ${Math.round(Math.abs(middle) * 1000)} ms ${middle < 0 ? "early" : "late"}.`;
}
q("tap", "[data-start]").addEventListener("click", () => {
  taps = [];
  q("tap", "[data-say]").textContent = "Go.";
  q("tap", "[data-tap]").hidden = false;
  play(72, 20, finishTaps);
  q("tap", "[data-tap]").focus();
});
q("tap", "[data-tap]").addEventListener("pointerdown", tap);
document.addEventListener("keydown", e => {
  if (e.code !== "Space" || !taps) return;
  e.preventDefault();
  if (!e.repeat) tap();
});
history("tap", true);

/* ---------- poll predictions ---------- */
function polls() {
  const rows = read("poll");
  q("poll", "[data-rows]").innerHTML = rows.slice(-8).map(r =>
    `<div>${r.day}: ${esc(r.what)}, you ${r.pick}, chat ${r.won}: ${r.pick === r.won ? "right" : "wrong"}</div>`).join("");
  const last = rows.slice(-20), right = last.filter(r => r.pick === r.won).length;
  q("poll", "[data-score]").textContent = rows.length
    ? `${right} of your last ${last.length} right (${Math.round((100 * right) / last.length)}%). ${rows.length} polls logged.`
    : "No polls yet.";
}
q("poll", "[data-log]").addEventListener("click", () => {
  const what = q("poll", "[data-what]").value.trim() || "untitled";
  write("poll", [...read("poll"), { day: new Date().toISOString().slice(0, 10), what, pick: q("poll", "[data-pick]").value, won: q("poll", "[data-won]").value }]);
  q("poll", "[data-what]").value = "";
  polls();
});
q("poll", "[data-undo]").addEventListener("click", () => { write("poll", read("poll").slice(0, -1)); polls(); });
polls();
