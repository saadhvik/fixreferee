"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Bookmark, Check, ChevronLeft, ChevronRight, Link2, X } from "lucide-react";
import { LAB } from "@/lib/data";
import { count, dollars, exact, monthName, percent, shortMonth } from "@/lib/format";
import { spring } from "@/lib/motion";
import { PREVIEW, labHref } from "@/lib/routes";
import { blamed, encode, result, started, type Scenario } from "@/lib/scenario";
import { readSaved, writeSaved } from "@/lib/saved";
import { getScenario, readLink, setScenario, toggleRule, useScenario } from "@/lib/store";
import { Months } from "@/components/lab/months";
import { RuleSwitch } from "@/components/rule-switch";
import { Ticker } from "@/components/ticker";
import { TripField, TRIPS_PER_DOT } from "@/components/trip-field";
import { useCopy } from "@/components/use-copy";

const same = (a: Scenario, b: Scenario) => encode(a) === encode(b);
const missedNames = (s: Scenario) => LAB.rules.filter((_, i) => s.off[i] === "1").map((r) => r.name);
const listed = (names: string[]) => names.length > 1 ? `${names.slice(0, -1).join(", the ")} and the ${names.at(-1)}` : names[0];
const move = (by: number) => { const i = LAB.months.findIndex((m) => m.m === getScenario().month) + by; const m = LAB.months[i]; if (m) setScenario({ month: m.m }); };

const round = "flex size-12 items-center justify-center rounded-full bg-paper transition-transform duration-200 ease-out-soft hover:scale-105 active:scale-95 disabled:scale-100 disabled:opacity-40";

export function Lab() {
  const stage = useRef<HTMLElement>(null), slot = useRef<HTMLDivElement>(null), floor = useRef<HTMLDivElement>(null);
  const s = useScenario();
  const r = result(s);
  const live = started(s.month);
  const [ready, setReady] = useState(false);
  const [saved, setSaved] = useState<Scenario[]>([]);
  const [gone, setGone] = useState<{ item: Scenario; at: number } | null>(null);
  const [copied, copy] = useCopy();

  useEffect(() => {
    window.scrollTo(0, 0); readLink(); setSaved(readSaved()); setReady(true);
    const onHash = () => { readLink(); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  // The address bar always holds the current view, so reload, back and share all work.
  useEffect(() => { if (ready) window.history.replaceState(window.history.state, "", labHref(s)); }, [s, ready]);
  useEffect(() => { if (!gone) return; const t = setTimeout(() => setGone(null), 5000); return () => clearTimeout(t); }, [gone]);

  const keep = useCallback((items: Scenario[]) => { setSaved(items); writeSaved(items); }, []);
  const isSaved = saved.some((x) => same(x, s));
  const save = useCallback(() => { const now = getScenario(); setSaved((old) => { if (old.some((x) => same(x, now))) return old; const next = [now, ...old].slice(0, 24); writeSaved(next); return next; }); }, []);
  const remove = (item: Scenario) => { const at = saved.findIndex((x) => same(x, item)); keep(saved.filter((x) => !same(x, item))); setGone({ item, at }); };
  const undo = () => { if (!gone) return; const next = [...saved]; next.splice(gone.at, 0, gone.item); keep(next); setGone(null); };

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector('[role="dialog"]')) return;
      const t = e.target; if (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement) return;
      const n = Number(e.key);
      if (n >= 1 && n <= 5) { if (started(getScenario().month)[n - 1]) toggleRule(n - 1); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); move(-1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); move(1); }
      else if (e.key === "s" || e.key === "S") save();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [save]);

  const missed = missedNames(s);
  const month = LAB.months.find((m) => m.m === s.month)!;
  const alone = (i: number) => month.x["00000".slice(0, i) + "1" + "00000".slice(i + 1)];
  const base = month.x["00000"]!;
  const cause = blamed(s).map((i) => LAB.rules[i]!.name);
  const always = `the query misses ${count(base[2])} ${base[2] === 1 ? "trip" : "trips"}`;
  const sentence = cause.length ? `${percent(r.share)} of ${monthName(s.month)} is gone, because the query missed the ${listed(cause)}.`
    : missed.length ? `No trip needed the ${listed(missed)} this month, so missing it changes nothing. Either way, ${always}.`
    : `Every rule is on. Even so, ${always}.`;
  const note = (i: number) => !live[i] ? `Starts ${shortMonth(LAB.rules[i]!.start.slice(0, 7))}` : alone(i)![2] === base[2] ? "No trip needed it this month" : undefined;

  return (
    <section ref={stage} className="relative flex min-h-[100svh] flex-col overflow-hidden bg-sky text-ink">
      {ready ? <TripField scenario={s} stage={stage} slot={slot} floor={floor} color="#ffffff" /> : null}
      <div className="page relative grid flex-1 gap-x-16 gap-y-8 pt-24 lg:grid-cols-12 lg:pt-[100px]">
        <div className="flex min-w-0 flex-col lg:col-span-7">
          <div className="flex items-center justify-between gap-6">
            <h1 className="text-[clamp(2rem,4.2vw,4rem)] leading-none tracking-[-0.045em]">{monthName(s.month)}</h1>
            <div className="flex gap-2">
              <button type="button" aria-label="Earlier month" disabled={s.month === LAB.months[0]!.m} onClick={() => move(-1)} className={round}><ChevronLeft size={22} aria-hidden /></button>
              <button type="button" aria-label="Later month" disabled={s.month === LAB.months.at(-1)!.m} onClick={() => move(1)} className={round}><ChevronRight size={22} aria-hidden /></button>
            </div>
          </div>
          <div className="mt-5"><Months month={s.month} off={s.off} onChange={(m) => setScenario({ month: m })} /></div>
          <div ref={slot} role="img" aria-label={sentence} className="mt-6 min-h-[230px] flex-1 lg:min-h-[180px]" />
          <p className="mt-4 text-[14px] leading-snug text-ink/75">Each dot is {count(TRIPS_PER_DOT)} real trips. Each bar is one month’s charges, and the white part is what this query leaves out. This is a what-if: no real report is known to have lost them.</p>
        </div>

        <div className="min-w-0 lg:col-span-5">
          <p className="text-lead text-ink/75">Left out of the report</p>
          <p className="text-figure font-semibold"><Ticker value={r.missing} format={dollars} /></p>
          <p className="mt-2 text-lead lg:min-h-[2.9em]" aria-live="polite">{sentence}</p>
          <fieldset className="mt-4 border-t border-ink/15">
            <legend className="sr-only">What the query knows</legend>
            {LAB.rules.map((rule, i) => (
              <div key={rule.id} className="flex items-center justify-between gap-4 border-b border-ink/10 py-[3px]">
                <RuleSwitch name={rule.name} known={s.off[i] !== "1"} disabled={!live[i]} note={note(i)} onToggle={() => toggleRule(i)} />
                <span className="nums text-[15px] text-ink/75">{live[i] && note(i) === undefined ? exact(alone(i)![3]) : ""}</span>
              </div>
            ))}
          </fieldset>
          <p className="mt-3 min-h-[2.8em] text-[14px] leading-snug text-ink/75">{r.twice > 0 ? `Some trips need more than one of these rules, so adding the rows would count ${exact(r.twice)} twice.` : "The amount beside each rule is what you lose by missing it alone."}</p>
          <div className="mt-4 flex flex-wrap gap-2.5">
            {PREVIEW ? null : <button type="button" onClick={() => copy(new URL(labHref(s), window.location.href).href)} className="inline-flex min-h-12 items-center gap-2 rounded-full bg-paper px-6 font-medium transition-transform duration-200 ease-out-soft hover:scale-[1.03] active:scale-[0.97]">{copied ? <Check size={18} aria-hidden /> : <Link2 size={18} aria-hidden />}{copied ? "Link copied" : "Copy link"}</button>}
            <button type="button" onClick={save} disabled={isSaved} className="inline-flex min-h-12 items-center gap-2 rounded-full px-6 ring-2 ring-inset ring-ink font-medium transition-transform duration-200 ease-out-soft hover:scale-[1.03] active:scale-[0.97] disabled:scale-100 disabled:opacity-60"><Bookmark size={18} aria-hidden fill={isSaved ? "currentColor" : "none"} />{isSaved ? "Saved" : "Save view"}</button>
            <button type="button" onClick={() => setScenario({ off: "00000" })} disabled={!missed.length} className="min-h-12 rounded-full px-4 font-medium text-ink/75 transition-colors duration-200 hover:text-ink disabled:opacity-40">Switch all on</button>
          </div>
      {saved.length || gone ? (
        <div className="mt-4 flex flex-wrap items-center gap-2" aria-label="Saved views" role="group">
          <AnimatePresence initial={false} mode="popLayout">
            {saved.map((x) => (
              <motion.div layout key={encode(x)} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.8 }} transition={spring} className={`flex items-center rounded-full ${same(x, s) ? "bg-paper" : "bg-paper/40"}`}>
                <button type="button" onClick={() => setScenario(x)} className="min-h-11 rounded-full pl-4 pr-1 text-[15px]">{shortMonth(x.month)}, <span className="nums">{dollars(result(x).missing)}</span></button>
                <button type="button" onClick={() => remove(x)} aria-label={`Delete ${monthName(x.month)}, ${dollars(result(x).missing)}`} className="flex size-11 items-center justify-center rounded-full text-ink/75 hover:text-ink"><X size={16} aria-hidden /></button>
              </motion.div>
            ))}
          </AnimatePresence>
          {gone ? <p role="status" className="flex items-center gap-3 pl-2 text-[15px] text-ink/75">Deleted. <button type="button" onClick={undo} className="min-h-11 font-medium text-ink underline underline-offset-4">Undo</button></p> : null}
        </div>
      ) : <p className="mt-3 hidden text-[14px] text-ink/75 lg:block">Keys: 1 to 5 flip a rule, left and right change the month, S saves.</p>}
        </div>
      </div>

      <div ref={floor} aria-hidden className="h-[190px] shrink-0 lg:h-[clamp(96px,15svh,170px)]" />
    </section>
  );
}
