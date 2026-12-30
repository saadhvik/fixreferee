"use client";
import { useRef } from "react";
import { motion } from "motion/react";
import { LAB } from "@/lib/data";
import { dollars, monthName, shortMonth } from "@/lib/format";
import { spring } from "@/lib/motion";
import { clean, result } from "@/lib/scenario";

type Month = (typeof LAB.months)[number];
const TOP = Math.max(...LAB.months.map((m) => m.c));
const index = (m: string) => Number(m.slice(0, 4)) * 12 + Number(m.slice(5));
// The months come in three runs with gaps between them. The gaps are drawn, so nobody reads it as one unbroken line.
const RUNS = LAB.months.reduce<Month[][]>((runs, m) => {
  const last = runs.at(-1)?.at(-1);
  if (last && index(m.m) - index(last.m) === 1) runs.at(-1)!.push(m); else runs.push([m]);
  return runs;
}, []);

/** Each bar is a month's charges. The white part is what these switches would leave out. */
export function Months({ month, off, onChange }: { month: string; off: string; onChange: (m: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const at = LAB.months.findIndex((m) => m.m === month);
  const nearest = (x: number) => {
    let best = month, gap = Infinity;
    box.current?.querySelectorAll<HTMLElement>("[data-m]").forEach((el) => {
      const r = el.getBoundingClientRect(), d = Math.abs(r.left + r.width / 2 - x);
      if (d < gap) { gap = d; best = el.dataset.m ?? best; }
    });
    if (best !== month) onChange(best);
  };
  return (
    <div>
      <div ref={box} role="slider" tabIndex={0} aria-label="Month" aria-valuemin={0} aria-valuemax={LAB.months.length - 1} aria-valuenow={at} aria-valuetext={monthName(month)}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); nearest(e.clientX); }}
        onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) nearest(e.clientX); }}
        onKeyDown={(e) => { const m = e.key === "Home" ? LAB.months[0] : e.key === "End" ? LAB.months.at(-1) : undefined; if (m) { e.preventDefault(); onChange(m.m); } }}
        className="flex cursor-ew-resize touch-pan-y select-none gap-4 rounded-[10px] sm:gap-9">
        {RUNS.map((run) => (
          <div key={run[0]!.m} style={{ flexGrow: run.length, flexBasis: 0 }}>
            <div className="flex h-[84px] items-end gap-[3px] sm:gap-[5px] lg:h-[96px]">
              {run.map((m) => (
                <div key={m.m} data-m={m.m} className={`relative flex-1 overflow-hidden rounded-t-[4px] transition-colors duration-200 ${m.m === month ? "bg-paper/35 outline-2 outline-offset-2 outline-ink" : "bg-paper/35"}`} style={{ height: `${(m.c / TOP) * 100}%` }}>
                  <motion.div className="absolute inset-0 origin-bottom bg-paper" initial={false} animate={{ scaleY: result(clean({ month: m.m, off })).share }} transition={spring} />
                </div>
              ))}
            </div>
            <p aria-hidden className="mt-2 flex justify-between text-[13px] text-ink/75"><span>{shortMonth(run[0]!.m)}</span><span className="hidden sm:inline">{shortMonth(run.at(-1)!.m)}</span></p>
          </div>
        ))}
      </div>
      <p className="sr-only">{monthName(month)}: {dollars(result(clean({ month, off })).missing)} left out.</p>
    </div>
  );
}
