"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const FIRST = Date.UTC(2024, 0, 1);
const dateOf = day => new Date(FIRST + day * 864e5);
const monthOf = day => { const d = dateOf(day); return (d.getUTCFullYear() - 2024) * 12 + d.getUTCMonth(); };
const monthName = m => new Date(Date.UTC(2024, m, 1)).toLocaleString("en", { month: "short", year: "numeric", timeZone: "UTC" });

let chat, topics, months, perMonth, chosen = null, genre = null, customGenre = "", from = 0, to = 0, shuffle = 0;

function matcher(words) {
  const parts = words.map(w => w.trim()).filter(Boolean).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return parts.length ? new RegExp(`(?<![\\p{L}\\p{N}_])(?:${parts.join("|")})(?![\\p{L}\\p{N}_])`, "iu") : null;
}

/* Which messages mention a topic, counted per month. */
function count(topic) {
  const re = matcher(topic.keywords);
  topic.hits = [];
  topic.months = new Array(months.length).fill(0);
  if (!re) return topic;
  chat.messages.forEach(([day, text], i) => {
    if (re.test(text)) { topic.hits.push(i); topic.months[monthOf(day) - months[0]]++; }
  });
  return topic;
}

const inRange = list => list.slice(from, to + 1).reduce((a, b) => a + b, 0);
const rate = topic => (1000 * inRange(topic.months)) / Math.max(1, inRange(perMonth));
const howOften = r => r >= 10 ? "all the time" : r >= 2 ? "a regular thing" : r > 0 ? "now and then" : "not in this span";

function load(name) {
  const script = document.createElement("script");
  script.src = `data/${name}.js`;
  script.onload = () => { script.remove(); start(); };
  script.onerror = () => { $("#detail").textContent = `No data for ${name}. Run python songs/topics.py.`; };
  document.body.appendChild(script);
}

function start() {
  chat = window.CHAT;
  const first = monthOf(chat.messages[0][0]), last = monthOf(chat.messages.at(-1)[0]);
  months = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  perMonth = new Array(months.length).fill(0);
  for (const [day] of chat.messages) perMonth[monthOf(day) - first]++;
  topics = chat.topics.map(count);
  for (const id of ["from", "to"]) $(`#${id}`).max = months.length - 1;
  $("#search").value = "";
  span(0);
  choose(ordered()[0] ?? null);
}

function ordered() {
  const by = $("#order").value === "funny" ? (a, b) => b.funny - a.funny : (a, b) => rate(b) - rate(a);
  return [...topics].sort(by);
}

function span(last) {
  to = months.length - 1;
  from = last ? Math.max(0, months.length - last) : 0;
  $("#from").value = from;
  $("#to").value = to;
  draw();
}

function choose(topic) {
  chosen = topic;
  genre = topic?.angles?.[0]?.genre ?? window.INDEX.genres[0].name;
  customGenre = "";
  shuffle = 0;
  draw();
}

function draw() {
  drawMonths();
  drawList();
  drawDetail();
}

function drawMonths() {
  const values = months.map((_, i) => chosen ? (1000 * chosen.months[i]) / Math.max(1, perMonth[i]) : perMonth[i]);
  const top = Math.max(...values, 1e-9);
  const what = chosen ? `"${chosen.title}" per 1,000 messages` : "messages";
  $("#caption").innerHTML = `<b>${monthName(months[from])} to ${monthName(months[to])}</b>, ${inRange(perMonth).toLocaleString()} messages. Bars show ${esc(what)} each month; click one to look at that month.`;
  $("#months").innerHTML = values.map((v, i) => {
    const tip = `${monthName(months[i])}: ${chosen ? `${chosen.months[i]} of ${perMonth[i]} messages` : `${perMonth[i]} messages`}`;
    return `<button type="button" data-month="${i}" class="${i >= from && i <= to ? "in" : ""}" title="${tip}" aria-label="${tip}"><i style="height:${(100 * v) / top}%"></i></button>`;
  }).join("");
}

function drawList() {
  if (!topics.length) {
    $("#list").innerHTML = `<p>No topics written for ${esc(chat.name)} yet. Search your own above, or tell omp: write song topics for ${esc(chat.name)}.</p>`;
    return;
  }
  $("#list").innerHTML = ordered().map(t => {
    const n = inRange(t.months);
    return `<button type="button" data-topic="${topics.indexOf(t)}" aria-pressed="${t === chosen}" class="${n ? "" : "none"}">
      <b>${esc(t.title)}</b><span class="funny" title="funny score out of 10">${t.funny}/10</span>
      <small>${esc(t.about)}</small><small>${howOften(rate(t))}, ${n}</small></button>`;
  }).join("");
}

const quote = (day, text, cls = "") => `<blockquote class="${cls}">${day === null ? "" : `<time>${dateOf(day).toISOString().slice(0, 10)}</time>`}${esc(text)}</blockquote>`;

/* Real lines from the chosen span; "Show others" steps through them. */
function samples() {
  const pool = chosen.hits.filter(i => {
    const m = monthOf(chat.messages[i][0]) - months[0];
    const words = chat.messages[i][1].split(" ").length;
    return m >= from && m <= to && words >= 4 && words <= 30;
  });
  if (!pool.length) return "<p>No full sentences about this in the chosen span.</p>";
  const step = Math.max(1, Math.floor(pool.length / 8));
  return Array.from({ length: Math.min(8, pool.length) }, (_, k) => chat.messages[pool[(shuffle + k * step) % pool.length]])
    .map(([d, t]) => quote(d, t)).join("");
}

function fit(syllables, g) {
  if (syllables > g.high) return `too long for one line (${syllables} syllables, this genre holds ${g.low} to ${g.high}): split it over two`;
  if (syllables < g.low) return `short (${syllables} syllables of ${g.low} to ${g.high}): room to repeat it or answer it`;
  return `fits one line (${syllables} syllables, holds ${g.low} to ${g.high})`;
}

const request = () =>
  `Make a song for ${chat.name} about "${chosen.title}" in ${customGenre || genre}.` + (chosen.hook ? ` Hook: "${chosen.hook}"` : "");

function drawDetail() {
  if (!chosen) { $("#detail").innerHTML = ""; return; }
  const n = inRange(chosen.months), r = rate(chosen), g = window.INDEX.genres.find(x => x.name === genre);
  const written = !chosen.custom;
  let html = `<h2>${esc(chosen.title)}</h2>
    <p><b>Is it common?</b> ${n.toLocaleString()} messages in this span, ${r.toFixed(1)} per 1,000: ${howOften(r)}.</p>`;
  if (written) {
    html += `<p><b>Is it funny?</b> <span class="funny">${chosen.funny}/10</span>. ${esc(chosen.funny_why)} <small>(a model's opinion)</small></p>
      <p><b>Second meaning:</b> ${esc(chosen.layers)}</p>`;
    if (chosen.hook) html += `<h3>Hook line</h3>${quote(null, chosen.hook, "hook")}`;
    html += `<h3>Other lines picked for it</h3>${chosen.quotes.filter(q => q !== chosen.hook).map(q => quote(null, q)).join("")}
      <h3>How a genre changes it</h3><div class="angles">${chosen.angles.map(a =>
        `<button type="button" data-genre="${a.genre}" aria-pressed="${!customGenre && a.genre === genre}"><b>${esc(a.genre)}</b><br>${esc(a.take)}</button>`).join("")}</div>`;
  } else {
    html += "<p>For a funny verdict and a second meaning on your own topic, copy the request below and ask omp.</p><h3>Pick a genre</h3>";
  }
  html += `<div class="controls"><label>Any of our genres<select id="genre">${window.INDEX.genres.map(x =>
      `<option ${x.name === genre ? "selected" : ""}>${x.name}</option>`).join("")}</select></label>
    <label>Or any style Suno might know<input type="text" id="custom" value="${esc(customGenre)}" placeholder="sea shanty, city pop"></label></div>
    <p><b>${esc(g.name)}:</b> ${g.delivery}, ${g.bpm[0]} to ${g.bpm[1]} BPM. ${esc(g.sound)}. Suits ${esc(g.suits)}.
    ${chosen.hook ? `<br>Hook line ${fit(chosen.hookSyllables, g)}.` : ""}</p>
    <h3>Say to omp</h3><pre id="request">${esc(request())}</pre><button type="button" id="copy">Copy</button>
    <h3>Real lines from this span</h3>${samples()}<button type="button" id="more">Show others</button>`;
  $("#detail").innerHTML = html;
}

document.addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.topic) choose(topics[b.dataset.topic]);
  else if (b.dataset.span) span(Number(b.dataset.span));
  else if (b.dataset.month) { from = to = Number(b.dataset.month); $("#from").value = from; $("#to").value = to; draw(); }
  else if (b.dataset.genre) { genre = b.dataset.genre; customGenre = ""; drawDetail(); }
  else if (b.id === "more") { shuffle++; drawDetail(); }
  else if (b.id === "copy") {
    navigator.clipboard.writeText($("#request").textContent)
      .then(() => { b.textContent = "Copied"; }, () => { b.textContent = "Select and copy by hand"; });
  }
});

document.addEventListener("input", e => {
  if (e.target.id === "from" || e.target.id === "to") {
    from = Number($("#from").value);
    to = Number($("#to").value);
    if (from > to) {
      if (e.target.id === "from") $("#to").value = to = from;
      else $("#from").value = from = to;
    }
    draw();
  }
  if (e.target.id === "custom") { customGenre = e.target.value.trim(); $("#request").textContent = request(); }
});

let typing;
$("#search").addEventListener("input", e => {
  clearTimeout(typing);
  typing = setTimeout(() => {
    const words = e.target.value.split(",").map(w => w.trim()).filter(Boolean);
    choose(words.length ? count({ title: words.join(", "), keywords: words, custom: true, angles: [], quotes: [], hook: "" }) : ordered()[0] ?? null);
  }, 250);
});
$("#order").addEventListener("change", drawList);
$("#chatter").addEventListener("change", e => load(e.target.value));
document.addEventListener("change", e => { if (e.target.id === "genre") { genre = e.target.value; customGenre = ""; drawDetail(); } });

$("#chatter").innerHTML = window.INDEX.chatters.map(c =>
  `<option value="${c.name}">${c.name} (${c.messages.toLocaleString()} messages${c.topics ? "" : ", no topics yet"})</option>`).join("");
load(window.INDEX.chatters[0].name);
