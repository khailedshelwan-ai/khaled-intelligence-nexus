export type Row = Record<string, unknown>;

export function apiBase(): string {
  const pub = process.env.NEXT_PUBLIC_API_URL;
  if (pub) return pub.replace(/\/$/, "");
  return "/backend";
}

export function authHeader(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const token = localStorage.getItem("kin_token") || "";
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has("Authorization")) {
    const token = typeof window === "undefined" ? "" : localStorage.getItem("kin_token") || "";
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  if (init?.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${apiBase()}${path}`, { ...init, headers });
  if (res.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(new Event("kin-unauthorized"));
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text.slice(0, 400) || res.statusText);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return (await res.json()) as T;
  return (await res.text()) as T;
}
