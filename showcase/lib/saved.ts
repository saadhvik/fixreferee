import { decode, encode, type Scenario } from "@/lib/scenario";

const KEY = "fixreferee.saved";

/** Saved views stay in this browser only. If storage is blocked, saving still works until the tab closes. */
export function readSaved(): Scenario[] {
  try {
    const items: unknown = JSON.parse(window.localStorage.getItem(KEY) ?? "[]");
    if (!Array.isArray(items)) return [];
    return items.slice(0, 24).flatMap((s: unknown) => (typeof s === "string" ? decode(s) : null) ?? []);
  } catch { return []; }
}
export function writeSaved(items: Scenario[]) {
  try { window.localStorage.setItem(KEY, JSON.stringify(items.map(encode))); } catch { /* Private mode: keep it in memory. */ }
}
