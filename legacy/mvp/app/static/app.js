/* KHALED Strategic OSINT — dashboard (vanilla JS, no inline handlers; all data rendered via textContent). */
"use strict";
const I18N = {
  en: {brand:"KHALED STRATEGIC OSINT",connect:"Connect",nav_dashboard:"Executive Dashboard",nav_new:"New Investigation",nav_projects:"Research Projects",
    nav_agents:"Agent Activity Monitor",nav_map:"Global Intelligence Map",nav_entities:"Entity Profiles",nav_graph:"Network Graph",nav_timeline:"Event Timeline",
    nav_narratives:"Narrative Intelligence",nav_evidence:"Evidence & Sources",nav_risk:"Strategic Risk",nav_reports:"Intelligence Reports",nav_kb:"Knowledge Base",
    nav_settings:"Settings & Integrations",noinv:"Select or create an investigation first.",notoken:"Enter your API token (see README: data/admin_token) and press Connect.",
    title:"Title",query:"Query / research question",subject:"Subject type",query_ar:"Arabic query (optional)",langs:"Languages",urls:"Specific URLs (one per line)",
    maxs:"Max sources",horizon:"Forecast horizon (days)",approval:"Require approval before external collection",counter:"Red-team counter-search",create:"Create & run",
    search:"Search",run:"Re-run",del:"Delete",approve:"Approve",reject:"Reject",gen:"Generate reports",upload:"Upload document"},
  ar: {brand:"منصة خالد للاستخبارات الاستراتيجية مفتوحة المصدر",connect:"اتصال",nav_dashboard:"لوحة القيادة التنفيذية",nav_new:"تحقيق جديد",nav_projects:"مشاريع البحث",
    nav_agents:"مراقبة نشاط الوكلاء",nav_map:"الخريطة الاستخبارية",nav_entities:"ملفات الكيانات",nav_graph:"شبكة العلاقات",nav_timeline:"الخط الزمني للأحداث",
    nav_narratives:"تحليل السرديات",nav_evidence:"الأدلة والمصادر",nav_risk:"المخاطر الاستراتيجية",nav_reports:"التقارير الاستخبارية",nav_kb:"قاعدة المعرفة",
    nav_settings:"الإعدادات والتكاملات",noinv:"اختر تحقيقاً أو أنشئ تحقيقاً جديداً أولاً.",notoken:"أدخل رمز الوصول (انظر README: data/admin_token) ثم اضغط اتصال.",
    title:"العنوان",query:"الاستعلام / سؤال البحث",subject:"نوع الموضوع",query_ar:"استعلام بالعربية (اختياري)",langs:"اللغات",urls:"روابط محددة (رابط في كل سطر)",
    maxs:"الحد الأقصى للمصادر",horizon:"أفق التوقع (أيام)",approval:"طلب موافقة قبل الجمع الخارجي",counter:"بحث مضاد (الفريق الأحمر)",create:"إنشاء وتشغيل",
    search:"بحث",run:"إعادة التشغيل",del:"حذف",approve:"موافقة",reject:"رفض",gen:"توليد التقارير",upload:"رفع مستند"}
};
const LABEL = {en:{verified_fact:"VERIFIED FACT",reported_claim:"REPORTED CLAIM",contested:"CONTESTED",assessment:"ASSESSMENT",hypothesis:"HYPOTHESIS",unknown:"UNKNOWN"},
  ar:{verified_fact:"حقيقة مؤكدة",reported_claim:"ادعاء منقول",contested:"متنازع عليه",assessment:"تقييم",hypothesis:"فرضية",unknown:"غير معروف"}};
const S = {token: localStorage.getItem("kosint_token") || "", lang: localStorage.getItem("kosint_lang") || "en", inv: +localStorage.getItem("kosint_inv") || null, view: "dashboard", timer: null};
const $ = (s) => document.querySelector(s);
const t = (k) => (I18N[S.lang][k] || I18N.en[k] || k);

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v; else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "href") { if (/^(https?:|#|\/)/.test(v)) el.setAttribute("href", v); } else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return el;
}
const badge = (v, cls) => h("span", {class: "badge " + (cls || v)}, (LABEL[S.lang][v] || v || "—"));
const ext = (url, text) => url ? h("a", {href: url, target: "_blank", rel: "noopener noreferrer"}, text || url) : h("span", {class: "muted"}, text || "—");
const toast = (m) => { const e = $("#toast"); e.textContent = m; e.style.display = "block"; clearTimeout(e._t); e._t = setTimeout(() => e.style.display = "none", 5000); };
const fmt = (d) => d ? String(d).replace("T", " ").slice(0, 16) : "—";

async function api(path, opts = {}) {
  const r = await fetch(path, {...opts, headers: {...(opts.body && !(opts.body instanceof FormData) ? {"Content-Type": "application/json"} : {}), Authorization: "Bearer " + S.token, ...(opts.headers || {})}});
  if (!r.ok) { let d; try { d = (await r.json()).detail; } catch { d = r.statusText; } throw new Error(`${r.status}: ${typeof d === "string" ? d : JSON.stringify(d)}`); }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r;
}

function table(cols, data, onRow) {
  return h("table", {}, h("thead", {}, h("tr", {}, cols.map(c => h("th", {}, c[0])))),
    h("tbody", {}, data.map(d => h("tr", {class: onRow ? "click" : "", onclick: onRow ? () => onRow(d) : null}, cols.map(c => h("td", {}, c[1](d)))))));
}
const needInv = () => { if (!S.inv) { render(h("div", {class: "card"}, t("noinv"))); return true; } return false; };
const render = (...nodes) => { const v = $("#view"); v.replaceChildren(...nodes); };
const card = (title, ...kids) => h("div", {class: "card"}, title ? h("h2", {}, title) : null, ...kids);

/* ---------------- views ---------------- */
const VIEWS = {
  async dashboard() {
    const d = await api("/api/dashboard");
    const c = d.counts;
    const k = (l, v) => h("div", {class: "card kpi"}, h("div", {class: "v"}, v), h("div", {class: "l"}, l));
    render(h("h1", {}, t("nav_dashboard")),
      h("div", {class: "grid"}, k("Investigations", c.investigations), k("Sources", c.sources), k("Entities", c.entities), k("Claims", c.claims),
        k("Verified facts", c.verified), k("Contested", c.contested), k("Events", c.events), k("Reports", c.reports), k("Pending approvals", c.pending_approvals)),
      h("div", {class: "two"},
        card("Recent investigations", table([["#", x => x.id], ["Title", x => x.title], ["Status", x => badge(x.status)], ["Updated", x => fmt(x.updated_at)]], d.recent, x => selectInv(x.id, "projects"))),
        card("Top entities (all investigations)", table([["Entity", x => x.name], ["Type", x => x.type], ["Docs", x => x.docs]], d.top_entities))),
      h("div", {class: "two"},
        card("Latest agent activity", table([["Inv", x => x.investigation_id], ["Agent", x => x.agent], ["Status", x => badge(x.status)], ["Summary", x => x.summary]], d.agent_activity)),
        card("Latest risk picture", table([["Risk", x => x.title], ["Score", x => JSON.parse(x.payload).risk_score]], d.risks.sort((a, b) => JSON.parse(b.payload).risk_score - JSON.parse(a.payload).risk_score)),
          h("p", {class: "muted"}, "LLM: " + (d.llm.active ? `${d.llm.provider}/${d.llm.model}` : "inactive — rule-based mode")))));
  },

  async new() {
    const f = h("form", {},
      h("div", {class: "row"}, h("label", {}, t("title"), h("input", {name: "title", required: true, minlength: 3, value: "Gulf security: Iran–Saudi dynamics"})),
        h("label", {}, t("subject"), h("select", {name: "subject_type"}, ["topic", "country", "person", "organization", "company", "event", "policy"].map(x => h("option", {}, x))))),
      h("div", {class: "row"}, h("label", {}, t("query"), h("input", {name: "query", required: true, value: "Iran Saudi Arabia"})),
        h("label", {}, t("query_ar"), h("input", {name: "query_ar", dir: "rtl", placeholder: "إيران السعودية"}))),
      h("div", {class: "row"}, h("label", {}, t("urls"), h("textarea", {name: "urls", placeholder: "https://..."}))),
      h("div", {class: "row"}, h("label", {}, t("maxs"), h("input", {name: "max_sources", type: "number", min: 3, max: 80, value: 30})),
        h("label", {}, t("horizon"), h("input", {name: "horizon_days", type: "number", min: 1, max: 365, value: 30})),
        h("label", {}, t("langs"), h("select", {name: "languages"}, h("option", {value: "en"}, "English"), h("option", {value: "en,ar"}, "English + العربية"), h("option", {value: "ar"}, "العربية")))),
      h("div", {class: "row"}, h("label", {class: "chk"}, h("input", {type: "checkbox", name: "counter_search", checked: true}), " ", t("counter")),
        h("label", {class: "chk"}, h("input", {type: "checkbox", name: "require_approval"}), " ", t("approval"))),
      h("button", {type: "submit"}, t("create")));
    f.addEventListener("submit", async (e) => {
      e.preventDefault(); const fd = new FormData(f); const btn = f.querySelector("button"); btn.disabled = true;
      const body = {title: fd.get("title"), query: fd.get("query"), subject_type: fd.get("subject_type"), max_sources: +fd.get("max_sources"), horizon_days: +fd.get("horizon_days"),
        languages: fd.get("languages").split(","), counter_search: !!fd.get("counter_search"), require_approval: !!fd.get("require_approval"),
        urls: fd.get("urls").split(/\s+/).filter(Boolean)};
      if (fd.get("query_ar")) body.query_ar = fd.get("query_ar");
      try { const r = await api("/api/investigations", {method: "POST", body: JSON.stringify(body)}); toast(`Investigation #${r.id}: ${r.state}`); await loadInvs(); selectInv(r.id, "agents"); }
      catch (err) { toast(err.message); } finally { btn.disabled = false; }
    });
    render(h("h1", {}, t("nav_new")), card(null, f),
      card("Collection policy", h("p", {class: "muted"}, "Live collectors: Bing News RSS, curated RSS (BBC, Al Jazeera, NYT, BBC Arabic, Al Jazeera Arabic), ddgs news, GDELT; Wikipedia/Brave/SearXNG when configured. robots.txt is respected; every source is stored with URL, publisher, published and retrieved timestamps and a content hash.")));
  },

  async projects() {
    const list = await api("/api/investigations");
    const nodes = [h("h1", {}, t("nav_projects")), card(null, table([["#", x => x.id], ["Title", x => x.title], ["Query", x => x.query], ["Status", x => badge(x.status)],
      ["Sources", x => x.sources], ["Claims", x => x.claims], ["Created", x => fmt(x.created_at)]], list, x => selectInv(x.id, "projects")))];
    if (S.inv) {
      const inv = await api(`/api/investigations/${S.inv}`);
      const up = h("input", {type: "file", accept: ".pdf,.docx,.txt,.md,.csv,.json,.html,.htm"});
      const btns = h("div", {class: "filters"},
        h("button", {onclick: async () => { toast((await api(`/api/investigations/${S.inv}/run`, {method: "POST"})).state); }}, t("run")),
        h("button", {class: "ghost", onclick: async () => { if (confirm("Delete investigation? (sources stay in knowledge base)")) { await api(`/api/investigations/${S.inv}`, {method: "DELETE"}); S.inv = null; await loadInvs(); go("projects"); } }}, t("del")),
        up, h("button", {class: "ghost", onclick: async () => { if (!up.files[0]) return; const fd = new FormData(); fd.append("file", up.files[0]);
          try { const r = await api(`/api/investigations/${S.inv}/upload`, {method: "POST", body: fd}); toast(`Source #${r.source_id} (${r.chars} chars) added — re-run to analyse`); } catch (e) { toast(e.message); } }}, t("upload")));
      const appr = inv.approvals.filter(a => a.status === "pending").map(a => card("Approval required: " + a.action, h("p", {}, a.reason), h("pre", {}, JSON.stringify(a.detail, null, 1).slice(0, 1500)),
        h("button", {onclick: () => decide(a.id, "approved")}, t("approve")), " ", h("button", {class: "ghost", onclick: () => decide(a.id, "rejected")}, t("reject"))));
      nodes.push(card(`#${inv.id} · ${inv.title}`, h("p", {}, badge(inv.status), " ", inv.query, " · ", JSON.stringify(inv.counts)), inv.error ? h("p", {class: "failed"}, inv.error) : null, btns,
        h("h2", {}, "Investigation plan"), table([["Query", x => x.q], ["Lang", x => x.lang], ["Purpose", x => x.purpose]], inv.plan.queries || [])), ...appr);
    }
    render(...nodes);
  },

  async agents() {
    if (needInv()) return;
    const inv = await api(`/api/investigations/${S.inv}`);
    render(h("h1", {}, t("nav_agents"), " — #", inv.id, " ", badge(inv.status)),
      card(null, table([["Agent", x => x.agent], ["Depends on", x => x.depends_on.join(", ")], ["Status", x => badge(x.status)], ["Started", x => fmt(x.started_at)], ["Finished", x => fmt(x.finished_at)],
        ["Summary", x => x.summary || x.error || ""], ["Self-evaluation", x => x.evaluation && x.evaluation.checks ? h("span", {}, badge(x.evaluation.passed ? "passed" : "failed"), " ",
          x.evaluation.checks.map(c => `${c.passed ? "✓" : "✗"} ${c.check}`).join(" · ")) : "—"]], inv.runs, r => showRun(r))), h("div", {id: "runDetail"}));
    if (["running", "created"].includes(inv.status)) S.timer = setTimeout(() => S.view === "agents" && VIEWS.agents(), 3000);
  },

  async map() {
    if (needInv()) return;
    const pts = await api(`/api/investigations/${S.inv}/map`);
    render(h("h1", {}, t("nav_map")), h("div", {id: "map"}), h("p", {class: "muted"}, "Marker size = number of documents mentioning the place/actor (gazetteer coordinates; country markers at approximate centroids). Base map tiles © OpenStreetMap contributors (requires internet in your browser)."));
    const m = L.map("map", {worldCopyJump: true}).setView([27, 45], 4);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 10, attribution: "© OpenStreetMap"}).addTo(m);
    const max = Math.max(1, ...pts.map(p => p.docs));
    pts.forEach(p => { const pop = document.createElement("div"); pop.append(h("b", {}, p.name), h("br"), `${p.type} · ${p.docs} docs · ${p.mentions} mentions`);
      L.circleMarker([p.lat, p.lon], {radius: 5 + 20 * p.docs / max, color: "#4ea1ff", fillOpacity: .45}).bindPopup(pop).addTo(m); });
  },

  async entities(eid) {
    if (needInv()) return;
    const list = await api(`/api/investigations/${S.inv}/entities`);
    const q = h("input", {placeholder: "filter…"}); const typeSel = h("select", {}, h("option", {value: ""}, "all types"), [...new Set(list.map(e => e.type))].map(x => h("option", {}, x)));
    const box = h("div"); const detail = h("div");
    const draw = () => box.replaceChildren(table([["Entity", x => x.name], ["Type", x => x.type], ["Docs", x => x.docs], ["Mentions", x => x.mentions], ["Origin", x => x.origin]],
      list.filter(e => (!typeSel.value || e.type === typeSel.value) && e.name.toLowerCase().includes(q.value.toLowerCase())).slice(0, 200), e => profile(e.id)));
    const profile = async (id) => { const e = await api(`/api/entities/${id}?investigation_id=${S.inv}`);
      detail.replaceChildren(card(`${e.canonical_name} · ${e.type}`, h("p", {class: "muted"}, "Aliases: ", e.aliases.join(", ") || "—", " · Appears in investigations: ", e.investigations.map(i => `#${i.id}`).join(", ")),
        h("h2", {}, "Documented relationships"), table([["From", x => x.src], ["Type", x => x.rel_type], ["To", x => x.dst], ["Status", x => badge(x.verification_status)], ["Evidence", x => h("div", {}, h("div", {class: "excerpt"}, x.excerpt), `[S${x.source_id}]`)]], e.relationships.slice(0, 40)),
        h("h2", {}, "Mentions (verbatim)"), ...e.mentions.slice(0, 25).map(m => h("div", {class: "excerpt"}, m.sentence, " — ", ext(m.url, m.publisher || "source"), ` [S${m.source_id}] · ${m.method}`)))); };
    q.addEventListener("input", draw); typeSel.addEventListener("change", draw); draw();
    render(h("h1", {}, t("nav_entities")), h("div", {class: "filters"}, q, typeSel), h("div", {class: "two"}, card(null, box), detail));
    if (eid) profile(eid);
  },

  async graph() {
    if (needInv()) return;
    const co = h("input", {type: "checkbox", checked: true}); const info = h("div", {class: "card"}, "Click an edge to see its evidence.");
    render(h("h1", {}, t("nav_graph")), h("div", {class: "filters"}, h("label", {class: "chk"}, co, " include co-occurrence links (dashed — not evidence of a relationship)")), h("div", {id: "graph"}), info);
    const draw = async () => {
      const g = await api(`/api/investigations/${S.inv}/graph?include_cooccurrence=${co.checked}`);
      const colors = {country: "#4ea1ff", person: "#ffd166", armed_group: "#ff5c6c", military: "#ff8c42", government_body: "#06d6a0", intergovernmental: "#9b8cff", media: "#aaaaaa", organization: "#7bdff2", location: "#8ac926"};
      const nodes = new vis.DataSet(g.nodes.map(n => ({id: n.id, label: n.label, value: n.docs, color: colors[n.type] || "#cccccc", font: {color: "#dfe6f5"}, title: `${n.type} · ${n.docs} docs`})));
      const edges = new vis.DataSet(g.edges.map(e => ({id: e.id, from: e.src_entity_id, to: e.dst_entity_id, arrows: e.rel_type === "CO_MENTIONED" ? "" : "to", dashes: e.rel_type === "CO_MENTIONED",
        label: e.rel_type === "CO_MENTIONED" ? "" : e.rel_type, font: {size: 9, color: "#8d9bbb", strokeWidth: 0}, color: {color: e.rel_type === "CO_MENTIONED" ? "#3a4870" : (e.verification_status === "corroborated" ? "#2ecc71" : "#f5a623")}})));
      const net = new vis.Network($("#graph"), {nodes, edges}, {physics: {stabilization: {iterations: 200}, barnesHut: {springLength: 160}}, nodes: {shape: "dot", scaling: {min: 8, max: 40}}, interaction: {hover: true}});
      net.on("click", (p) => { if (p.edges.length && !p.nodes.length) { const e = g.edges.find(x => x.id === p.edges[0]);
        info.replaceChildren(h("b", {}, e.rel_type), " ", badge(e.verification_status), " ", e.confidence, " · ", e.event_date || "", h("div", {class: "excerpt"}, e.excerpt), `[S${e.source_id}]`); }
        else if (p.nodes.length) go("entities", p.nodes[0]); });
    };
    co.addEventListener("change", draw); draw();
  },

  async timeline() {
    if (needInv()) return;
    const d = await api(`/api/investigations/${S.inv}/timeline`);
    const series = d.trend.series || []; const max = Math.max(1, ...series.map(s => s.events));
    const typeSel = h("select", {}, h("option", {value: ""}, "all event types"), [...new Set(d.events.map(e => e.event_type))].map(x => h("option", {}, x)));
    const exact = h("input", {type: "checkbox"}); const box = h("div");
    const draw = () => box.replaceChildren(table([["Date", x => h("span", {}, x.event_date || "?", x.date_precision === "publication_proxy" ? h("span", {class: "muted"}, " (pub. date)") : "")],
      ["Type", x => x.event_type], ["Score", x => x.cooperation_score], ["Event (verbatim)", x => h("div", {class: "excerpt"}, x.description)], ["Source", x => h("span", {}, ext(x.url, x.publisher), ` [S${x.source_id}]`, x.also_reported_by.length ? ` +${x.also_reported_by.length}` : "")]],
      d.events.filter(e => (!typeSel.value || e.event_type === typeSel.value) && (!exact.checked || e.date_precision === "day"))));
    typeSel.addEventListener("change", draw); exact.addEventListener("change", draw); draw();
    render(h("h1", {}, t("nav_timeline")),
      card("Daily cooperation (+) / conflict (−) index", table([["Day", x => x.date], ["Events", x => h("div", {class: "bar"}, h("i", {style: `width:${100 * x.events / max}%`}))], ["Mean score", x => x.mean_cooperation], ["Conflict events", x => x.conflict_events]], series.slice(-30)),
        h("p", {class: "muted"}, d.trend.caveat || "")),
      h("div", {class: "filters"}, typeSel, h("label", {class: "chk"}, exact, " exact dates only")), card(null, box));
  },

  async narratives() {
    if (needInv()) return;
    const [n, f] = await Promise.all([api(`/api/investigations/${S.inv}/findings?kind=narrative`), api(`/api/investigations/${S.inv}/findings?kind=framing`)]);
    render(h("h1", {}, t("nav_narratives")), h("p", {class: "muted"}, n[0]?.payload.caveat || ""),
      ...n.map(x => card(x.title, h("p", {}, `${x.payload.source_ids.length} sources · ${x.payload.independent_origins} origins · first seen: ${x.payload.first_seen} · span ${x.payload.span_hours ?? "?"} h · frames: ${JSON.stringify(x.payload.frames)}`),
        table([["Published", y => fmt(y.published_at)], ["Publisher", y => y.publisher], ["Affiliation", y => y.affiliation || "—"], ["Title", y => y.title], ["", y => `[S${y.source_id}]`]], x.payload.propagation),
        x.payload.coordination_indicators.length ? h("p", {class: "warn"}, "Coordination indicators (not attribution): " + JSON.stringify(x.payload.coordination_indicators)) : null)),
      f[0] ? card("Framing by outlet affiliation", table([["Affiliation", x => x[0]], ["Sources", x => x[1].sources], ["Frames", x => JSON.stringify(x[1].frames)]], Object.entries(f[0].payload.by_affiliation))) : "");
  },

  async evidence() {
    if (needInv()) return;
    const [claims, srcs] = await Promise.all([api(`/api/investigations/${S.inv}/claims`), api(`/api/investigations/${S.inv}/sources`)]);
    const sel = h("select", {}, h("option", {value: ""}, "all labels"), ["verified_fact", "reported_claim", "contested"].map(x => h("option", {value: x}, LABEL[S.lang][x])));
    const q = h("input", {placeholder: "filter claims…"}); const box = h("div");
    const draw = () => box.replaceChildren(...claims.filter(c => (!sel.value || c.epistemic_label === sel.value) && c.text.toLowerCase().includes(q.value.toLowerCase())).slice(0, 150).map(c =>
      h("div", {class: "card"}, h("div", {}, badge(c.epistemic_label), " ", badge(c.verification_status), ` ${c.confidence} confidence · ${c.independent_sources} independent origin(s) · ${c.claim_key} · quality: ${c.evidence_quality}`),
        h("div", {class: "excerpt"}, c.text), h("div", {class: "muted"}, ext(c.url, c.publisher), ` [S${c.source_id}] grade ${c.reliability} · origin ${c.origin_group} · published ${fmt(c.published_at)} · retrieved ${fmt(c.retrieved_at)}`),
        c.supporting.length ? h("details", {}, h("summary", {}, `Supporting (${c.supporting.length})`), ...c.supporting.slice(0, 6).map(e => h("div", {class: "excerpt"}, e.excerpt, " — ", ext(e.url, e.publisher), ` [S${e.source_id}] sim ${e.similarity}`))) : null,
        c.contradicting.length ? h("details", {open: true}, h("summary", {class: "contested"}, `Contradicting (${c.contradicting.length})`), ...c.contradicting.map(e => h("div", {class: "excerpt"}, e.excerpt, " — ", ext(e.url, e.publisher), ` [S${e.source_id}] · ${e.reason}`))) : null,
        c.outstanding_questions.length ? h("ul", {class: "muted"}, c.outstanding_questions.map(x => h("li", {}, x))) : null)));
    sel.addEventListener("change", draw); q.addEventListener("input", draw); draw();
    render(h("h1", {}, t("nav_evidence")), h("div", {class: "filters"}, sel, q), box,
      card(`Sources (${srcs.length})`, table([["S#", x => `S${x.id}`], ["Publisher", x => x.publisher], ["Title", x => ext(x.url, x.title)], ["Grade", x => x.reliability], ["Type", x => x.source_type],
        ["Published", x => fmt(x.published_at)], ["Retrieved", x => fmt(x.retrieved_at)], ["Origin", x => x.origin_group], ["Provenance", x => x.provenance], ["Flags", x => x.flags.join(", ")]], srcs)));
  },

  async risk() {
    if (needInv()) return;
    const f = await api(`/api/investigations/${S.inv}/findings`);
    const by = (k) => f.filter(x => x.kind === k);
    const risks = by("risk").sort((a, b) => b.payload.risk_score - a.payload.risk_score);
    const col = (s) => s >= 16 ? "#ff5c6c" : s >= 9 ? "#f5a623" : "#2ecc71";
    render(h("h1", {}, t("nav_risk")),
      card("Competing hypotheses (ACH)", table([["H", x => x.payload.id], ["Statement", x => x.payload.statement], ["Rank", x => x.payload.rank], ["Weighted inconsistency", x => x.payload.weighted_inconsistency],
        ["Likelihood", x => x.payload.likelihood], ["Confidence", x => badge(x.confidence, "hypothesis")], ["Invalidated if", x => x.payload.invalidation_conditions]], by("hypothesis").sort((a, b) => a.payload.rank - b.payload.rank))),
      card("Risk matrix", table([["Risk", x => x.title], ["Likelihood", x => x.payload.likelihood_1_5], ["Impact", x => x.payload.impact_1_5], ["Score", x => h("span", {class: "risk-cell", style: `background:${col(x.payload.risk_score)}`}, x.payload.risk_score)],
        ["Evidence", x => x.payload.evidence_source_ids.slice(0, 6).map(i => `S${i}`).join(" ")]], risks), h("p", {class: "muted"}, risks[0]?.payload.caveat || "")),
      h("div", {class: "two"}, card("Scenarios", table([["H", x => x.payload.hypothesis], ["Scenario", x => x.payload.narrative], ["Likelihood", x => x.payload.likelihood]], by("scenario"))),
        card("Indicators & warnings", table([["H", x => x.payload.hypothesis], ["Indicator", x => x.title]], by("indicator")))),
      card("Red team challenges", table([["Severity", x => badge(x.payload.severity, x.payload.severity === "high" ? "high" : "pending")], ["Challenge", x => x.title], ["Detail", x => x.payload.detail], ["Recommendation", x => x.payload.recommendation]], by("redteam"))),
      by("escalation")[0] ? card("Escalation assessment", h("p", {}, badge("assessment"), " ", by("escalation")[0].payload.direction, " — ", by("escalation")[0].payload.basis)) : "",
      by("llm_assessment")[0] ? card("LLM-assisted judgments (citations validated)", h("pre", {}, by("llm_assessment")[0].payload.text)) : "");
  },

  async reports() {
    if (needInv()) return;
    const rs = await api(`/api/investigations/${S.inv}/reports`);
    const langSel = h("select", {}, h("option", {value: "en"}, "English"), h("option", {value: "ar"}, "العربية"), h("option", {value: "en,ar"}, "EN + AR"));
    const frame = h("iframe", {style: "width:100%;height:700px;border:1px solid #24314f;border-radius:10px;background:#fff", sandbox: ""});
    const open = async (r, fmtx) => { const res = await api(`/api/reports/${r.id}/download?fmt=${fmtx}`); const blob = await res.blob(); const url = URL.createObjectURL(blob);
      if (fmtx === "html") frame.src = url; else { const a = h("a", {href: url, download: `report_${r.id}.${fmtx}`}); a.href = url; document.body.append(a); a.click(); a.remove(); } };
    render(h("h1", {}, t("nav_reports")),
      h("div", {class: "filters"}, langSel, h("button", {onclick: async (e) => { e.target.disabled = true; try { const r = await api(`/api/investigations/${S.inv}/reports`, {method: "POST", body: JSON.stringify({languages: langSel.value.split(",")})}); toast(`QC: ${r.qc.passed ? "passed" : "failed"}`); go("reports"); } catch (err) { toast(err.message); } finally { e.target.disabled = false; } }}, t("gen"))),
      card(null, table([["#", x => x.id], ["Lang", x => x.language], ["Created", x => fmt(x.created_at)], ["QC", x => h("span", {}, badge(x.qc_status), " ", (x.qc.issues || []).map(i => i.check).join(", "))],
        ["QC stats", x => x.qc.stats ? `${x.qc.stats.citations} citations · ${x.qc.stats.quotes_checked} excerpts · ${x.qc.stats.urls_checked} URLs verified` : ""],
        ["Open", x => h("span", {}, ...["html", "md", "docx", "pdf"].map(f => (f !== "pdf" || x.pdf_path) ? h("button", {class: "ghost", onclick: (e) => { e.stopPropagation(); open(x, f); }}, f) : ""))]], rs)), frame);
    if (rs[0]) open(rs[0], "html");
  },

  async kb() {
    const q = h("input", {placeholder: "Search all collected sources, entities, claims (EN/AR)…", style: "flex:1"}); const scope = h("label", {class: "chk"}, h("input", {type: "checkbox"}), " only active investigation");
    const box = h("div");
    const run = async () => { if (q.value.length < 2) return; const inv = scope.querySelector("input").checked && S.inv ? `&investigation_id=${S.inv}` : "";
      const r = await api(`/api/search?q=${encodeURIComponent(q.value)}${inv}`);
      box.replaceChildren(card(`Sources (${r.sources.length}) — hybrid FTS5 + vector, RRF fused`, ...r.sources.map(s => h("div", {class: "excerpt"}, h("b", {}, s.title), h("br"), s.snippet, h("br"),
        h("span", {class: "muted"}, ext(s.url, s.publisher), ` [S${s.source_id}] grade ${s.reliability} · published ${fmt(s.published_at)} · retrieved ${fmt(s.retrieved_at)} · `, s.investigations.map(i => `#${i.investigation_id} (${i.provenance})`).join(", "), s.fts ? " · keyword" : "", s.vector_similarity != null ? ` · sim ${s.vector_similarity}` : "")))),
        h("div", {class: "two"}, card("Entities", table([["Entity", x => x.name], ["Type", x => x.type]], r.entities, e => go("entities", e.id))),
          card("Claims", table([["Key", x => `#${x.investigation_id} ${x.claim_key}`], ["Label", x => badge(x.epistemic_label)], ["Claim", x => x.text]], r.claims)))); };
    q.addEventListener("keydown", e => e.key === "Enter" && run());
    render(h("h1", {}, t("nav_kb")), h("div", {class: "filters"}, q, scope, h("button", {onclick: run}, t("search"))), box);
  },

  async settings() {
    const s = await api("/api/settings");
    const pv = h("select", {}, s.pivots.map(x => h("option", {}, x))); const tg = h("input", {placeholder: "domain or URL / entity name"}); const out = h("pre");
    render(h("h1", {}, t("nav_settings")),
      h("div", {class: "two"}, card("LLM layer", h("p", {}, badge(s.llm.active ? "passed" : "pending", s.llm.active ? "succeeded" : "pending"), " ", s.llm.active ? `${s.llm.provider} / ${s.llm.model}` : "inactive — deterministic rule-based mode"), h("p", {class: "muted"}, s.llm.activation),
        h("p", {}, "Keys present: ", JSON.stringify(s.config.keys_present)), h("p", {}, "NLP: spaCy EN ", s.nlp.spacy_en ? "on" : "off", " · Arabic: ", s.nlp.arabic)),
        card("OSINT pivots (live)", h("div", {class: "filters"}, pv, tg, h("button", {onclick: async () => { out.textContent = "…"; try { out.textContent = JSON.stringify(await api("/api/pivots", {method: "POST", body: JSON.stringify({pivot: pv.value, target: tg.value})}), null, 1); } catch (e) { out.textContent = e.message; } }}, "Run")), out)),
      card("Collectors", table([["Name", x => x.name], ["Status", x => badge(x.active ? "active" : "inactive", x.active ? "succeeded" : "pending")], ["Detail", x => x.status], ["Description", x => x.description]], s.collectors)),
      card("Agents (contracts)", table([["Agent", x => x.title], ["Responsibility", x => x.responsibility], ["Depends on", x => x.depends_on.join(", ")], ["Outputs", x => x.outputs.join("; ")], ["Evaluation criteria", x => x.evaluation_criteria.join("; ")]], s.agents)),
      card("Source reliability methodology (Admiralty-style)", table([["Grade", x => x[0]], ["Meaning", x => x[1]]], Object.entries(s.reliability.grades)),
        h("details", {}, h("summary", {}, "Domain table"), table([["Domain", x => x[0]], ["Publisher", x => x[1].publisher], ["Type", x => x[1].type], ["Grade", x => x[1].grade], ["Affiliation", x => x[1].affiliation || "—"]], Object.entries(s.reliability.domains)))),
      card("Configuration (no secrets shown)", h("pre", {}, JSON.stringify(s.config, null, 1))));
  },
};

async function showRun(r) { $("#runDetail").replaceChildren(card(`${r.agent} — metrics`, h("pre", {}, JSON.stringify(r.metrics, null, 1)), r.error ? h("pre", {class: "failed"}, r.error) : "")); }
async function decide(id, decision) { try { const r = await api(`/api/approvals/${id}`, {method: "POST", body: JSON.stringify({decision})}); toast(`${decision}${r.investigation_state ? " · " + r.investigation_state : ""}`); go(S.view); } catch (e) { toast(e.message); } }

async function loadInvs() {
  const sel = $("#invSelect"); sel.replaceChildren(h("option", {value: ""}, "— investigation —"));
  try { (await api("/api/investigations")).forEach(i => sel.append(h("option", {value: i.id, selected: i.id === S.inv}, `#${i.id} ${i.title} [${i.status}]`))); } catch (e) { /* not connected */ }
}
function selectInv(id, view) { S.inv = id; localStorage.setItem("kosint_inv", id || ""); $("#invSelect").value = id || ""; go(view || S.view); }
async function go(view, arg) {
  clearTimeout(S.timer); S.view = view;
  document.querySelectorAll(".sidebar a").forEach(a => a.classList.toggle("active", a.dataset.view === view));
  $("#sidebar").classList.remove("open");
  if (!S.token) return render(card(null, t("notoken")));
  try { await VIEWS[view](arg); } catch (e) { render(card("Error", h("pre", {class: "failed"}, e.message))); }
}
function applyLang() {
  document.documentElement.lang = S.lang; document.documentElement.dir = S.lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach(e => e.textContent = t(e.dataset.i18n));
  $("#langBtn").textContent = S.lang === "ar" ? "English" : "العربية";
}
async function connect() {
  S.token = $("#tokenInput").value.trim() || S.token; localStorage.setItem("kosint_token", S.token);
  try { const me = await api("/api/me"); $("#whoami").textContent = me.role; $("#tokenInput").value = ""; await loadInvs(); go(S.view); }
  catch (e) { $("#whoami").textContent = ""; toast("Auth failed: " + e.message); }
}
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".sidebar a").forEach(a => a.addEventListener("click", () => go(a.dataset.view)));
  $("#langBtn").addEventListener("click", () => { S.lang = S.lang === "en" ? "ar" : "en"; localStorage.setItem("kosint_lang", S.lang); applyLang(); go(S.view); });
  $("#tokenBtn").addEventListener("click", connect);
  $("#tokenInput").addEventListener("keydown", e => e.key === "Enter" && connect());
  $("#invSelect").addEventListener("change", e => selectInv(+e.target.value || null));
  $("#menuBtn").addEventListener("click", () => $("#sidebar").classList.toggle("open"));
  const hashTok = new URLSearchParams(location.hash.slice(1)).get("token"); if (hashTok) { S.token = hashTok; localStorage.setItem("kosint_token", hashTok); history.replaceState(null, "", "/"); }
  applyLang(); if (S.token) connect(); else go("dashboard");
});
