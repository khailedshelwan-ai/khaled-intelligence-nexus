"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";

export type Lang = "ar" | "en";

const dict = {
  ar: {
    brand: "خالد",
    product: "منصة الاستخبارات",
    dashboard: "لوحة القيادة",
    new: "تحقيق جديد",
    agents: "فريق الوكلاء",
    evidence: "سجل الأدلة",
    graph: "شبكة المعرفة",
    entities: "الكيانات",
    narratives: "مراقب السرديات",
    radar: "الرادار الاستراتيجي",
    scenarios: "محاكي السيناريو",
    watchlists: "قوائم المراقبة",
    alerts: "التنبيهات",
    reports: "التقارير",
    integrations: "التكاملات",
    audit: "سجل التدقيق",
    approvals: "الموافقات",
    map: "الخريطة",
    more: "المزيد",
    loginTitle: "دخول المحلل",
    loginHint: "الصق رمز الدخول المحلي، أو سجّل عبر Supabase إن كان مفعّلاً.",
    token: "رمز الدخول",
    enter: "دخول",
    email: "البريد",
    password: "كلمة المرور",
    supabase: "دخول Supabase",
    lang: "English",
    out: "خروج",
    disclaimer: "التلازم في المصادر لا يثبت تنسيقاً ولا إسناداً ولا نية.",
    loading: "جار التحميل",
    empty: "لا توجد بيانات بعد",
    error: "تعذر التحميل",
    status: "الحالة",
    run: "تشغيل",
    create: "إنشاء التحقيق",
    title: "العنوان",
    query: "السؤال",
    queryAr: "السؤال بالعربية",
    approve: "اعتماد",
    reject: "رفض",
    refresh: "تحديث",
  },
  en: {
    brand: "KHALED",
    product: "Intelligence Nexus",
    dashboard: "Dashboard",
    new: "New investigation",
    agents: "Agent workforce",
    evidence: "Evidence ledger",
    graph: "Knowledge graph",
    entities: "Entities",
    narratives: "Narrative monitor",
    radar: "Strategic radar",
    scenarios: "Scenario simulator",
    watchlists: "Watchlists",
    alerts: "Alerts",
    reports: "Reports",
    integrations: "Integrations",
    audit: "Audit logs",
    approvals: "Approvals",
    map: "Map",
    more: "More",
    loginTitle: "Analyst sign in",
    loginHint: "Paste a local bearer token, or sign in with Supabase when it is configured.",
    token: "Access token",
    enter: "Enter",
    email: "Email",
    password: "Password",
    supabase: "Supabase sign in",
    lang: "العربية",
    out: "Sign out",
    disclaimer: "Correlation in sources is not evidence of coordination, attribution, or intent.",
    loading: "Loading",
    empty: "Nothing here yet",
    error: "Could not load",
    status: "Status",
    run: "Run",
    create: "Create investigation",
    title: "Title",
    query: "Question",
    queryAr: "Arabic question",
    approve: "Approve",
    reject: "Reject",
    refresh: "Refresh",
  },
} as const;

export type Key = keyof typeof dict.ar;

const Ctx = createContext<{ lang: Lang; t: (k: Key) => string; toggle: () => void }>({
  lang: "ar",
  t: (k) => dict.ar[k],
  toggle: () => {},
});

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLang] = useState<Lang>("ar");
  useEffect(() => {
    const saved = localStorage.getItem("kin_lang");
    if (saved === "en" || saved === "ar") setLang(saved);
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    localStorage.setItem("kin_lang", lang);
  }, [lang]);
  const value = useMemo(
    () => ({ lang, t: (k: Key) => dict[lang][k], toggle: () => setLang((l) => (l === "ar" ? "en" : "ar")) }),
    [lang],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useI18n() {
  return useContext(Ctx);
}
