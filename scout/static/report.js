import {icon} from "./graphics.js";

export const byId = id => document.getElementById(id);
export function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}
export function button(label, action, className = "link") {
  const node = el("button", label, className);
  node.type = "button";
  node.onclick = action;
  return node;
}
const dateLabel = iso => iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-GB",
  {day: "numeric", month: "short", year: "numeric"}) : "Undated";
const percent = (n, total) => total ? Math.round(n / total * 100) + "%" : "—";
function money(value, currency, short = false) {
  if (value == null) return "—";
  if (!/^[A-Z]{3}$/.test(currency)) return currency + " " + value.toLocaleString();
  if (short && currency === "INR") return "₹" + Number((value / 100000).toFixed(2)) + "L";
  return new Intl.NumberFormat(currency === "INR" ? "en-IN" : "en-US", {
    style: "currency", currency, maximumFractionDigits: short ? 1 : 0,
    notation: short ? "compact" : "standard",
  }).format(value);
}

function box(title, meta = "") {
  const card = el("section", null, "card");
  const head = el("div", null, "card-head");
  head.append(el("h2", title));
  if (meta) head.append(el("span", meta, "muted"));
  card.append(head);
  return card;
}
function badge(value) {
  return el("span", value, "badge " + value.toLowerCase());
}
function salaryChart(brief, showRows) {
  const {salary_band: band} = brief.recommendations;
  const currency = brief.market.currency;
  const card = box("Salary distribution", currency + " / year");
  if (!band) {
    card.append(el("p", "A salary band requires five comparable pay disclosures. This sample has " +
      brief.metrics.salary_sample + ".", "muted"));
    return card;
  }
  const rows = brief.evidence.filter(row => row.annual_pay != null);
  const values = rows.map(row => row.annual_pay);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const bins = high === low ? 1 : Math.min(16, Math.ceil(Math.sqrt(rows.length) * 2));
  const width = (high - low || 1) / bins;
  const groups = Array.from({length: bins}, () => []);
  rows.forEach(row => groups[Math.min(bins - 1, Math.floor((row.annual_pay - low) / width))].push(row));
  const max = Math.max(...groups.map(group => group.length));
  const legend = el("div", null, "legend");
  legend.append(el("span", "Middle 50%"), el("span", "Other salaries"));
  const graph = el("div", null, "histogram");
  const tooltip = el("div", "", "tooltip");
  for (const [i, group] of groups.entries()) {
    const start = Math.round(low + i * width);
    const end = Math.round(low + (i + 1) * width);
    const central = group.filter(job => job.annual_pay >= band.low && job.annual_pay <= band.high).length;
    const label = money(start, currency, true) + " – " + money(end, currency, true) + " · " +
      group.length + (group.length === 1 ? " posting" : " postings");
    const bar = button("", () => showRows(group, label), "bar");
    bar.setAttribute("aria-label", label);
    bar.disabled = group.length === 0;
    const fill = el("span");
    if (central > 0) {
      const share = percent(central, group.length);
      fill.style.background = "linear-gradient(to top, #19876e " + share + ", #c5ded8 " + share + ")";
    }
    fill.style.height = group.length / max * 100 + "%";
    bar.append(fill);
    bar.onfocus = bar.onmouseenter = () => {
      tooltip.textContent = label;
      tooltip.style.left = Math.max(20, Math.min(80, (i + .5) * 100 / bins)) + "%";
    };
    bar.onblur = bar.onmouseleave = () => { tooltip.textContent = ""; };
    graph.append(bar);
  }
  graph.append(tooltip);
  const scale = el("div", null, "axis");
  for (const part of high === low ? [0] : [0, .25, .5, .75, 1]) {
    scale.append(el("span", money(low + (high - low) * part, currency, true)));
  }
  const foot = el("div", null, "quartiles");
  for (const [label, value] of [["25th percentile", band.low], ["Median", band.median], ["75th percentile", band.high]]) {
    const item = el("div");
    item.append(el("small", label), el("strong", money(value, currency)));
    foot.append(item);
  }
  card.append(legend, graph, scale, foot);
  return card;
}
function rankings(brief, showRows, skills) {
  const data = skills ? brief.metrics.skills : brief.metrics.employers;
  const card = box(skills ? "Most requested skills" : "Top employers", skills ? "Share of postings" : "Postings");
  if (!data.length) {
    card.append(el("p", "No supporting records in this sample.", "muted"));
    return card;
  }
  const items = el("div", null, skills ? "skills" : "employers");
  const more = button("", () => render(!expanded));
  let expanded = false;
  function render(all) {
    expanded = all;
    items.replaceChildren();
    for (const item of data.slice(0, all ? data.length : 5)) {
      const rows = brief.evidence.filter(row => skills
        ? row.skills.includes(item.name) : (row.employer_group || row.company) === item.name);
      const row = button("", () => showRows(rows, item.name), "ranking");
      const fraction = percent(item.postings, brief.evidence.length);
      if (skills) {
        const track = el("div", null, "track");
        const fill = el("div");
        fill.style.width = fraction;
        track.append(fill);
        row.append(el("span", item.name), track, el("b", fraction), el("small", item.postings));
      } else {
        row.append(el("span", item.name[0], "initial"), el("span", item.name), el("b", item.postings), icon("arrowUp"));
      }
      row.title = "View " + rows.length + " supporting postings";
      items.append(row);
    }
    more.textContent = all ? "Show top five" : "View all " + (skills ? "skills" : "employers");
    more.append(icon("arrow"));
  }
  render(false);
  card.append(items);
  if (data.length > 5) card.append(more);
  return card;
}

function overview(brief, showRows) {
  const grid = el("div", null, "overview");
  const rec = brief.recommendations;
  const action = box("Hiring recommendation");
  const title = el("div", null, "recommend");
  title.append(el("small", "Suggested title"), el("strong", rec.title));
  const pay = el("div", null, "recommend");
  const band = rec.salary_band;
  pay.append(el("small", "Suggested annual band"), el("strong", band
    ? money(band.low, band.currency) + " – " + money(band.high, band.currency) : "Insufficient pay data"));
  action.append(title, pay);
  if (band) {
    const hint = band.sample_size < 10 ? " Treat this range as preliminary." : "";
    action.append(el("p", "Based on " + band.sample_size + " comparable salaries." + hint, "muted"));
  }
  if (rec.skills.length) action.append(el("p", "Lead the job description with " +
    new Intl.ListFormat("en").format(rec.skills) + "."));
  action.append(el("p", brief.outlook.reason, "muted"));
  const findings = box("Evidence behind the brief", "Confidence · Count");
  findings.classList.add("full");
  findings.append(el("p", brief.summary, "muted"));
  brief.insights.forEach(item => {
    const ids = new Set(item.evidence_ids);
    const row = button("", () => showRows(brief.evidence.filter(job => ids.has(job.id)), item.finding), "insight");
    row.append(el("span", item.finding), badge(item.confidence), el("b", item.postings), icon("arrowUp"));
    findings.append(row);
  });
  grid.append(salaryChart(brief, showRows), rankings(brief, showRows, true),
    action, rankings(brief, showRows, false), findings);
  return grid;
}

function postings(brief, rows, label, clear) {
  const card = box(label || "All postings");
  const tools = el("div", null, "table-tools");
  const search = el("input");
  search.type = "search";
  search.placeholder = "Search titles, employers or skills";
  search.setAttribute("aria-label", search.placeholder);
  const count = el("span", "", "muted");
  tools.append(search, count);
  if (label) tools.append(button("Clear filter", clear));
  const matches = el("div");
  function filter() {
    const query = search.value.trim().toLowerCase();
    const selected = rows.filter(row =>
      [row.company, row.title, row.location, row.id, ...row.skills].join(" ").toLowerCase().includes(query));
    matches.replaceChildren();
    count.textContent = selected.length + (selected.length === 1 ? " posting" : " postings");
    for (const job of selected) {
      const details = el("details", null, "listing");
      const summary = el("summary");
      const name = el("div");
      name.append(el("strong", job.title), el("small", (job.company || "Unnamed employer") + " · " + job.location));
      summary.append(name, el("span", dateLabel(job.date)), el("b", money(job.annual_pay, brief.market.currency)), icon("chevron"));
      details.append(summary, el("p", job.description || "No description supplied."),
        el("p", "Matched skills · " + (job.skills.join(", ") || "None identified"), "muted"));
      const raw = [job.salary_min, job.salary_max].filter(v => v != null).join(" – ");
      if (raw) details.append(el("p", (job.salary_predicted ? "Estimated" : "Listed") + " pay · " +
        job.salary_currency + " " + raw + " / " + job.salary_period, "muted"));
      details.append(el("small", job.id));
      if (brief.run_notes.mode === "live") {
        const attribution = el("a", "Adzuna", "attribution");
        Object.assign(attribution, {href: "https://www.adzuna.co.uk/", target: "_blank", rel: "noopener noreferrer"});
        details.append(attribution);
      }
      if (job.url && /^https?:\/\//i.test(job.url)) {
        const a = el("a", "Open posting ↗");
        Object.assign(a, {href: job.url, target: "_blank", rel: "noopener noreferrer"});
        details.append(a);
      }
      matches.append(details);
    }
    if (!selected.length) matches.append(el("p", "No matching postings.", "muted"));
  }
  search.oninput = filter;
  filter();
  card.append(tools, matches);
  return card;
}

function notes(brief) {
  const run = brief.run_notes;
  const grid = el("div", null, "overview");
  const plan = box("Search plan", run.plan_review);
  const questions = box("Clarifications");
  if (!run.clarifications.length) questions.append(el("p", "The original request was specific enough to run."));
  for (const item of run.clarifications) {
    questions.append(el("p", item.question, "muted"), el("strong", item.answer || "No answer"));
  }
  plan.append(el("p", run.plan.titles.join(" · ")),
    el("p", "Target " + run.plan.target + " postings · Minimum " + run.plan.minimum + " · Final window " + run.plan.days + " days"),
    el("p", "Expansions " + run.retries + " · Analysis batches " + run.batches, "muted"));
  const log = box("Search log", run.source);
  log.classList.add("full");
  for (const search of run.searches) {
    const q = search.query;
    const line = el("div", null, "log");
    line.append(el("strong", q.title), el("span", q.location + " · " + q.days + " days · Page " + q.page),
      el("span", search.issue || search.returned + " returned" + (search.cached ? " · Cached" : "")));
    log.append(line);
  }
  const assumptions = box("Method and limitations");
  assumptions.classList.add("full");
  for (const item of run.assumptions) assumptions.append(el("p", item));
  grid.append(plan, questions, log, assumptions);
  return grid;
}

export function display(brief, snapshot = false) {
  const {market, metrics, recommendations, run_notes: run, evidence} = brief;
  const count = evidence.length;
  byId("role").textContent = market.role;
  const source = byId("source");
  source.textContent = "Demo data";
  if (run.mode === "live") {
    const link = el("a", "The Adzuna API");
    Object.assign(link, {href: "https://www.adzuna.co.uk/", target: "_blank", rel: "noopener noreferrer"});
    source.replaceChildren(...(snapshot ? ["Saved · "] : []), link);
  }
  const country = new Intl.DisplayNames(["en"], {type: "region"}).of(market.country.toUpperCase());
  const place = market.location.includes(",") || market.location.toLowerCase() === country.toLowerCase()
    ? market.location : market.location + ", " + country;
  const location = el("span", place);
  location.prepend(icon("pin"));
  const range = el("span", "Last " + run.plan.days + " days");
  range.prepend(icon("calendar"));
  byId("metadata").replaceChildren(location, range);
  byId("asof").textContent = "As of " + dateLabel(run.as_of);
  byId("count").textContent = count;
  const content = byId("content");
  function switchTab(tab, rows = evidence, label = "") {
    for (const item of document.querySelectorAll("[data-tab]")) {
      if (item.dataset.tab === tab) item.setAttribute("aria-current", "page");
      else item.removeAttribute("aria-current");
    }
    if (tab === "overview") content.replaceChildren(overview(brief, showRows));
    if (tab === "evidence") content.replaceChildren(postings(brief, rows, label, () => switchTab("evidence")));
    if (tab === "notes") content.replaceChildren(notes(brief));
  }
  function showRows(rows, label) {
    switchTab("evidence", rows, label);
    document.querySelector(".tabs").scrollIntoView({block: "start"});
  }
  for (const tab of document.querySelectorAll("[data-tab]")) tab.onclick = () => switchTab(tab.dataset.tab);
  const stats = document.querySelector(".stats");
  stats.replaceChildren();
  const band = recommendations.salary_band;
  const leaders = metrics.employers;
  const figures = [
    ["bag", "Matching postings", count, metrics.recent + " in the last 14 days"],
    ["wallet", "Median annual pay", money(band?.median, market.currency), percent(metrics.disclosed, count) + " disclosed pay"],
    ["building", "Hiring employers", metrics.employer_count, leaders.length ? leaders[0].name + " leads" : "No named employers"],
    ["pulse", "Hiring outlook", count ? brief.outlook.label : "Inconclusive", count < 10 ? "Limited evidence" : "Based on posting activity"],
  ];
  for (const [symbol, label, value, hint] of figures) {
    const card = el("div", null, "metric");
    const heading = el("div", label);
    heading.prepend(icon(symbol));
    card.append(heading, el("strong", value), el("small", hint));
    stats.append(card);
  }
  switchTab("overview");
  const failure = run.searches.find(item => item.issue);
  if (failure || !count) {
    byId("error").textContent = failure ? failure.issue + " Results may be incomplete." :
      run.mode === "demo" ? "No fixture matched. Try Data Analyst in Bangalore or Software Engineer in Austin." :
      "No matches found. Broaden the search or check the location.";
    byId("error").hidden = false;
  }
}
