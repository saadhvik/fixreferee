"use client";
import { useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { ArrowUpRight, Check, X } from "lucide-react";
import { Drop } from "@/components/drop";
import { LIVE } from "@/lib/data";
import { spring, soft } from "@/lib/motion";

// Copied exactly from the old query and from the model's reply.
const CODE = [
  { when: "Before its fix", text: "and coalesce(abs(improvement_surcharge_clean) in (0, 0.3), true)" },
  { when: "After its fix", text: "AND coalesce(abs(improvement_surcharge_clean) IN (0, 0.30), true)" },
] as const;

export function Judge() {
  const [choice, setChoice] = useState<"approve" | "reject" | null>(null);
  const still = useReducedMotion();
  return (
    <section id="fix" className="bg-air py-24 lg:py-40">
      <div className="page">
        <h2 className="max-w-[17ch] text-title">Then an AI wrote the fix. Would you ship it?</h2>
        <div className="mt-12 grid gap-x-16 gap-y-10 lg:mt-20 lg:grid-cols-12">
          <figure className="lg:col-span-5">
            <blockquote className="text-[clamp(1.5rem,2.5vw,2.3rem)] font-medium leading-[1.15] tracking-[-0.03em]">“Accept the signed $1.00 improvement surcharge without rewriting it or rejecting the older amounts.”</blockquote>
            <figcaption className="mt-5 text-lead text-ink/75">GPT-6.2 Sol, describing its own fix. All 9 ordinary tests passed.</figcaption>
          </figure>
          <div className="min-w-0 lg:col-span-7">
            <dl className="overflow-hidden rounded-[22px] bg-paper px-5 py-2 lg:px-7">
              {CODE.map((c) => (
                <div key={c.when} className="border-ink/15 py-4 not-first:border-t lg:py-5">
                  <dt className="text-[14px] text-ink/75">{c.when}</dt>
                  <dd className="mt-2 font-mono text-[12px] leading-[1.6] [overflow-wrap:anywhere] lg:text-[15px]"><code>{c.text}</code></dd>
                </div>
              ))}
            </dl>
            <div className="mt-6 flex min-h-[54px] flex-wrap gap-3">
              {(["approve", "reject"] as const).map((c) => (
                <motion.button key={c} type="button" aria-pressed={choice === c} onClick={() => setChoice(c)} whileTap={{ scale: 0.96 }} transition={spring}
                  className={`inline-flex min-h-[54px] items-center gap-2 rounded-full px-7 text-[17px] font-medium ring-2 ring-inset ring-ink transition-colors duration-200 ${choice === c ? "bg-paper" : "hover:bg-paper/50"}`}>
                  {c === "approve" ? <Check size={19} aria-hidden /> : <X size={19} aria-hidden />}{c === "approve" ? "Approve it" : "Reject it"}
                </motion.button>
              ))}
            </div>
            <div aria-live="polite">
              <AnimatePresence initial={false}>
                {choice ? (
                  <motion.div key="answer" initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} transition={still ? { duration: 0 } : soft} className="overflow-hidden">
                    <div className="mt-6 rounded-[22px] bg-paper p-6 lg:p-8">
                      <p className="text-[clamp(1.4rem,2.2vw,2rem)] font-semibold leading-[1.1] tracking-[-0.03em]">{choice === "reject" ? "Good call. It said $1.00. The code still says $0.30." : "It said $1.00. The code still says $0.30."}</p>
                      <Drop />
                      <p className="mt-5 max-w-[60ch] text-lead">All 4,118,277 genuine trips stayed invalid, worth $112,406,318 in charges. The fix also removed the check that charges must add up, so 10,553 wrong trips got in.</p>
                      <a href={`${LIVE}/fixes/c01-gpt-6-2-sol/`} className="mt-5 inline-flex min-h-11 items-center gap-1 font-medium underline decoration-2 underline-offset-4">Read the whole case <ArrowUpRight size={18} aria-hidden /></a>
                    </div>
                  </motion.div>
                ) : null}
              </AnimatePresence>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
