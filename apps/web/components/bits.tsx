"use client";

import { useEffect, useState } from "react";
import { api, type Row } from "@/lib/api";
import { useI18n, useLabel } from "@/lib/i18n";

export function useInv() {
  const [list, setList] = useState<Row[]>([]);
  const [id, setId] = useState<number | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api<Row[]>("/api/investigations")
      .then((rows) => {
        setList(rows);
        const saved = Number(localStorage.getItem("kin_inv") || 0);
        const pick = rows.find((r) => r.id === saved)?.id ?? rows[0]?.id;
        setId(typeof pick === "number" ? pick : null);
      })
      .catch((e: Error) => setErr(e.message));
  }, []);
  function choose(n: number) {
    setId(n);
    localStorage.setItem("kin_inv", String(n));
  }
  return { list, id, choose, err };
}

export function InvSelect({ list, id, choose }: { list: Row[]; id: number | null; choose: (n: number) => void }) {
  const label = useLabel();
  if (!list.length) return null;
  return (
    <select dir="ltr" className="field max-w-full md:max-w-md" value={id ?? ""} onChange={(e) => choose(Number(e.target.value))}>
      {list.map((r) => (
        <option key={String(r.id)} value={String(r.id)}>
          {String(r.title).slice(0, 48)} · {label(String(r.status))}
        </option>
      ))}
    </select>
  );
}

export function Badge({ children, tone = "muted" }: { children: React.ReactNode; tone?: "muted" | "ok" | "bad" | "gold" }) {
  const cls = { muted: "text-moss border-line", ok: "text-emerald-300 border-emerald-800", bad: "text-red-300 border-red-900", gold: "text-gold border-gold/40" }[tone];
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs ${cls}`}>{children}</span>;
}

export function stateTone(state: string): "ok" | "bad" | "gold" | "muted" {
  if (state === "active" || state === "succeeded" || state === "completed" || state === "passed") return "ok";
  if (state === "failing" || state === "failed" || state === "rejected") return "bad";
  if (state === "needs_credential" || state === "needs_review" || state === "pending" || state === "running") return "gold";
  return "muted";
}

export function Panel({ title, children }: { title?: string; children: React.ReactNode }) {
  return (
    <section className="card p-4">
      {title ? <h2 className="mb-3 text-lg font-semibold">{title}</h2> : null}
      {children}
    </section>
  );
}

export function Notice({ kind, text }: { kind: "empty" | "error" | "loading"; text?: string }) {
  const { t } = useI18n();
  return <p className={kind === "error" ? "text-red-300" : "text-moss"}>{text || t(kind === "error" ? "error" : kind === "loading" ? "loading" : "empty")}</p>;
}
