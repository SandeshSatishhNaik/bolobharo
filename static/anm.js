// BoloBharo ANM dashboard: live list of saved visits with danger-sign alerts, in any language.
const $ = (id) => document.getElementById(id);
let records = [], selected = null, seen = null;

function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

const time = (iso) => (iso ? iso.slice(11, 16) : "");

function beep() {
  try {
    const ctx = new AudioContext(), o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.value = 880; g.gain.value = 0.05;
    o.connect(g).connect(ctx.destination); o.start(); o.stop(ctx.currentTime + 0.25);
  } catch { /* needs a prior click in some browsers */ }
}

function toast(text) {
  const t = $("toast");
  t.textContent = text; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 5000);
}

function renderRows(freshIds = new Set()) {
  const rows = $("rows");
  const list = $("alertsOnly").checked ? records.filter((r) => r.alerts.length) : records;
  rows.innerHTML = "";
  if (!list.length) {
    const tr = el("tr"), td = el("td", "No visits yet. Speak one in the ASHA app.", "empty");
    td.colSpan = 7; tr.appendChild(td); rows.appendChild(tr);
    return;
  }
  for (const r of list) {
    const tr = el("tr");
    tr.className = (r.id === selected ? "sel " : "") + (freshIds.has(r.id) ? "fresh" : "");
    const lang = el("td", r.lang_native || "हिन्दी");
    lang.dir = "auto";
    tr.append(el("td", time(r.saved_at)), el("td", r.asha), lang, el("td", r.display.mother_name || "–"),
      el("td", r.display.baby_age_days || "–"), el("td", r.display.baby_weight_grams || "–"));
    const st = el("td");
    const lv = (l) => r.alerts.filter((a) => (a.level || "refer") === l);
    const top = lv("urgent").length ? ["urgent", "Refer now"] : lv("refer").length ? ["refer", "Refer"] : lv("counsel").length ? ["counsel", "Advise"] : null;
    st.appendChild(top
      ? el("span", `${top[1]}: ` + lv(top[0]).map((a) => a.label).join(", "), `badge ${top[0]}`)
      : el("span", "OK", "badge"));
    tr.appendChild(st);
    tr.onclick = () => { selected = r.id; renderRows(); renderDetail(); };
    rows.appendChild(tr);
  }
}

function renderDetail() {
  const box = $("detail");
  const r = records.find((x) => x.id === selected);
  box.innerHTML = "";
  if (!r) { box.appendChild(el("p", "Select a visit to see the voice conversation, fields, rules and confirmation.", "empty")); return; }
  box.appendChild(el("h2", `${r.display.mother_name || "Visit"} · day ${r.display.baby_age_days || "?"}`));
  box.appendChild(el("p", `${r.asha} · ${r.lang_name || "Hindi"} · ${r.visit_date} · saved ${time(r.saved_at)} · ${r.zero_edit ? "zero edits" : r.edits + " correction(s)"}`, "meta"));
  if (r.alerts.length) {
    const a = el("div", null, "alertbox");
    a.appendChild(el("b", "Danger signs (HBNC rules, not AI judgement)"));
    const LEVEL = { urgent: "Refer now", refer: "Refer", counsel: "Advise" };
    for (const x of r.alerts) a.appendChild(el("div", `${LEVEL[x.level] || "Refer"} · ${x.label}`, `alert-row ${x.level || "refer"}`));
    a.appendChild(el("div", "Verify on a visit or call. These are flags, not a diagnosis.", "small"));
    box.appendChild(a);
  }
  if (r.narrative) {
    box.appendChild(el("h3", "Her visit note"));
    const p = el("p", r.narrative, "quote");
    p.dir = "auto";
    box.appendChild(p);
  }
  if (r.notes?.length) {
    box.appendChild(el("h3", `Extra notes (${r.notes.length})`));
    for (const n of r.notes) {
      const p = el("p", `${time(n.at)} · ${n.text}`, "quote");
      p.dir = "auto";
      box.appendChild(p);
    }
  }
  for (const reg of r.registers) {
    box.appendChild(el("h3", reg.name));
    const dl = el("dl");
    for (const [k, v] of Object.entries(reg.entries)) dl.append(el("dt", k), el("dd", v));
    box.appendChild(dl);
  }
  box.appendChild(el("h3", "Voice conversation"));
  const log = el("div", null, "log");
  for (const m of r.log || []) {
    const line = el("div", null, m.who);
    const main = el("span", `${time(m.at)} ${m.who === "asha" ? "ASHA" : "BoloBharo"}: ${m.text}`);
    main.dir = "auto";
    line.appendChild(main);
    if (m.en && m.en !== m.text) line.appendChild(el("small", m.en));
    log.appendChild(line);
  }
  box.appendChild(log);
}

async function refresh() {
  let d;
  try { d = await (await fetch("/api/records")).json(); } catch { return; }
  const ids = new Set(d.records.map((r) => r.id));
  const fresh = seen ? new Set([...ids].filter((id) => !seen.has(id))) : new Set();
  const changed = !seen || fresh.size || ids.size !== seen.size;
  seen = ids;
  records = d.records;
  $("sTotal").textContent = d.total;
  $("sAlerts").textContent = d.alerts;
  $("sZero").textContent = d.zero_edit_rate == null ? "–" : d.zero_edit_rate + "%";
  const langs = $("sLangs");
  langs.innerHTML = "";
  for (const [name, n] of Object.entries(d.languages || {})) langs.appendChild(el("span", `${name} · ${n}`));
  if (!changed) return;
  const alert = records.find((r) => fresh.has(r.id) && r.alerts.length);
  if (alert) {
    selected = alert.id;
    document.title = "⚠ New alert · BoloBharo";
    toast(`⚠ ${alert.display.mother_name || "New visit"}: ${alert.alerts.map((a) => a.label).join(", ")}`);
    beep();
  } else if (fresh.size) {
    selected = [...fresh][0];
  }
  renderRows(fresh);
  renderDetail();
}

$("alertsOnly").onchange = () => renderRows();
$("reset").onclick = async () => {
  if (!confirm("Delete all demo visits?")) return;
  await fetch("/api/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  selected = null; seen = null; refresh();
};
window.onfocus = () => { document.title = "BoloBharo · ANM dashboard"; };
refresh();
setInterval(refresh, 2000);
