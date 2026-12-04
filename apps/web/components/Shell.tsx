"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { LanguageProvider, useI18n, type Key } from "@/lib/i18n";

const NAV: { href: string; key: Key }[] = [
  { href: "/", key: "dashboard" },
  { href: "/investigations/new", key: "new" },
  { href: "/agents", key: "agents" },
  { href: "/evidence", key: "evidence" },
  { href: "/graph", key: "graph" },
  { href: "/entities", key: "entities" },
  { href: "/narratives", key: "narratives" },
  { href: "/radar", key: "radar" },
  { href: "/scenarios", key: "scenarios" },
  { href: "/watchlists", key: "watchlists" },
  { href: "/alerts", key: "alerts" },
  { href: "/map", key: "map" },
  { href: "/reports", key: "reports" },
  { href: "/approvals", key: "approvals" },
  { href: "/integrations", key: "integrations" },
  { href: "/audit", key: "audit" },
];

const MOBILE: { href: string; key: Key }[] = [
  { href: "/", key: "dashboard" },
  { href: "/investigations/new", key: "new" },
  { href: "/evidence", key: "evidence" },
  { href: "/graph", key: "graph" },
];

function Login() {
  const { t } = useI18n();
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const supabase = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const anon = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  function save(value: string) {
    localStorage.setItem("kin_token", value.trim());
    window.location.reload();
  }

  async function supabaseLogin() {
    setErr("");
    try {
      const res = await fetch(`${supabase}/auth/v1/token?grant_type=password`, {
        method: "POST",
        headers: { "Content-Type": "application/json", apikey: anon || "", Authorization: `Bearer ${anon}` },
        body: JSON.stringify({ email, password }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error_description || data.msg || "login failed");
      save(data.access_token);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "login failed");
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 px-4">
      <p className="text-gold text-sm tracking-[0.2em]">KHALED INTELLIGENCE NEXUS</p>
      <h1 className="text-3xl font-semibold">{t("loginTitle")}</h1>
      <p className="text-moss">{t("loginHint")}</p>
      <label className="grid gap-1 text-sm">
        {t("token")}
        <input className="field" type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} />
      </label>
      <button className="btn" type="button" onClick={() => save(token)}>{t("enter")}</button>
      {supabase && anon ? (
        <div className="card grid gap-3 p-4">
          <label className="grid gap-1 text-sm">{t("email")}<input className="field" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label className="grid gap-1 text-sm">{t("password")}<input className="field" type="password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          <button className="btn ghost" type="button" onClick={supabaseLogin}>{t("supabase")}</button>
        </div>
      ) : null}
      {err ? <p className="text-red-300">{err}</p> : null}
    </main>
  );
}

function Frame({ children }: { children: React.ReactNode }) {
  const { t, toggle } = useI18n();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [authed, setAuthed] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setAuthed(!!localStorage.getItem("kin_token"));
    setReady(true);
    const on = () => setAuthed(false);
    window.addEventListener("kin-unauthorized", on);
    return () => window.removeEventListener("kin-unauthorized", on);
  }, []);

  if (!ready) return <div className="min-h-screen" />;
  if (!authed) return <Login />;

  return (
    <div className="flex h-dvh flex-col md:grid md:h-auto md:min-h-screen md:grid-cols-[240px_1fr]">
      <aside className="hidden md:sticky md:top-0 md:flex md:h-screen md:flex-col md:gap-1 md:overflow-y-auto md:border-e md:border-line md:bg-panel/80 md:p-4">
        <div className="mb-4">
          <div className="text-gold text-xs tracking-[0.25em]">NEXUS</div>
          <div className="text-xl font-semibold">{t("brand")}</div>
          <div className="text-moss text-sm">{t("product")}</div>
        </div>
        {NAV.map((item) => (
          <Link key={item.href} href={item.href} className={`min-h-11 rounded-xl px-3 py-2 text-sm ${path === item.href ? "bg-gold/15 text-gold" : "text-moss hover:text-white"}`}>
            {t(item.key)}
          </Link>
        ))}
      </aside>
      <div className="flex min-h-0 flex-1 flex-col">
        <header className="z-20 flex shrink-0 items-center justify-between gap-3 border-b border-line bg-ink/90 px-4 py-3 backdrop-blur md:sticky md:top-0">
          <div>
            <div className="text-xs text-gold tracking-[0.18em]">KHALED</div>
            <div className="font-semibold">{t(NAV.find((n) => n.href !== "/" && (path === n.href || path.startsWith(`${n.href}/`)))?.key || (path === "/" ? "dashboard" : "product"))}</div>
          </div>
          <div className="flex gap-2">
            <button className="btn ghost" type="button" onClick={toggle}>{t("lang")}</button>
            <button className="btn ghost" type="button" onClick={() => { localStorage.removeItem("kin_token"); setAuthed(false); }}>{t("out")}</button>
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto scroll-pb-8 px-4 py-4 pb-8">
          {children}
          <p className="mt-4 pb-2 text-xs text-moss">{t("disclaimer")}</p>
        </div>
      </div>
      <nav className="z-30 flex shrink-0 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] md:hidden">
        {MOBILE.map((item) => (
          <Link key={item.href} href={item.href} className={`flex min-h-14 flex-1 items-center justify-center px-1 text-center text-[11px] leading-tight ${path === item.href ? "text-gold" : "text-moss"}`}>
            {t(item.key)}
          </Link>
        ))}
        <button className="min-h-14 flex-1 px-1 text-center text-[11px] leading-tight text-moss" type="button" onClick={() => setOpen(true)}>{t("more")}</button>
      </nav>
      {open ? (
        <div className="fixed inset-0 z-40 bg-black/70 md:hidden" onClick={() => setOpen(false)}>
          <div className="absolute inset-x-0 bottom-0 max-h-[80vh] overflow-auto rounded-t-2xl bg-panel p-4" onClick={(e) => e.stopPropagation()}>
            {NAV.map((item) => (
              <Link key={item.href} href={item.href} onClick={() => setOpen(false)} className="flex min-h-11 items-center border-b border-line text-sm">
                {t(item.key)}
              </Link>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <LanguageProvider>
      <Frame>{children}</Frame>
    </LanguageProvider>
  );
}
