"use client";
import { useRef, useState } from "react";
import { AnimatePresence, motion, useMotionValueEvent, useReducedMotion, useScroll, useTransform } from "motion/react";
import { RECEIPT } from "@/lib/data";
import { exact } from "@/lib/format";
import { soft, stamp } from "@/lib/motion";

const STEPS = [
  { title: "Take one real ride.", body: `${RECEIPT.pickup}. ${RECEIPT.miles} miles, on the first night of a higher surcharge.` },
  { title: "Its charges add up.", body: "Every line sums to the total, to the cent. That is how you know a trip is genuine." },
  { title: "The query knew the old price.", body: "The improvement surcharge had just risen to $1.00. The query still allowed only $0.00 or $0.30." },
  { title: "So it threw the ride away.", body: "It marked this trip invalid, along with 4.1 million other genuine ones. It raised no error." },
];

export function Receipt() {
  const track = useRef<HTMLElement>(null);
  const still = useReducedMotion();
  const [step, setStep] = useState(0);
  const { scrollYProgress } = useScroll({ target: track, offset: ["start start", "end end"] });
  const slide = useTransform(scrollYProgress, [0, 0.2, 0.88, 1], ["-74%", "0%", "0%", "135%"]);
  const tilt = useTransform(scrollYProgress, [0.2, 0.88, 1], [0, -2, -19]);
  useMotionValueEvent(scrollYProgress, "change", (p) => setStep(p < 0.24 ? 0 : p < 0.45 ? 1 : p < 0.66 ? 2 : 3));
  const now = STEPS[step]!;
  let running = 0;

  return (
    <section id="receipt" ref={track} className="relative h-[420vh] bg-air text-ink">
      <div className="sticky top-0 flex h-[100svh] items-center overflow-hidden">
        <div className="page grid items-center gap-x-16 gap-y-6 pt-16 lg:grid-cols-12 lg:pt-10">
          <div className="relative min-h-[176px] min-w-0 lg:col-span-7 lg:min-h-[420px]">
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.div key={step} initial={{ opacity: 0, y: still ? 0 : 26 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: still ? 0 : -26 }} transition={soft}>
                <h2 className="max-w-[11ch] text-[clamp(2.3rem,6.6vw,7rem)] leading-[0.95] tracking-[-0.05em] max-lg:max-w-none">{now.title}</h2>
                <p className="mt-3 max-w-[42ch] text-lead text-ink/75 lg:mt-7">{now.body}</p>
              </motion.div>
            </AnimatePresence>
            <ol aria-hidden className="mt-6 hidden gap-2 lg:absolute lg:bottom-0 lg:flex">
              {STEPS.map((s, i) => <li key={s.title} className="h-1 w-12 overflow-hidden rounded-full bg-paper/50"><motion.span className="block h-full origin-left bg-paper" initial={false} animate={{ scaleX: i <= step ? 1 : 0 }} transition={soft} /></li>)}
            </ol>
          </div>
          <div className="mx-auto w-[min(440px,86vw,56svh)] lg:col-span-5">
            <div aria-hidden className="relative z-10 -mx-5 flex h-5 items-center rounded-full bg-sky px-3 shadow-[inset_0_0_0_2px_#0b0b0c]"><span className="h-[5px] w-full rounded-full bg-ink" /></div>
            <div className="-mt-2.5 [clip-path:inset(0_-100vw_-200vh_-100vw)]">
              <motion.div style={still ? undefined : { y: slide, rotate: tilt }} className="relative origin-top">
                <motion.div initial={false} animate={{ backgroundColor: step === 3 ? "#d9f0ff" : "#ffffff" }} transition={soft} className="torn feed px-5 pb-9 pt-7 font-mono text-[13px] leading-none text-ink lg:text-[clamp(13px,1.8svh,16px)]">
                  <p className="text-center font-sans text-[17px] font-semibold tracking-tight">New York yellow taxi</p>
                  <p className="mt-2 text-center">{RECEIPT.pickup}</p>
                  <dl className="nums mt-5 border-t border-dashed border-ink/50 pt-3">
                    {RECEIPT.charges.map(([name, cents]) => {
                      running += cents;
                      const hot = name === "Improvement surcharge" && step >= 2;
                      return (
                        <div key={name} className="relative flex justify-between px-2 py-[7px] lg:py-[1.05svh]">
                          <motion.span aria-hidden initial={false} animate={{ scaleX: hot ? 1 : 0 }} transition={soft} className="absolute inset-0 origin-left bg-sky" />
                          <dt className="relative">{name}</dt><dd className="relative">{exact(cents)}</dd>
                        </div>
                      );
                    })}
                    <div className="mt-3 flex justify-between border-t border-ink px-2 pt-4 text-[17px] font-semibold"><dt>Total</dt><dd>{exact(RECEIPT.total)}</dd></div>
                  </dl>
                  <motion.p initial={false} animate={{ opacity: step >= 1 ? 1 : 0 }} className="mt-4 px-2">Lines add up to {exact(running)}</motion.p>
                  <p className="mt-4 px-2 text-[11px] leading-snug">Row {RECEIPT.row.toLocaleString("en-US")} of {RECEIPT.file}</p>
                </motion.div>
                <motion.p aria-hidden initial={false} animate={step === 3 ? { opacity: 1, scale: 1, rotate: -13 } : { opacity: 0, scale: still ? 1 : 1.9, rotate: -13 }} transition={stamp}
                  className="absolute inset-x-0 top-[42%] mx-auto w-fit rounded-[6px] border-[5px] border-ink bg-paper px-6 py-2 text-[clamp(38px,6.4svh,60px)] font-bold tracking-tight text-ink">Invalid</motion.p>
              </motion.div>
            </div>
          </div>
        </div>
      </div>
      <p className="sr-only">{STEPS.map((s) => `${s.title} ${s.body}`).join(" ")}</p>
    </section>
  );
}
