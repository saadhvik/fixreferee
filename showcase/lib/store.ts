"use client";
import { useSyncExternalStore } from "react";
import { START, clean, decode, type Scenario } from "@/lib/scenario";

/** One scenario for the whole site, so the hero, the Lab and the command menu always agree. */
let state: Scenario = START;
const listeners = new Set<() => void>();

export function setScenario(next: Partial<Scenario>) {
  const value = clean({ ...state, ...next });
  if (value.month === state.month && value.off === state.off) return;
  state = value;
  listeners.forEach((f) => f());
}
export const getScenario = () => state;
export const toggleRule = (i: number) => setScenario({ off: [...state.off].map((b, k) => (k === i ? (b === "1" ? "0" : "1") : b)).join("") });
export function readLink(): boolean {
  const found = decode(window.location.hash);
  if (found) setScenario(found);
  return found !== null;
}
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export const useScenario = () => useSyncExternalStore(subscribe, getScenario, () => START);
