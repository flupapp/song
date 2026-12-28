"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const web = url => (/^https?:/.test(url) ? url : "#");
let C = null, state;

/* "kick x...x... | snare ....x..." becomes one row per instrument. */
const cell = (column, value) => column === "pattern" && String(value).includes("|")
  ? `<code title="Click to copy">${esc(String(value).split("|").map(p => p.trim()).join("\n"))}</code>`
  : column === "source" && value ? `<a href="${esc(web(value))}" target="_blank" rel="noopener">source</a>` : esc(value);

function rows() {
  const words = state.text.toLowerCase().split(/\s+/);
  const found = C.items.filter(x => (!state.group || x.group === state.group) && words.every(w => C.columns.map(c => x[c]).join(" ").toLowerCase().includes(w)));
  if (state.by) found.sort((a, b) => String(a[state.by] ?? "").localeCompare(String(b[state.by] ?? ""), "en", { numeric: true }) * (state.down ? -1 : 1));
  $("#count").textContent = `${found.length} of ${C.items.length}`;
  return found.map(x => `<tr>${C.columns.map(c => `<td>${cell(c, x[c])}</td>`).join("")}</tr>`).join("");
}

function open(i) {
  C = window.CATALOGS[i];
  state = { text: "", group: "", by: "", down: false };
  [...$("#tabs").children].forEach((b, n) => b.setAttribute("aria-selected", n === i));
  const groups = [...new Set(C.items.map(x => x.group))].sort();
  $("#panel").innerHTML = `<h2>${esc(C.title)}</h2>
    <details><summary>Top ${C.sites.length} websites for this</summary><ol>${C.sites.map(s => `<li><a href="${esc(web(s.url))}" target="_blank" rel="noopener">${esc(s.name)}</a>: ${esc(s.why)}</li>`).join("")}</ol></details>
    <div class="controls"><label>Search<input type="search" id="text"></label>
      <label>Group<select id="group"><option value="">All groups</option>${groups.map(g => `<option>${esc(g)}</option>`).join("")}</select></label><span id="count"></span></div>
    <div class="scroll"><table><thead><tr>${C.columns.map(c => `<th scope="col"><button type="button" data-by="${esc(c)}">${esc(c)}</button></th>`).join("")}</tr></thead><tbody id="rows"></tbody></table></div>`;
  $("#rows").innerHTML = rows();
}

$("#tabs").innerHTML = window.CATALOGS.map((c, i) => `<button type="button" role="tab" data-i="${i}">${esc(c.title)}</button>`).join("");
document.addEventListener("click", e => {
  const tab = e.target.closest("[data-i]"), head = e.target.closest("[data-by]"), code = e.target.closest("code");
  if (tab) return open(Number(tab.dataset.i));
  if (code) return navigator.clipboard.writeText(code.textContent);
  if (!head) return;
  state.down = state.by === head.dataset.by ? !state.down : false;
  state.by = head.dataset.by;
  $("#rows").innerHTML = rows();
});
document.addEventListener("input", e => {
  if (e.target.id !== "text" && e.target.id !== "group") return;
  state[e.target.id] = e.target.value;
  $("#rows").innerHTML = rows();
});
if (window.CATALOGS.length) open(0);
