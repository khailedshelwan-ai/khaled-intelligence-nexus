"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { PolarAngleAxis, PolarGrid, Radar as RadarShape, RadarChart, ResponsiveContainer } from "recharts";
import { api, type Row } from "@/lib/api";
import { useI18n, useLabel } from "@/lib/i18n";
import { Badge, InvSelect, Notice, Panel, stateTone, useInv } from "./bits";

const COLLECTORS = ["bing_news", "rss", "ddgs", "gdelt", "un_news", "worldbank", "imf", "wikipedia", "sec_edgar", "nominatim"];

export function Dashboard() {
  const { t } = useI18n();
  const label = useLabel();
  const [data, setData] = useState<Row | null>(null);
  const [integrations, setIntegrations] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    Promise.all([api<Row>("/api/dashboard"), api<{ integrations: Row[] }>("/api/integrations")])
      .then(([d, i]) => { setData(d); setIntegrations(i.integrations); })
      .catch((e: Error) => setErr(e.message));
  }, []);
  if (err) return <Notice kind="error" text={err} />;
  if (!data) return <Notice kind="loading" />;
  const counts = (data.counts || {}) as Row;
  const recent = (data.recent || []) as Row[];
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {Object.entries(counts).map(([k, v]) => (
          <div key={k} className="card p-3">
            <div className="text-xs text-moss">{label(k)}</div>
            <div className="text-2xl font-semibold text-gold">{String(v)}</div>
          </div>
        ))}
      </div>
      <Panel title={t("recent")}>
        <div className="grid gap-2">
          {recent.map((r) => (
            <Link key={String(r.id)} href={`/investigations/${r.id}`} className="flex min-h-11 items-center justify-between gap-3 rounded-xl border border-line px-3">
              <span>{String(r.title)}</span>
              <Badge tone={stateTone(String(r.status))}>{label(String(r.status))}</Badge>
            </Link>
          ))}
          {!recent.length ? <Notice kind="empty" /> : null}
        </div>
      </Panel>
      <Panel title={t("integrations")}>
        <div className="flex flex-wrap gap-2">
          {integrations.map((c) => (
            <Badge key={String(c.name)} tone={stateTone(String(c.state))}>{label(String(c.name))} · {label(String(c.state))}</Badge>
          ))}
        </div>
      </Panel>
    </div>
  );
}

export function NewInvestigation() {
  const { t } = useI18n();
  const label = useLabel();
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [query, setQuery] = useState("");
  const [queryAr, setQueryAr] = useState("");
  const [picked, setPicked] = useState<string[]>(["rss", "bing_news", "un_news", "worldbank"]);
  const [gate, setGate] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setErr("");
    try {
      const res = await api<{ id: number }>("/api/investigations", {
        method: "POST",
        body: JSON.stringify({
          title, query, query_ar: queryAr || null, languages: ["ar", "en"],
          collectors: picked, require_approval: gate, require_publish_approval: true,
          auto_run: true, max_sources: 12, pdf: false,
        }),
      });
      router.push(`/investigations/${res.id}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "failed");
      setBusy(false);
    }
  }

  return (
    <form className="mx-auto grid max-w-xl gap-3" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <label className="grid gap-1 text-sm">{t("title")}<input className="field" required minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label className="grid gap-1 text-sm">{t("query")}<input className="field" required minLength={2} value={query} onChange={(e) => setQuery(e.target.value)} /></label>
      <label className="grid gap-1 text-sm">{t("queryAr")}<input className="field" value={queryAr} onChange={(e) => setQueryAr(e.target.value)} /></label>
      <div className="flex flex-wrap gap-2">
        {COLLECTORS.map((c) => (
          <label key={c} className="flex min-h-11 items-center gap-2 rounded-xl border border-line px-3 text-sm">
            <input type="checkbox" checked={picked.includes(c)} onChange={() => setPicked((cur) => cur.includes(c) ? cur.filter((x) => x !== c) : [...cur, c])} />
            {label(c)}
          </label>
        ))}
      </div>
      <label className="flex min-h-11 items-center gap-2 text-sm">
        <input type="checkbox" checked={gate} onChange={(e) => setGate(e.target.checked)} />
        {t("approvalGate")}
      </label>
      {err ? <Notice kind="error" text={err} /> : null}
      <button className="btn" type="submit" disabled={busy}>{busy ? t("loading") : t("create")}</button>
    </form>
  );
}

export function InvestigationLive({ id }: { id: number }) {
  const { t } = useI18n();
  const label = useLabel();
  const [data, setData] = useState<Row | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    async function tick() {
      try {
        const row = await api<Row>(`/api/investigations/${id}`);
        if (stop) return;
        setData(row);
        if (["running", "awaiting_approval", "created"].includes(String(row.status))) timer = setTimeout(tick, 2000);
      } catch (e) {
        if (!stop) setErr(e instanceof Error ? e.message : "failed");
      }
    }
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [id]);
  if (err) return <Notice kind="error" text={err} />;
  if (!data) return <Notice kind="loading" />;
  const runs = (data.runs || []) as Row[];
  const counts = (data.counts || {}) as Row;
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-2xl font-semibold">{String(data.title)}</h1>
        <Badge tone={stateTone(String(data.status))}>{label(String(data.status))}</Badge>
      </div>
      <p className="text-moss">{String(data.query)}</p>
      <div className="flex flex-wrap gap-2 text-sm">
        {Object.entries(counts).map(([k, v]) => <Badge key={k}>{label(k)}: {String(v)}</Badge>)}
      </div>
      <div className="flex flex-wrap gap-2">
        <Link className="btn" href="/evidence">{t("evidence")}</Link>
        <Link className="btn ghost" href="/graph">{t("graph")}</Link>
        <Link className="btn ghost" href="/reports">{t("reports")}</Link>
        <button className="btn ghost" type="button" onClick={() => api(`/api/investigations/${id}/run`, { method: "POST" }).then(() => location.reload())}>{t("run")}</button>
      </div>
      <Panel title={t("agents")}>
        <div className="grid gap-2">
          {runs.map((r) => (
            <div key={String(r.agent)} className="flex min-h-11 items-start justify-between gap-3 rounded-xl border border-line px-3 py-2">
              <div>
                <div className="font-medium">{label(String(r.agent))}</div>
                <div className="text-xs text-moss">{String(r.summary || r.error || "")}</div>
              </div>
              <Badge tone={stateTone(String(r.status))}>{label(String(r.status))}</Badge>
            </div>
          ))}
          {!runs.length ? <Notice kind="empty" /> : null}
        </div>
      </Panel>
    </div>
  );
}

export function EvidenceLedger() {
  const { t } = useI18n();
  const label = useLabel();
  const inv = useInv();
  const [rows, setRows] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!inv.id) return;
    api<Row[]>(`/api/investigations/${inv.id}/evidence`).then(setRows).catch((e: Error) => setErr(e.message));
  }, [inv.id]);
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      {err ? <Notice kind="error" text={err} /> : null}
      <div className="hidden md:block card overflow-auto">
        <table>
          <thead><tr><th>{t("claim")}</th><th>{t("stance")}</th><th>{t("origin")}</th><th>{t("publisher")}</th><th>{t("excerpt")}</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={String(r.id)}>
                <td>{String(r.claim_key)} <Badge>{label(String(r.epistemic_label))}</Badge></td>
                <td>{label(String(r.stance))}</td>
                <td>{String(r.origin_group || "")}</td>
                <td>{String(r.publisher || "")}</td>
                <td className="max-w-md">{String(r.excerpt || "").slice(0, 220)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-3 md:hidden">
        {rows.map((r) => (
          <article key={String(r.id)} className="card p-3 text-sm">
            <div className="mb-1 flex flex-wrap gap-2"><Badge>{String(r.claim_key)}</Badge><Badge tone={r.stance === "contradicts" ? "bad" : "ok"}>{label(String(r.stance))}</Badge></div>
            <p>{String(r.excerpt || "").slice(0, 280)}</p>
            <p className="mt-2 text-xs text-moss">{String(r.publisher || "")} · {String(r.origin_group || "")}</p>
          </article>
        ))}
      </div>
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}

export function Reports() {
  const { t } = useI18n();
  const label = useLabel();
  const inv = useInv();
  const [reps, setReps] = useState<Row[]>([]);
  const [html, setHtml] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!inv.id) return;
    api<Row[]>(`/api/investigations/${inv.id}/reports`).then(setReps).catch((e: Error) => setErr(e.message));
  }, [inv.id]);
  async function open(id: number, fmt: string) {
    const text = await api<string>(`/api/reports/${id}/download?fmt=${fmt}`);
    if (fmt === "html") setHtml(text);
    else setHtml(`<pre style="white-space:pre-wrap;font:16px sans-serif">${text.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c] || c))}</pre>`);
  }
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      {err ? <Notice kind="error" text={err} /> : null}
      <div className="grid gap-2">
        {reps.map((r) => (
          <div key={String(r.id)} className="card flex flex-wrap items-center justify-between gap-2 p-3">
            <div>{label(String(r.language))} · <Badge tone={stateTone(String(r.qc_status))}>{label(String(r.qc_status))}</Badge> · {t("published")} {Number(r.published) ? t("yes") : t("no")}</div>
            <div className="flex gap-2">
              <button className="btn" type="button" onClick={() => open(Number(r.id), "html")}>HTML</button>
              <button className="btn ghost" type="button" onClick={() => open(Number(r.id), "md")}>MD</button>
            </div>
          </div>
        ))}
      </div>
      {html ? <iframe title="report" className="h-[70vh] w-full rounded-2xl bg-white" sandbox="" srcDoc={html} /> : null}
    </div>
  );
}

export function Approvals() {
  const { t } = useI18n();
  const label = useLabel();
  const [rows, setRows] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  function load() { api<Row[]>("/api/approvals?status=pending").then(setRows).catch((e: Error) => setErr(e.message)); }
  useEffect(load, []);
  async function decide(id: number, decision: "approved" | "rejected") {
    await api(`/api/approvals/${id}`, { method: "POST", body: JSON.stringify({ decision }) });
    load();
  }
  return (
    <div className="grid gap-3">
      {err ? <Notice kind="error" text={err} /> : null}
      {rows.map((r) => (
        <article key={String(r.id)} className="card grid gap-2 p-3">
          <div className="flex flex-wrap items-center gap-2"><Badge tone="gold">{label(String(r.action))}</Badge><span>{String(r.title || "")}</span></div>
          <p className="text-sm text-moss">{String(r.reason)}</p>
          <div className="flex gap-2">
            <button className="btn" type="button" onClick={() => decide(Number(r.id), "approved")}>{t("approve")}</button>
            <button className="btn ghost" type="button" onClick={() => decide(Number(r.id), "rejected")}>{t("reject")}</button>
          </div>
        </article>
      ))}
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}

export function Integrations() {
  const label = useLabel();
  const [rows, setRows] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => { api<{ integrations: Row[] }>("/api/integrations").then((d) => setRows(d.integrations)).catch((e: Error) => setErr(e.message)); }, []);
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {err ? <Notice kind="error" text={err} /> : null}
      {rows.map((r) => (
        <article key={String(r.name)} className="card p-3">
          <div className="mb-1 flex items-center justify-between gap-2">
            <h2 className="font-semibold">{label(String(r.name))}</h2>
            <Badge tone={stateTone(String(r.state))}>{label(String(r.state))}</Badge>
          </div>
          <p className="text-sm text-moss">{String(r.description || r.status || "")}</p>
        </article>
      ))}
    </div>
  );
}

export function AuditLogs() {
  const [rows, setRows] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => { api<Row[]>("/api/audit-logs?limit=80").then(setRows).catch((e: Error) => setErr(e.message)); }, []);
  return (
    <div className="grid gap-2">
      {err ? <Notice kind="error" text={err} /> : null}
      {rows.map((r) => (
        <article key={String(r.id)} className="card p-3 text-sm">
          <div className="flex flex-wrap justify-between gap-2"><span className="font-medium">{String(r.action)}</span><span className="text-moss">{String(r.ts)}</span></div>
          <div className="text-moss">{String(r.actor || "")}</div>
        </article>
      ))}
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}

export function Agents() {
  const { t } = useI18n();
  const label = useLabel();
  const [agents, setAgents] = useState<Row[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => { api<Row>("/api/settings").then((d) => setAgents((d.agents || []) as Row[])).catch((e: Error) => setErr(e.message)); }, []);
  return (
    <div className="grid gap-3">
      {err ? <Notice kind="error" text={err} /> : null}
      {agents.map((a) => (
        <article key={String(a.name)} className="card p-3">
          <h2 className="font-semibold">{label(String(a.name))}</h2>
          <p className="text-sm text-moss">{String(a.responsibility)}</p>
          <p className="mt-1 text-xs text-gold">{((a.depends_on as string[]) || []).map((d) => label(d)).join(" → ") || t("start")}</p>
        </article>
      ))}
    </div>
  );
}

export function Entities() {
  const { t } = useI18n();
  const label = useLabel();
  const inv = useInv();
  const [rows, setRows] = useState<Row[]>([]);
  useEffect(() => { if (inv.id) api<Row[]>(`/api/investigations/${inv.id}/entities`).then(setRows).catch(() => setRows([])); }, [inv.id]);
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      {rows.map((r) => (
        <article key={String(r.id)} className="card flex items-center justify-between p-3">
          <div><div className="font-medium">{String(r.name)}</div><div className="text-xs text-moss">{label(String(r.type))}</div></div>
          <Badge>{String(r.docs)} {t("docs")}</Badge>
        </article>
      ))}
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}

export function Narratives() {
  const inv = useInv();
  const { t } = useI18n();
  const [rows, setRows] = useState<Row[]>([]);
  useEffect(() => { if (inv.id) api<Row[]>(`/api/investigations/${inv.id}/findings?kind=narrative`).then(setRows).catch(() => setRows([])); }, [inv.id]);
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      <p className="text-sm text-moss">{t("disclaimer")}</p>
      {rows.map((r) => {
        const p = (r.payload || {}) as Row;
        return (
          <article key={String(r.id)} className="card p-3">
            <h2 className="font-semibold">{String(r.title)}</h2>
            <p className="text-sm">{String(p.summary || p.caveat || "")}</p>
          </article>
        );
      })}
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}

export function Radar() {
  const { t } = useI18n();
  const inv = useInv();
  const [rows, setRows] = useState<Row[]>([]);
  useEffect(() => { if (inv.id) api<Row[]>(`/api/investigations/${inv.id}/findings?kind=risk`).then(setRows).catch(() => setRows([])); }, [inv.id]);
  const data = rows.map((r) => ({ name: String(r.title).slice(0, 22), score: Number(((r.payload || {}) as Row).risk_score || 0) }));
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      {data.length ? (
        <div className="card h-80 p-2">
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart data={data}>
              <PolarGrid />
              <PolarAngleAxis dataKey="name" tick={{ fill: "#93a79a", fontSize: 11 }} />
              <RadarShape dataKey="score" stroke="#e0b15a" fill="#e0b15a" fillOpacity={0.35} />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      ) : <Notice kind="empty" />}
      <p className="text-xs text-moss">{t("radarNote")}</p>
    </div>
  );
}

export function Scenarios() {
  const { t } = useI18n();
  const inv = useInv();
  const [rows, setRows] = useState<Row[]>([]);
  const [weights, setWeights] = useState<Record<string, number>>({});
  useEffect(() => { if (inv.id) api<Row[]>(`/api/investigations/${inv.id}/hypotheses`).then(setRows).catch(() => setRows([])); }, [inv.id]);
  const total = rows.reduce((s, r) => s + (weights[String(r.id)] ?? 50), 0) || 1;
  return (
    <div className="grid gap-3">
      <InvSelect {...inv} />
      <p className="text-sm text-moss">{t("scenarioNote")}</p>
      {rows.map((r) => {
        const w = weights[String(r.id)] ?? 50;
        return (
          <article key={String(r.id)} className="card grid gap-2 p-3">
            <div className="font-medium">{String(r.code)} · {String(r.likelihood || "")}</div>
            <p className="text-sm">{String(r.statement)}</p>
            <input className="w-full" type="range" min={0} max={100} value={w} onChange={(e) => setWeights({ ...weights, [String(r.id)]: Number(e.target.value) })} />
            <div className="text-xs text-gold">{Math.round((w / total) * 100)}% {t("mixOf")}</div>
          </article>
        );
      })}
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}

export function Watchlists() {
  const { t } = useI18n();
  const [rows, setRows] = useState<Row[]>([]);
  const [name, setName] = useState("");
  const [query, setQuery] = useState("");
  const [msg, setMsg] = useState("");
  function load() { api<Row[]>("/api/watchlists").then(setRows).catch((e: Error) => setMsg(e.message)); }
  useEffect(load, []);
  async function create() {
    await api("/api/watchlists", { method: "POST", body: JSON.stringify({ name, query, language: "ar" }) });
    setName(""); setQuery(""); load();
  }
  return (
    <div className="grid gap-3">
      <div className="card grid gap-2 p-3">
        <input className="field" placeholder={t("title")} value={name} onChange={(e) => setName(e.target.value)} />
        <input className="field" placeholder={t("query")} value={query} onChange={(e) => setQuery(e.target.value)} />
        <button className="btn" type="button" onClick={create}>{t("create")}</button>
      </div>
      {msg ? <Notice kind="error" text={msg} /> : null}
      {rows.map((r) => (
        <article key={String(r.id)} className="card flex flex-wrap items-center justify-between gap-2 p-3">
          <div><div className="font-medium">{String(r.name)}</div><div className="text-sm text-moss">{String(r.query)}</div></div>
          <button className="btn ghost" type="button" onClick={async () => {
            const res = await api<Row>(`/api/watchlists/${r.id}/scan`, { method: "POST" });
            setMsg(`${t("matched")} ${res.matched} · ${t("newAlerts")} ${res.new_alerts}`);
          }}>{t("scan")}</button>
        </article>
      ))}
    </div>
  );
}

export function Alerts() {
  const [rows, setRows] = useState<Row[]>([]);
  useEffect(() => { api<Row[]>("/api/alerts?status=open").then(setRows).catch(() => setRows([])); }, []);
  return (
    <div className="grid gap-2">
      {rows.map((r) => (
        <article key={String(r.id)} className="card p-3 text-sm">
          <div className="font-medium">{String(r.title)}</div>
          <p className="text-moss">{String(((r.detail || {}) as Row).note || "")}</p>
        </article>
      ))}
      {!rows.length ? <Notice kind="empty" /> : null}
    </div>
  );
}
