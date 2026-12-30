"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useReducedMotion } from "motion/react";
import { LAB } from "@/lib/data";
import { count, dollars, monthName } from "@/lib/format";
import { labHref } from "@/lib/routes";
import { START, result } from "@/lib/scenario";
import { getScenario, setScenario, toggleRule, useScenario } from "@/lib/store";
import { RuleSwitch } from "@/components/rule-switch";
import { Ticker } from "@/components/ticker";
import { TripField } from "@/components/trip-field";

const ZONE_FEE = "00100";
// The $1.75 airport fee became $2.00 in March 2026, so no September trip needs it. The Lab has all five.
const SHOWN = LAB.rules.map((rule, i) => ({ ...rule, i })).filter((rule) => rule.id !== "airport_175");

export function Hero() {
  const stage = useRef<HTMLElement>(null), slot = useRef<HTMLDivElement>(null), floor = useRef<HTMLDivElement>(null);
  const scenario = useScenario();
  const r = result(scenario);
  const still = useReducedMotion();
  const [ready, setReady] = useState(false);
  const touched = useRef(false);

  // The page makes its point by itself, once: the dots settle, then one switch flips. Any touch cancels it.
  useEffect(() => {
    setScenario({ month: START.month }); setReady(true);
    if (getScenario().off !== START.off) return;
    const t = setTimeout(() => { if (!touched.current) setScenario({ off: ZONE_FEE }); }, still ? 0 : 2300);
    return () => clearTimeout(t);
  }, [still]);
  const flip = (i: number) => { touched.current = true; toggleRule(i); };
  const missed = LAB.rules.filter((_, i) => scenario.off[i] === "1").map((x) => x.name);

  return (
    <section id="home" ref={stage} className="relative flex min-h-[100svh] flex-col overflow-hidden bg-sky text-ink">
      {ready ? <TripField scenario={scenario} stage={stage} slot={slot} floor={floor} color="#ffffff" /> : null}
      <div className="page relative pt-24 [container-type:inline-size] lg:pt-[104px] short:pt-[84px]">
        <h1 className="text-[2.75rem] leading-[0.94] tracking-[-0.052em] sm:text-[7.6cqw] lg:text-[min(7.9cqw,13.4svh)] short:text-[min(7cqw,11.4svh)]">Miss one fee, and the report quietly shrinks.</h1>
        <div className="mt-4 flex flex-wrap items-end justify-between gap-x-16 gap-y-3 lg:mt-5 short:mt-3">
          <p className="max-w-[62ch] text-[1.02rem] leading-[1.4] lg:text-lead">Each dot is 1,000 real New York taxi trips from September 2026. Switch off a fee the query should know, and those trips fall out of the report.</p>
          <p className="hidden max-w-[36ch] text-[15px] leading-[1.4] text-ink/80 lg:block">This is a what-if, counted on real trips. No real report is known to have lost them.</p>
        </div>
      </div>
      <div ref={slot} role="img" aria-label={`${count(r.shownTrips)} trips in the report, ${count(r.missingTrips)} left out`} className="page mt-5 min-h-[clamp(140px,21svh,300px)] flex-1 lg:mt-6 short:mt-3 short:min-h-[100px]" />
      <div className="page relative mt-4 grid gap-x-12 gap-y-4 lg:mt-6 lg:grid-cols-12 short:mt-3">
        <div className="min-w-0 lg:col-span-5">
          <p className="text-[1.02rem] lg:text-lead">{monthName(scenario.month)}’s report shows</p>
          <p aria-hidden className="text-figure font-semibold"><Ticker value={r.shown} format={dollars} /></p>
          <p aria-hidden className="mt-1 text-[1.02rem] lg:text-lead">
            {r.missingTrips === 1 ? "All but one trip is in it" : <><Ticker value={r.missing} format={dollars} className="font-semibold" /> left out, from <Ticker value={r.missingTrips} format={count} /> trips</>}
          </p>
          <p className="sr-only" aria-live="polite">The report shows {dollars(r.shown)}. {dollars(r.missing)} is left out{missed.length ? `, because the query missed ${missed.join(" and ")}` : ""}.</p>
        </div>
        <fieldset className="min-w-0 lg:col-span-7">
          <legend className="text-[1.02rem] lg:text-lead">What the query knows</legend>
          <div className="mt-1 grid grid-cols-2 gap-x-4 sm:flex sm:flex-wrap sm:gap-x-7 lg:mt-2 lg:gap-y-1">
            {SHOWN.map((rule) => <RuleSwitch key={rule.id} name={rule.name} known={scenario.off[rule.i] !== "1"} onToggle={() => flip(rule.i)} />)}
            <Link href={labHref(scenario)} className="col-span-2 mt-2 inline-flex min-h-12 items-center justify-center rounded-full bg-paper px-6 text-[16px] font-medium transition-transform duration-200 ease-out-soft hover:scale-[1.03] active:scale-[0.97] sm:mt-0">Try it on 20 months in the Lab</Link>
          </div>
        </fieldset>
        <p className="text-[14px] leading-snug text-ink/80 lg:hidden">This is a what-if, counted on real trips. No real report is known to have lost them.</p>
      </div>
      <div ref={floor} aria-hidden className="h-[84px] shrink-0 lg:h-[clamp(64px,11svh,120px)] short:h-[52px]" />
    </section>
  );
}
