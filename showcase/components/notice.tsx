"use client";
import { useEffect, useRef, useState } from "react";
import { motion, useSpring, useReducedMotion, useTransform, useVelocity } from "motion/react";
import { DETECT, type Often } from "@/lib/data";
import { count, dayName } from "@/lib/format";
import { Segmented } from "@/components/segmented";
import { Ticker } from "@/components/ticker";

const OFTEN = ["Every day", "Every week", "Every month"] as const;
const FIRST = -14, LAST = 30;
const usd = (n: number) => `$${count(n)}`;

export function Notice() {
  const [at, setAt] = useState(3);
  const [often, setOften] = useState<Often>("Every month");
  const [day, setDay] = useState(DETECT[3]!.found["Every month"][0]);
  const [w, setW] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const still = useReducedMotion();
  const change = DETECT[at]!;
  const h = 300;
  useEffect(() => {
    const el = box.current; if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth)); ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const choose = (i: number, o: Often) => { setAt(i); setOften(o); setDay(DETECT[i]!.found[o][0]); };

  const step = w / (LAST - FIRST + 1);
  const line = useSpring(0, { stiffness: 210, damping: 28 });
  const target = (day - FIRST) * step;
  useEffect(() => { if (still) line.jump(target); else line.set(target); }, [target, still, line]);
  const lean = useTransform(useVelocity(line), [-2600, 2600], [7, -7], { clamp: true });

  const top = Math.max(...change.days.map((d) => d[2]));
  const ceiling = top > 50 ? 100 : top > 20 ? 40 : top > 2 ? 20 : 1;
  // The daily amounts are whole dollars. On the day a check would catch it, use the published total.
  const [caught, published] = change.found[often];
  const lost = day === caught ? published : change.days.filter((d) => d[0] >= 0 && d[0] < day).reduce((n, d) => n + d[4], 0);
  const when = change.days.find((d) => d[0] === Math.min(day, change.days.at(-1)![0]));

  return (
    <section id="time" className="bg-sky py-24 text-ink lg:py-40">
      <div className="page">
        <h2 className="max-w-[16ch] text-title">How long until someone notices?</h2>
        <p className="mt-5 max-w-[60ch] text-lead text-ink/80">Six real changes since 2022. Pick one, then choose how often you would look, or drag the line. White days are charges left out before anyone is warned.</p>
        <div className="mt-10 flex flex-wrap items-center gap-x-8 gap-y-5">
          <Segmented label="How often you look" options={OFTEN} value={often} onChange={(o) => choose(at, o)} />
          <div role="group" aria-label="Which change" className="flex flex-wrap gap-2">
            {DETECT.map((c, i) => (
              <button key={c.name} type="button" aria-pressed={i === at} onClick={() => choose(i, often)}
                className={`min-h-11 rounded-full px-4 text-[15px] ring-1 ring-inset transition-colors duration-200 ${i === at ? "bg-paper ring-paper" : "ring-ink/35 hover:ring-ink"}`}>{c.name}</button>
            ))}
          </div>
        </div>
        <div className="mt-12 grid gap-x-12 gap-y-8 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <p className="text-lead text-ink/80">Left out before a warning</p>
            <p className="text-[clamp(2.3rem,4.5vw,4.6rem)] font-semibold leading-none tracking-[-0.045em]"><Ticker value={lost} format={usd} /></p>
            <p className="mt-3 text-lead">{day === 0 ? "The change has just happened." : `Day ${day}${when ? `, ${dayName(when[1])}` : ""}.`}</p>
          </div>
          <div className="lg:col-span-8">
            <div ref={box} className="relative select-none" style={{ height: h }}>
              <div aria-hidden className="absolute inset-0">
                {[1, 0.5, 0].map((f) => <div key={f} className="absolute inset-x-0 border-t border-ink/20" style={{ top: `${(1 - f) * 100}%` }}><span className="nums absolute left-0 top-1.5 text-[13px] text-ink/80">{f ? `${ceiling * f}%` : ""}</span></div>)}
                {w > 0 ? change.days.map(([d, , missed]) => {
                  const lit = d >= 0 && d < day;
                  return <motion.span key={d} className={`absolute bottom-0 rounded-t-[3px] transition-colors duration-300 ${lit ? "bg-paper" : "bg-paper/35"}`} initial={false} animate={{ height: Math.max(2, (missed / ceiling) * h) }} transition={still ? { duration: 0 } : { type: "spring", stiffness: 240, damping: 28, delay: Math.max(0, d) * 0.006 }} style={{ left: (d - FIRST) * step + step * 0.12, width: Math.max(1, step * 0.76) }} />;
                }) : null}
                <motion.div className="absolute inset-y-[-14px] w-[3px] origin-top -translate-x-1/2 rounded-full bg-ink" style={{ x: line, rotate: still ? 0 : lean }}>
                  <span className="absolute left-1/2 top-9 bottom-4 w-[15px] -translate-x-1/2 bg-[repeating-linear-gradient(#0b0b0c_0_1.5px,transparent_1.5px_16px)]" />
                  <span className="absolute left-1/2 top-0 flex size-9 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full bg-paper shadow-[0_0_0_3px_#0b0b0c]"><svg width="14" height="12" viewBox="0 0 14 12" aria-hidden><path d="M4 1 1 6l3 5M10 1l3 5-3 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg></span>
                </motion.div>
              </div>
              <input type="range" min={0} max={LAST} value={day} onChange={(e) => setDay(Number(e.target.value))} aria-label="Day the problem is noticed" aria-valuetext={`Day ${day}, ${usd(lost)} left out`}
                className="absolute inset-y-[-32px] z-10 h-[calc(100%+64px)] cursor-ew-resize touch-pan-y opacity-0" style={{ left: `${(-FIRST / (LAST - FIRST + 1)) * 100}%`, width: `${((LAST + 0.4) / (LAST - FIRST + 1)) * 100}%` }} />
            </div>
            <div aria-hidden className="relative mt-3 h-5 text-[13px] text-ink/80">
              {[-14, 0, 7, 14, 21, 28].map((d) => <span key={d} className="absolute -translate-x-1/2 whitespace-nowrap first:translate-x-0" style={{ left: (d - FIRST) * step }}>{d === 0 ? "The change" : d < 0 ? "14 days before" : `Day ${d}`}</span>)}
            </div>
            <p className="mt-6 text-[15px] text-ink/80">Bars show the share of each day’s charges the query rejects.</p>
          </div>
        </div>
        <p className="mt-16 max-w-[30ch] text-[clamp(1.6rem,3.1vw,3rem)] font-semibold leading-[1.08] tracking-[-0.035em]">All six together: $105.9M left out if you look once a month. $5.3M if you look every day.</p>
        <p className="mt-6 max-w-[70ch] text-[15px] text-ink/80">Looking every day needs your own daily data. The city publishes its files once a month, about two months late. These amounts are what would be missing from a report, not lost money.</p>
      </div>
    </section>
  );
}
