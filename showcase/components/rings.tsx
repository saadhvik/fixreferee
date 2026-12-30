"use client";
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { motion, useInView, useReducedMotion, useSpring } from "motion/react";
import { MONTHS } from "@/lib/data";
import { count, monthName } from "@/lib/format";

const SIZE = 440, MID = SIZE / 2, INNER = 92, OUTER = 200, REACH = 50;
const TOP = Math.max(...MONTHS.map(([, trips]) => trips));
const turn = 360 / MONTHS.length;
const point = (r: number, i: number) => { const a = ((i * turn - 90) * Math.PI) / 180; return [(MID + r * Math.cos(a)).toFixed(2), (MID + r * Math.sin(a)).toFixed(2)] as const; };
const spoke = (from: number, to: number, i: number) => { const [a, b] = point(from, i), [c, d] = point(to, i); return `M${a} ${b}L${c} ${d}`; };
const length = (trips: number) => (trips / TOP) * REACH;

/** The two counts, one ring each. They turn until every month lines up, because every month matched. */
export function Rings() {
  const box = useRef<HTMLDivElement>(null);
  const seen = useInView(box, { once: true, amount: 0.5 });
  const still = useReducedMotion();
  const first = useSpring(-34, { stiffness: 38, damping: 11 });
  const second = useSpring(52, { stiffness: 38, damping: 11 });
  const [at, setAt] = useState<number | null>(null);
  useEffect(() => {
    if (still) { first.jump(0); second.jump(0); } else if (seen) { first.set(0); second.set(0); }
  }, [seen, still, first, second]);

  const aim = (e: PointerEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const angle = (Math.atan2(e.clientY - r.top - r.height / 2, e.clientX - r.left - r.width / 2) * 180) / Math.PI + 90;
    setAt(((Math.round(angle / turn) % MONTHS.length) + MONTHS.length) % MONTHS.length);
  };
  const key = (e: KeyboardEvent) => {
    const by = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
    if (by) { e.preventDefault(); setAt(((at ?? (by > 0 ? -1 : 0)) + by + MONTHS.length) % MONTHS.length); }
  };
  const picked = at === null ? null : MONTHS[at]!;

  return (
    <figure className="mt-12 flex flex-col gap-x-10 gap-y-6 sm:flex-row sm:items-center">
      <div ref={box} role="slider" tabIndex={0} aria-label="Trips in each month" aria-valuemin={0} aria-valuemax={MONTHS.length - 1} aria-valuenow={at ?? 0}
        aria-valuetext={picked ? `${monthName(picked[0])}, ${count(picked[1])} trips` : "58 months"} onPointerMove={aim} onPointerDown={aim} onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)} onKeyDown={key}
        className="relative aspect-square w-full max-w-[400px] shrink-0 cursor-crosshair touch-pan-y rounded-full focus-visible:outline-offset-[18px]">
        <svg viewBox={`0 0 ${SIZE} ${SIZE}`} aria-hidden className="size-full overflow-visible">
          <motion.g style={{ rotate: first, transformOrigin: `${MID}px ${MID}px` }} strokeWidth="5" strokeLinecap="round">
            {MONTHS.map(([m, trips], i) => <path key={m} d={spoke(OUTER, OUTER - length(trips), i)} stroke={at === i ? "#0b0b0c" : "#fff"} />)}
          </motion.g>
          <motion.g style={{ rotate: second, transformOrigin: `${MID}px ${MID}px` }} strokeWidth="2.5" strokeLinecap="round" stroke="#0b0b0c">
            {MONTHS.map(([m, trips], i) => <path key={m} d={spoke(INNER, INNER + length(trips), i)} strokeWidth={at === i ? 5 : 2.5} />)}
          </motion.g>
          <g className="fill-ink text-[14px] font-medium" textAnchor="middle" dominantBaseline="middle">
            {MONTHS.map(([m], i) => { const [x, y] = point(OUTER + 17, i); return m.endsWith("-01") ? <text key={m} x={x} y={y}>{m.slice(0, 4)}</text> : null; })}
          </g>
        </svg>
        <p aria-hidden className="nums pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center leading-tight">
          <span className="text-[clamp(1.05rem,1.6vw,1.45rem)] font-semibold tracking-[-0.03em]">{picked ? count(picked[1]) : "58 months"}</span>
          <span className="mt-1 text-[13px] text-ink/75">{picked ? monthName(picked[0]) : "2 counts"}</span>
        </p>
      </div>
      <figcaption className="max-w-[30ch] text-[15px] leading-relaxed text-ink/75">Each line is a month, and a longer line is more trips. White is the count in DuckDB, black is the count in Athena. Point at any month to read it.</figcaption>
    </figure>
  );
}
