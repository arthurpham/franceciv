// Election 2027 advisor: sourced national campaign measures beside independent territorial context.
import { esc } from "../core/util.js";
import { tiles, segmented, selectBox } from "../core/view.js";
import { fmtValue } from "../core/fmt.js";

const STATUS = { declare: "Declared", pressenti: "Potential", retire: "Withdrawn", officiel: "Official" };
const STANCE = { "2": "Strongly agree", "1": "Agree", "0": "No position / unclear", "-1": "Disagree", "-2": "Strongly disagree" };
const NEUTRAL_COLORS = ["#d8a24a", "#6aa7d8", "#76b985", "#c97878", "#a98bd4", "#6bc0bd", "#c994c7", "#a9b365"];
const colorFor = (id) => NEUTRAL_COLORS[[...String(id)].reduce((a, c) => a + c.charCodeAt(0), 0) % NEUTRAL_COLORS.length];
const fullName = (c) => `${c.firstName || ""} ${c.lastName || ""}`.trim() || c.id;
const dateFr = (s) => s ? new Date(`${s}T12:00:00Z`).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "–";
const addDays = (iso, days) => {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
};
const parisISODate = (date = new Date()) => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris", year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
const STANCE_SHORT = { "2": "++", "1": "+", "0": "0", "-1": "−", "-2": "−−" };

function sourceLink(doc, ids) {
  const s = (ids || []).map((id) => doc.sources[id]).find((x) => x?.url);
  return s ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.publisher || "source")}</a>` : "source unavailable";
}

function empty(text) { return `<p class="adv-empty">${esc(text)}</p>`; }

export async function mount(ctx) {
  const { app, el } = ctx;
  const doc = await app.loadData("election_2027");
  if (!doc) {
    el.insertAdjacentHTML("beforeend", empty("election_2027.json is not built."));
    return {};
  }
  const candidates = doc.candidates || [];
  const byCandidate = new Map(candidates.map((c) => [c.id, c]));
  const themes = doc.themes || [];
  const themeByKey = new Map(themes.map((t) => [t.key, t]));
  const statuses = [...new Set(candidates.map((c) => c.status))];
  let tab = ctx.params.tab || "measures";
  let themeKey = ctx.params.theme || "log";
  let candidateId = ctx.params.candidate || "all";
  let status = "all";
  let query = "";
  let hypothesisId = null;
  let selectedCell = app.state.inspectCell ?? app.state.selectedCity?.cell ?? -1;
  let selectedLabel = app.state.selectedCity?.name || (app.state.selectedState != null ? app.data.states?.[app.state.selectedState]?.name : null) || null;
  let compareIds = null;

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Tracked candidates", value: String(candidates.length), sub: "Declared and potential; withdrawn candidates are excluded" },
    { label: "Sourced measures", value: String(candidates.reduce((a, c) => a + (c.measures?.length || 0), 0)), sub: "Coverage is documentation coverage, not a ranking" },
    { label: "First round", value: dateFr(doc.election?.round1), sub: candidates.some((c) => c.status === "officiel") ? "Official candidate list published" : "Official candidate list is not yet published" },
  ]));
  el.insertAdjacentHTML("beforeend", `<div class="adv-callout"><b>Neutrality rule:</b> campaign measures are national political positions. FranceCiv map layers are independent measured context — never a prediction of local impact, support or vote intention.</div>`);

  const ctl = document.createElement("div");
  ctl.className = "adv-row elx-controls";
  el.appendChild(ctl);
  const host = document.createElement("div");
  el.appendChild(host);

  const tabs = segmented(ctl, {
    label: "Election sections", value: tab,
    options: [{ value: "measures", label: "Measures" }, { value: "territory", label: "Territory" }, { value: "positions", label: "Positions" }, { value: "polls", label: "Polls" }, { value: "sponsorships", label: "Sponsors" }, { value: "agenda", label: "Agenda" }],
    onChange: (v) => { tab = v; draw(); },
  });
  const themeSel = selectBox(ctl, {
    label: "Theme", value: themeKey,
    options: themes.map((t) => ({ value: t.key, label: t.name })),
    onChange: (v) => { themeKey = v; draw(); },
  });
  const candidateSel = selectBox(ctl, {
    label: "Candidate", value: candidateId,
    options: [{ value: "all", label: "All candidates" }, ...candidates.map((c) => ({ value: c.id, label: fullName(c) }))],
    onChange: (v) => { candidateId = v; draw(); },
  });
  const statusSel = selectBox(ctl, {
    label: "Status", value: status,
    options: [{ value: "all", label: "All statuses" }, ...statuses.map((s) => ({ value: s, label: STATUS[s] || s }))],
    onChange: (v) => { status = v; draw(); },
  });
  const search = document.createElement("input");
  search.type = "search";
  search.className = "elx-search";
  search.placeholder = "Search measures…";
  search.setAttribute("aria-label", "Search measures");
  search.addEventListener("input", () => { query = search.value.trim().toLowerCase(); if (tab === "measures") draw(); });
  ctl.appendChild(search);

  function filteredCandidates() {
    return candidates.filter((c) => (candidateId === "all" || c.id === candidateId) && (status === "all" || c.status === status));
  }
  function measureVisible(m) {
    if (m.themeKey !== themeKey) return false;
    if (!query) return true;
    return `${m.title} ${m.detail}`.toLowerCase().includes(query);
  }
  function candidateMeta(c) {
    return `<span class="elx-status">${esc(STATUS[c.status] || c.status)}</span>${c.partyShort ? `<span class="elx-party">${esc(c.partyShort)}</span>` : ""}`;
  }

  function drawMeasures() {
    const t = themeByKey.get(themeKey);
    const rows = filteredCandidates().map((c) => ({ c, ms: (c.measures || []).filter(measureVisible) })).filter((x) => x.ms.length);
    if (!rows.length) return empty(`No sourced measure matches this theme/filter combination.${t?.summary ? " Theme summary: " + t.summary : ""}`);
    return rows.map(({ c, ms }) => `<article class="elx-candidate" style="--ec:${colorFor(c.id)}">
      <header><i></i><div><b>${esc(fullName(c))}</b><div class="elx-meta">${candidateMeta(c)}<span>${ms.length} shown · coverage only</span></div></div></header>
      ${ms.map((m) => `<details class="elx-measure"><summary>${esc(m.title)}</summary>
        <p>${esc(m.detail || "")}</p><div class="elx-src">${esc(m.kind || "measure")} · first seen ${esc(m.firstSeen || "–")} · ${sourceLink(doc, m.sourceIds)}</div>
      </details>`).join("")}</article>`).join("");
  }

  function lensPercentile(lens, value) {
    if (value == null || !lens?.values) return null;
    const vals = lens.values.filter((v) => Number.isFinite(v)).sort((a, b) => a - b);
    if (vals.length < 20) return null;
    let lo = 0, hi = vals.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (vals[mid] <= value) lo = mid + 1;
      else hi = mid;
    }
    return lo / vals.length;
  }
  function blackoutInfo() {
    const today = parisISODate();
    for (const [key, label] of [["round1", "first round"], ["round2", "second round"]]) {
      const day = doc.election?.[key];
      if (!day) continue;
      const start = addDays(day, -7);
      if (today >= start && today <= day) return { start, end: day, label };
    }
    return null;
  }

  function contextValues() {
    const cell = selectedCell;
    const mappings = (doc.themeContext || []).find((x) => x.themeKey === themeKey)?.lenses || [];
    return mappings.map((m) => {
      const lens = app.lensById.get(m.id);
      const value = lens && cell >= 0 ? lens.values?.[cell] : null;
      return { ...m, lens, value };
    });
  }
  function lensDisplay(lens, value) {
    if (value == null) return "no local data";
    if (lens?.format === "category") return lens.categories?.[value]?.name || "–";
    return fmtValue(lens?.format, value, lens?.unit);
  }
  function electionContextRows() {
    const years = [...app.lensById.keys()].map((id) => id.match(/^second_round_turnout_(\d{4})$/)?.[1]).filter(Boolean).sort();
    const year = years.at(-1);
    if (!year || selectedCell < 0) return { year, rows: [] };
    const ids = [
      `first_round_turnout_${year}`, `first_round_leader_${year}`,
      `second_round_turnout_${year}`, `second_round_macron_${year}`, `second_round_le_pen_${year}`, "second_round_macron_change",
    ];
    return { year, rows: ids.map((id) => ({ id, lens: app.lensById.get(id), value: app.lensById.get(id)?.values?.[selectedCell] })).filter((r) => r.lens) };
  }
  function drawTerritory() {
    const rows = contextValues();
    const available = rows.filter((r) => r.lens);
    const where = selectedLabel || (selectedCell >= 0 ? `hex ${selectedCell}` : null);
    const chosen = candidateId !== "all" ? byCandidate.get(candidateId) : null;
    const proposals = chosen ? (chosen.measures || []).filter((m) => m.themeKey === themeKey).slice(0, 4) : [];
    return `<div class="elx-territory"><p class="adv-note"><b>Independent local context.</b> ${where ? `Values shown for <b>${esc(where)}</b>.` : "Click a hex or city on the map to localise the values."} They do not estimate any proposal's effect.</p>
      <div class="elx-lensgrid">${available.map((r) => {
        const pct = lensPercentile(r.lens, r.value);
        return `<button type="button" class="elx-lens" data-lens="${esc(r.id)}" aria-pressed="${app.state.lens?.id === r.id}" title="Activate ${esc(r.lens.name)}">
        <span>${esc(r.lens.name)}</span><b>${r.value == null ? "no local data" : esc(fmtValue(r.lens.format, r.value, r.lens.unit))}</b>
        ${pct == null || r.value == null ? "" : `<em>higher than ${(pct * 100).toFixed(0)}% of measured hexes</em>`}</button>`;
      }).join("")}</div>
      ${available.length ? "" : empty("None of the curated lenses for this theme exists in the current catalog yet.")}
      ${(() => { const er = electionContextRows(); return er.rows.length ? `<div class="elx-bridge"><h4>Historical election results here (${esc(er.year)})</h4><div class="elx-lensgrid">${er.rows.map((r) => `<button type="button" class="elx-lens" data-lens="${esc(r.id)}" aria-pressed="${app.state.lens?.id === r.id}" title="Activate ${esc(r.lens.name)}"><span>${esc(r.lens.name)}</span><b>${esc(lensDisplay(r.lens, r.value))}</b></button>`).join("")}</div><p class="adv-note">Official commune results spatially distributed over hexes. They describe ballots cast then, not current support.</p></div>` : ""; })()}
      <div class="elx-bridge"><h4>National proposals in this theme</h4>
      ${chosen ? (proposals.length ? proposals.map((m) => `<details class="elx-measure"><summary>${esc(m.title)}</summary><p>${esc(m.detail || "")}</p><div class="elx-src">${esc(m.kind || "measure")} · ${sourceLink(doc, m.sourceIds)}</div></details>`).join("") : `<p class="adv-empty">No documented measure for ${esc(fullName(chosen))} in this theme.</p>`) : `<p class="adv-empty">Choose one candidate above to place national measures beside these local measurements. Candidate order remains alphabetical; coverage is documentation coverage only.</p>`}</div>
      <div class="adv-callout">Suggested lenses are manually curated. Candidate proposals remain national positions; no local support or impact is inferred.</div></div>`;
  }

  function drawPositions() {
    const questions = (doc.questionnaire?.questions || []).filter((q) => q.themeKey === themeKey && (candidateId === "all" || q.stances?.[candidateId]));
    if (!questions.length) return empty("No questionnaire position is documented for this filter.");
    const shownCandidates = filteredCandidates().filter((c) => questions.some((q) => q.stances?.[c.id]));
    if (!compareIds) compareIds = shownCandidates.slice(0, 4).map((c) => c.id);
    compareIds = compareIds.filter((id) => shownCandidates.some((c) => c.id === id));
    for (const c of shownCandidates) {
      if (compareIds.length) break;
      if (!compareIds.includes(c.id)) compareIds.push(c.id);
    }
    const compared = compareIds.map((id) => byCandidate.get(id)).filter(Boolean);
    const matrix = compared.length ? `<div class="elx-matrixwrap"><table class="elx-matrix"><thead><tr><th scope="col">Question</th>${compared.map((c) => `<th scope="col"><i style="background:${colorFor(c.id)}"></i>${esc(fullName(c))}</th>`).join("")}</tr></thead><tbody>
      ${questions.slice(0, 12).map((q) => `<tr><th scope="row">${esc(q.statement)}</th>${compared.map((c) => {
        const st = q.stances?.[c.id];
        const label = st ? STANCE[String(st.value)] || st.value : "—";
        return `<td class="v${st?.value ?? "x"}" title="${esc(st?.note || "No documented position")}"><b>${esc(st ? STANCE_SHORT[String(st.value)] || "0" : "—")}</b><span>${esc(label)}</span></td>`;
      }).join("")}</tr>`).join("")}</tbody></table></div>
      <p class="adv-note">Select up to four candidates for the comparison matrix. French source wording remains canonical; candidate order is alphabetical.</p>` : "";
    return `<div class="elx-compare">${shownCandidates.map((c) => `<button type="button" data-compare="${esc(c.id)}" title="Select up to four candidates for comparison" aria-pressed="${compareIds.includes(c.id)}" style="--ec:${colorFor(c.id)}"><i></i>${esc(fullName(c))}</button>`).join("")}</div>
      ${matrix}
      ${questions.slice(0, 12).map((q) => `<section class="elx-question"><h4>${esc(q.statement)}</h4>
      ${q.context ? `<p class="elx-qcontext">${esc(q.context)}</p>` : ""}
      <div class="elx-stances">${compared.map((c) => {
        const st = q.stances?.[c.id];
        if (!st) return "";
        return `<div class="elx-stance" style="--ec:${colorFor(c.id)}"><b>${esc(fullName(c))}</b><span class="v${st.value}">${esc(STANCE[String(st.value)] || st.value)}</span><p>${esc(st.note || "")}</p><div class="elx-src">${sourceLink(doc, st.sourceIds)}</div></div>`;
      }).join("")}</div></section>`).join("")}`;
  }

  function pollRows() {
    const blackout = blackoutInfo();
    let polls = [...(doc.polls || [])].sort((a, b) => String(b.fieldworkEnd).localeCompare(String(a.fieldworkEnd)));
    if (blackout) polls = polls.filter((p) => !p.publishedAt || p.publishedAt < blackout.start);
    const choices = [];
    for (const p of polls) for (const h of p.hypotheses || []) {
      const key = `${p.institute}::${h.label}`;
      if (!choices.some((x) => x.key === key)) choices.push({ key, label: `${p.institute} — ${h.label}`, institute: p.institute, hypothesis: h.label });
    }
    if (!hypothesisId && choices.length) hypothesisId = choices[0].key;
    return { polls, choices, blackout };
  }
  function pollTrend(series, candidateIds) {
    const rows = [...series].sort((a, b) => String(a.p.fieldworkEnd).localeCompare(String(b.p.fieldworkEnd)));
    if (!rows.length) return "";
    const dates = rows.map((x) => new Date(`${x.p.fieldworkEnd}T12:00:00Z`).getTime());
    const minT = Math.min(...dates), maxT = Math.max(...dates);
    const maxV = Math.max(...rows.flatMap((x) => x.h.results.map((r) => r.value)), 10) * 1.08;
    const W = 390, H = 160, L = 28, B = 22;
    const x = (t) => L + (maxT === minT ? (W - L - 8) / 2 : ((t - minT) / (maxT - minT)) * (W - L - 8));
    const y = (v) => H - B - (v / maxV) * (H - B - 12);
    const line = (cid) => {
      const pts = rows.map((xrow) => {
        const r = xrow.h.results.find((z) => z.candidateId === cid);
        return r ? [x(new Date(`${xrow.p.fieldworkEnd}T12:00:00Z`).getTime()), y(r.value), r.value] : null;
      }).filter(Boolean);
      if (!pts.length) return "";
      const path = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
      return `<path d="${path}" fill="none" stroke="${colorFor(cid)}" stroke-width="2"/>${pts.map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="2.5" fill="${colorFor(cid)}"><title>${p[2].toFixed(1)}%</title></circle>`).join("")}`;
    };
    const dateLabel = (t) => new Date(t).toLocaleDateString(undefined, { month: "short", year: "numeric" });
    return `<svg class="elx-trend" viewBox="0 0 ${W} ${H}" role="img" aria-label="Poll trend for the selected institute and hypothesis">
      <line x1="${L}" x2="${W - 6}" y1="${H - B}" y2="${H - B}" stroke="#607080"/><line x1="${L}" x2="${L}" y1="8" y2="${H - B}" stroke="#607080"/>
      <text x="4" y="${y(maxV / 1.08)}" fill="#9fb2c0" font-size="9">${maxV.toFixed(0)}%</text>
      <text x="${L}" y="${H - 6}" fill="#9fb2c0" font-size="9">${esc(dateLabel(minT))}</text><text x="${W - 8}" y="${H - 6}" text-anchor="end" fill="#9fb2c0" font-size="9">${esc(dateLabel(maxT))}</text>
      ${candidateIds.map(line).join("")}</svg>
      <div class="elx-legend">${candidateIds.map((cid) => { const c = byCandidate.get(cid); return `<span><i style="background:${colorFor(cid)}"></i>${esc(c ? fullName(c) : cid)}</span>`; }).join("")}</div>`;
  }
  function drawPolls() {
    const { polls, choices, blackout } = pollRows();
    const choice = choices.find((x) => x.key === hypothesisId) || choices[0];
    if (!choice) return empty("No polling hypothesis is available.");
    const series = polls.map((p) => ({ p, h: (p.hypotheses || []).find((h) => p.institute === choice.institute && h.label === choice.hypothesis) })).filter((x) => x.h);
    const latest = series[0];
    if (!latest) return empty("No poll matches this hypothesis.");
    const rows = [...latest.h.results].sort((a, b) => b.value - a.value).slice(0, 12);
    const max = Math.max(...rows.map((r) => r.value), 1);
    const trendCandidates = rows.slice(0, 5).map((r) => r.candidateId);
    const frozen = blackout ? `<div class="adv-callout elx-blackout"><b>Poll display frozen.</b> FranceCiv conservatively shows only surveys published before ${esc(dateFr(blackout.start))} during the week before the ${esc(blackout.label)}. Existing surveys retain fieldwork, publication, institute and notice metadata.</div>` : "";
    return `${frozen}<div class="adv-row elx-pollctl"><label class="adv-select"><span>Institute + hypothesis</span><select id="elx-hypo">${choices.map((h) => `<option value="${esc(h.key)}"${h.key === choice.key ? " selected" : ""}>${esc(h.label)}</option>`).join("")}</select></label></div>
      <p class="adv-note">Latest matching survey: <b>${esc(latest.p.institute)}</b>, fieldwork ${esc(latest.p.fieldworkStart)}–${esc(latest.p.fieldworkEnd)}, sample ${esc(latest.p.sampleSize)}. A poll is an intention at one date, not a forecast.</p>
      ${pollTrend(series, trendCandidates)}
      <p class="adv-note">${series.length} wave${series.length > 1 ? "s" : ""} for this exact institute/hypothesis label. No unlike institutes or hypotheses are averaged.</p>
      <div class="elx-pollbars">${rows.map((r) => { const c = byCandidate.get(r.candidateId); return `<div class="elx-pollrow"><span>${esc(c ? fullName(c) : r.candidateId)}</span><div><i style="width:${(r.value / max) * 100}%;background:${colorFor(r.candidateId)}"></i></div><b>${r.value.toFixed(1)}%</b></div>`; }).join("")}</div>
      ${latest.p.noticeUrl || latest.p.reportUrl ? `<div class="elx-polllinks">${latest.p.noticeUrl ? `<a href="${esc(latest.p.noticeUrl)}" target="_blank" rel="noopener">Official polling-commission notice</a>` : ""}${latest.p.noticeUrl && latest.p.reportUrl ? " · " : ""}${latest.p.reportUrl ? `<a href="${esc(latest.p.reportUrl)}" target="_blank" rel="noopener">Institute report</a>` : ""}</div>` : ""}
      <p class="adv-note">Publication of electoral polling is legally restricted immediately before and during each round; the implementation must freeze updates then.</p>`;
  }

  function drawSponsorships() {
    const sp = doc.sponsorships || {};
    if (sp.status !== "active") {
      return `<div class="elx-territory"><p class="adv-note"><b>2027 sponsorship tracking has not started.</b> The Constitutional Council will publish validated presentations during the official collection period. This module is already wired for that feed and will activate without editorial intervention.</p>
      <div class="adv-callout">Parrainages are procedural support by eligible elected officials — never voter support, polling or a forecast. The 2022 open-data file is used only as a parser/schema reference and is not presented as 2027 data.</div></div>`;
    }
    const rows = [...(sp.current || [])].sort((a, b) => a.candidate.localeCompare(b.candidate));
    return `<div class="elx-territory"><p class="adv-note">Validated sponsorships reported by the Constitutional Council. Bars show progress toward the legal 500-signature threshold; counts are procedural support by elected officials, not voter support.</p>
      <div class="elx-pollbars">${rows.map((r) => `<div class="elx-pollrow elx-sponsorow"><span>${esc(r.candidate)}</span><div><i style="width:${Math.min(100, (r.sponsorships / 500) * 100)}%"></i></div><b>${r.sponsorships}/500</b><small>${r.departments} departments/collectivities · latest ${esc(r.latestPublication || "–")}</small></div>`).join("")}</div></div>`;
  }

  function drawAgenda() {
    const events = [...(doc.agenda || []), ...(doc.campaignEvents || [])].sort((a, b) => String(a.date).localeCompare(String(b.date)));
    return `<div class="elx-agenda">${events.map((e) => `<div class="elx-event"><time>${esc(e.date || "")}</time><div><b>${esc(e.title || e.label || "Event")}</b><p>${esc(e.description || "")}</p><div class="elx-src">${sourceLink(doc, e.sourceIds)}</div></div></div>`).join("")}</div>
      <div class="adv-callout"><b>Future-ready official modes:</b> sponsorship tracking activates only when the Constitutional Council publishes validated 2027 sponsorships. Results activate only when official 2027 results exist.</div>`;
  }

  function draw() {
    themeSel.el.style.display = ["measures", "territory", "positions"].includes(tab) ? "" : "none";
    candidateSel.el.style.display = ["measures", "positions", "territory"].includes(tab) ? "" : "none";
    statusSel.el.style.display = ["measures", "positions"].includes(tab) ? "" : "none";
    search.style.display = tab === "measures" ? "" : "none";
    host.innerHTML = tab === "measures" ? drawMeasures() : tab === "territory" ? drawTerritory() : tab === "positions" ? drawPositions() : tab === "polls" ? drawPolls() : tab === "sponsorships" ? drawSponsorships() : drawAgenda();
  }
  host.addEventListener("click", (e) => {
    const b = e.target.closest("[data-lens]");
    if (b) ctx.setLens(b.dataset.lens);
    const cb = e.target.closest("[data-compare]");
    if (cb) {
      const id = cb.dataset.compare;
      if (compareIds.includes(id)) compareIds = compareIds.filter((x) => x !== id);
      else if (compareIds.length < 4) compareIds = [...compareIds, id];
      draw();
    }
  });
  host.addEventListener("change", (e) => {
    if (e.target.id === "elx-hypo") { hypothesisId = e.target.value; draw(); }
  });
  ctx.on("data", ({ name }) => { if (name === "election_2027") draw(); });
  draw();

  return {
    onMapClick(ev) {
      if (ev.cell >= 0 && (ev.city || ev.state != null)) {
        selectedCell = ev.cell;
        selectedLabel = ev.city?.name || (ev.state != null ? app.data.states?.[ev.state]?.name : null) || null;
        if (tab === "territory") draw();
      }
      return false;
    },
  };
}
