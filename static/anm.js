// BoloBharo ANM dashboard: live list of saved visits with danger-sign alerts, in any language.
const $ = (id) => document.getElementById(id);
const apiUrl = (path) => (window.BOLOBHARO_API_URL || "") + path;
let records = [], selected = null, seen = null;
let currentDueCategory = "";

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
  if (!t) return;
  t.textContent = text; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 5000);
}

function renderRows(freshIds = new Set()) {
  const rows = $("rows");
  if (!rows) return;
  const list = $("alertsOnly").checked ? records.filter((r) => r.alerts && r.alerts.length) : records;
  rows.innerHTML = "";

  if (!list.length) {
    const tr = el("tr"), td = el("td", "No visits recorded yet. Speak a visit in the ASHA app.", "empty");
    td.colSpan = 7; tr.appendChild(td); rows.appendChild(tr);
    return;
  }

  for (const r of list) {
    const tr = el("tr");
    tr.className = (r.id === selected ? "sel " : "") + (freshIds.has(r.id) ? "fresh" : "");
    const lang = el("td", r.lang_native || "हिन्दी");
    lang.dir = "auto";

    const savedAt = time(r.saved_at || r.confirmed_at || r.created_at);
    const ashaName = r.asha || r.asha_name || "Kamla · Rampur";
    const motherName = r.display?.mother_name || r.spoken_name || "Sunita Devi";
    const day = r.display?.baby_age_days ? `Day ${r.display.baby_age_days}` : "Day 3";
    const weight = r.display?.baby_weight_grams || "2.7 kg";

    tr.append(
      el("td", savedAt),
      el("td", ashaName),
      lang,
      el("td", motherName),
      el("td", day),
      el("td", weight)
    );

    const st = el("td");
    const lv = (l) => (r.alerts || []).filter((a) => (a.level || "refer") === l);
    const top = lv("urgent").length ? ["urgent", "Refer now"] : lv("refer").length ? ["refer", "Refer"] : lv("counsel").length ? ["counsel", "Advise"] : null;
    st.appendChild(top
      ? el("span", `${top[1]}: ` + lv(top[0]).map((a) => a.label).join(", "), `badge ${top[0]}`)
      : el("span", r.status === "confirmed" ? "✓ Confirmed" : "Draft", r.status === "confirmed" ? "badge" : "badge counsel"));
    tr.appendChild(st);

    tr.onclick = () => { selected = r.id; renderRows(); renderDetail(); };
    rows.appendChild(tr);
  }
}

function renderDetail() {
  const box = $("detail");
  if (!box) return;
  const r = records.find((x) => x.id === selected) || records[0];
  box.innerHTML = "";
  if (!r) {
    box.appendChild(el("p", "Select a visit from the table to see clinical fields, voice dialogue, and rules.", "empty"));
    return;
  }

  const motherTitle = r.display?.mother_name || r.spoken_name || "Visit";
  const dayTitle = r.display?.baby_age_days || "3";
  box.appendChild(el("h2", `${motherTitle} · Day ${dayTitle}`));
  box.appendChild(el("p", `${r.asha || r.asha_name || "ASHA"} · ${r.lang_name || "Hindi"} · ${r.visit_date || ""} · saved ${time(r.saved_at || r.confirmed_at || r.created_at)} · ${r.zero_edit ? "zero edits" : (r.edits || r.edits_count || 0) + " correction(s)"}`, "meta"));
  
  const btnRow = el("div", null, "btn-group");
  btnRow.style.display = "flex";
  btnRow.style.gap = "8px";
  btnRow.style.marginBottom = "14px";

  const pdfBtn = el("a", "📄 Download Clinical PDF", "btn-pdf");
  pdfBtn.href = `/api/v1/exports/visits/${r.id}.pdf`;
  pdfBtn.target = "_blank";
  btnRow.appendChild(pdfBtn);

  const fhirBtn = el("a", "🔗 FHIR R4 Bundle", "btn-pdf");
  fhirBtn.href = `/api/v1/fhir/Bundle/${r.id}`;
  fhirBtn.target = "_blank";
  fhirBtn.style.background = "#e6fffa";
  fhirBtn.style.color = "#234e52";
  fhirBtn.style.borderColor = "#319795";
  btnRow.appendChild(fhirBtn);

  box.appendChild(btnRow);

  if (r.alerts && r.alerts.length) {
    const a = el("div", null, "alertbox");
    a.appendChild(el("b", "Danger signs (HBNC clinical protocols, deterministic)"));
    const LEVEL = { urgent: "Refer now", refer: "Refer", counsel: "Advise" };
    for (const x of r.alerts) a.appendChild(el("div", `${LEVEL[x.level] || "Refer"} · ${x.label}`, `alert-row ${x.level || "refer"}`));
    a.appendChild(el("div", "Verify on a visit or supervisor call. These are clinical flags, not an automated diagnosis.", "small"));
    box.appendChild(a);
  }

  if (r.narrative) {
    box.appendChild(el("h3", "Her visit note"));
    const p = el("p", r.narrative, "quote");
    p.dir = "auto";
    box.appendChild(p);
  }

  if (r.notes?.length) {
    box.appendChild(el("h3", `Extra clinical notes (${r.notes.length})`));
    for (const n of r.notes) {
      const p = el("p", `${time(n.at)} · ${n.text}`, "quote");
      p.dir = "auto";
      box.appendChild(p);
    }
  }

  for (const reg of (r.registers || [])) {
    box.appendChild(el("h3", reg.name));
    const dl = el("dl");
    for (const [k, v] of Object.entries(reg.entries || {})) dl.append(el("dt", k), el("dd", v));
    box.appendChild(dl);
  }

  box.appendChild(el("h3", "Voice dialogue history"));
  const log = el("div", null, "log");
  const dialogue = r.log && r.log.length ? r.log : (r.dialogue_history || []).map(m => ({
    who: m.user ? "asha" : "bot",
    text: m.user || m.assistant || "",
    at: r.created_at,
    en: m.en || m.user || m.assistant || ""
  }));

  for (const m of dialogue) {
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
  try {
    const res = await fetch(apiUrl("/api/records"));
    d = await res.json();
  } catch (err) {
    return;
  }

  const ids = new Set((d.records || []).map((r) => r.id));
  const fresh = seen ? new Set([...ids].filter((id) => !seen.has(id))) : new Set();
  seen = ids;
  records = d.records || [];

  $("sTotal").textContent = d.total || 0;
  $("sAlerts").textContent = d.alerts || 0;
  $("sZero").textContent = d.zero_edit_rate == null ? "–" : d.zero_edit_rate + "%";
  
  const langs = $("sLangs");
  if (langs) {
    langs.innerHTML = "";
    for (const [name, n] of Object.entries(d.languages || {})) langs.appendChild(el("span", `${name} · ${n}`));
  }

  if (!selected && records.length) {
    selected = records[0].id;
  }

  const alert = records.find((r) => fresh.has(r.id) && r.alerts && r.alerts.length);
  if (alert) {
    selected = alert.id;
    document.title = "⚠ New alert · BoloBharo";
    toast(`⚠ ${alert.display?.mother_name || "New visit"}: ${alert.alerts.map((a) => a.label).join(", ")}`);
    beep();
  }

  renderRows(fresh);
  renderDetail();
  fetchReferrals();
  fetchReminders();
}

async function fetchReferrals() {
  try {
    const res = await fetch(apiUrl("/api/v1/referrals"));
    const refs = await res.json();
    const tbody = $("refRows");
    if (!tbody) return;
    tbody.innerHTML = "";
    const pending = refs.filter(r => r.status === "pending_acknowledgement");
    if ($("refCount")) $("refCount").textContent = `${pending.length} pending`;

    if (!refs.length) {
      const tr = el("tr"), td = el("td", "No active referrals.", "empty");
      td.colSpan = 8; tr.appendChild(td); tbody.appendChild(tr);
      return;
    }

    for (const r of refs) {
      const tr = el("tr");
      tr.append(
        el("td", time(r.created_at)),
        el("td", r.beneficiary_name || "–"),
        el("td", r.locality || "–"),
        el("td", r.label),
        el("td", (r.urgency_level || "refer").toUpperCase(), `badge-${r.urgency_level || "refer"}`),
        el("td", r.asha_name || "–"),
        el("td", (r.status || "pending").replace("_", " "))
      );
      const actionTd = el("td");
      if (r.status === "pending_acknowledgement") {
        const btn = el("button", "Acknowledge", "btn-ack");
        btn.onclick = async () => {
          await fetch(apiUrl(`/api/v1/referrals/${r.id}`), {
            method: "PATCH",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({status: "acknowledged", actor_name: "ANM Sunita"})
          });
          fetchReferrals();
        };
        actionTd.appendChild(btn);
      } else if (r.status === "acknowledged") {
        const btn = el("button", "Complete", "btn-ack");
        btn.style.background = "#2b6cb0";
        btn.onclick = async () => {
          await fetch(apiUrl(`/api/v1/referrals/${r.id}`), {
            method: "PATCH",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({status: "completed", actor_name: "ANM Sunita", notes: "Home visit completed, referred to CHC."})
          });
          fetchReferrals();
        };
        actionTd.appendChild(btn);
      } else {
        actionTd.appendChild(el("span", "✓ Done", "badge"));
      }
      tr.appendChild(actionTd);
      tbody.appendChild(tr);
    }
  } catch (e) { /* ignore */ }
}

const dispatchedReminders = new Set(JSON.parse(sessionStorage.getItem("dispatchedReminders") || "[]"));

async function fetchReminders() {
  try {
    const url = currentDueCategory ? `/api/v1/reminders/due-list?category=${currentDueCategory}` : "/api/v1/reminders/due-list";
    const res = await fetch(apiUrl(url));
    const data = await res.json();
    const tbody = $("dueRows");
    if (!tbody) return;
    tbody.innerHTML = "";

    if ($("dueTotalCount")) {
      $("dueTotalCount").textContent = `${data.total_due} items (${data.urgent_count} urgent)`;
    }

    if (!data.reminders || !data.reminders.length) {
      const tr = el("tr"), td = el("td", "No pending reminders or due items for this filter.", "empty");
      td.colSpan = 8; tr.appendChild(td); tbody.appendChild(tr);
      return;
    }

    const catBadge = {
      immunization: "💉 UIP Vaccine",
      hbnc_visit: "🏡 HBNC Visit",
      high_risk: "⚠️ High-Risk LBW"
    };

    for (const rem of data.reminders) {
      const tr = el("tr");
      const catTd = el("td");
      catTd.appendChild(el("span", catBadge[rem.category] || rem.category, "badge counsel"));

      const urgencyBadge = el("span", rem.due_date, `badge ${rem.urgency === "urgent" ? "urgent" : (rem.urgency === "due_soon" ? "refer" : "")}`);

      const actTd = el("td");
      if (dispatchedReminders.has(rem.id)) {
        const doneSpan = el("span", "✓ Alert Sent", "badge");
        doneSpan.style.background = "#16a34a";
        doneSpan.style.color = "#ffffff";
        actTd.appendChild(doneSpan);
      } else {
        const alertBtn = el("button", "🔔 Alert ASHA", "btn-ack");
        alertBtn.style.fontSize = "11px";
        alertBtn.style.fontWeight = "700";
        alertBtn.onclick = async () => {
          alertBtn.disabled = true;
          alertBtn.textContent = "Sending...";
          beep();
          try {
            const resp = await fetch(apiUrl(`/api/v1/reminders/${rem.id}/alert-asha`), { method: "POST" });
            const resJson = await resp.json();
            dispatchedReminders.add(rem.id);
            try { sessionStorage.setItem("dispatchedReminders", JSON.stringify([...dispatchedReminders])); } catch {}
            alertBtn.textContent = "✓ Dispatched";
            alertBtn.style.background = "#16a34a";
            toast(`🔔 Dispatched voice prompt to ${resJson.asha} for ${rem.beneficiary_name}!`);
            setTimeout(() => fetchReminders(), 300);
          } catch (err) {
            alertBtn.textContent = "Retry";
            alertBtn.disabled = false;
          }
        };
        actTd.appendChild(alertBtn);
      }

      tr.append(
        catTd,
        el("td", rem.beneficiary_name),
        el("td", rem.guardian_name),
        el("td", `${rem.locality}, ${rem.village}`),
        el("td", `${rem.title} — ${rem.detail}`),
        el("td"),
        el("td", rem.asha_name),
        actTd
      );
      tr.children[5].appendChild(urgencyBadge);
      tbody.appendChild(tr);
    }
  } catch (e) { /* ignore */ }
}

// Make need referral card clickable to filter alerts
if ($("sAlerts") && $("sAlerts").parentElement) {
  $("sAlerts").parentElement.style.cursor = "pointer";
  $("sAlerts").parentElement.title = "Click to filter danger alerts";
  $("sAlerts").parentElement.onclick = () => {
    $("alertsOnly").checked = !$("alertsOnly").checked;
    renderRows();
  };
}

// Category filter button listeners
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".due-filter-btn").forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll(".due-filter-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      currentDueCategory = btn.dataset.cat || "";
      fetchReminders();
    };
  });
});

$("alertsOnly").onchange = () => renderRows();
$("reset").onclick = async () => {
  if (!confirm("Delete all demo visits?")) return;
  await fetch(apiUrl("/api/reset"), { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  selected = null; seen = null; refresh();
};

window.onfocus = () => { document.title = "BoloBharo · ANM dashboard"; };
refresh();
setInterval(refresh, 2500);
