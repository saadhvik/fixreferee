"use client";
import { useMemo, useState } from "react";
import { LayoutGroup, motion } from "motion/react";
import { ArrowUpRight, X } from "lucide-react";
import { FIXES, LIVE, type Fix, type Verdict } from "@/lib/data";
import { Segmented } from "@/components/segmented";

const JUDGES = ["Ordinary tests", "FixReferee"] as const;
const COLUMNS: { key: Verdict; name: string }[] = [{ key: "APPROVE", name: "Approved" }, { key: "NEEDS_HUMAN", name: "Sent to a person" }, { key: "REJECT", name: "Rejected" }];
const LABEL = { good: "a good fix", bad: "a wrong fix", unknown: "never settled" } as const;
const VERDICT: Record<Verdict, string> = { APPROVE: "approved it", NEEDS_HUMAN: "sent it to a person", REJECT: "rejected it" };
// Shape carries the meaning, not colour: solid is good, crossed out is wrong, striped is not settled.
const LOOK = {
  bad: "ring-2 ring-inset ring-ink bg-[linear-gradient(45deg,transparent_47%,#0b0b0c_47%_53%,transparent_53%),linear-gradient(-45deg,transparent_47%,#0b0b0c_47%_53%,transparent_53%)]",
  good: "bg-paper",
  unknown: "ring-2 ring-inset ring-paper bg-[repeating-linear-gradient(45deg,#fff_0_3px,transparent_3px_8px)]",
} as const;

export function Sort() {
  const [judge, setJudge] = useState<(typeof JUDGES)[number]>("Ordinary tests");
  const fixes = useMemo(() => FIXES.fixes.filter((f) => !f.later).sort((a, b) => (a.slug < b.slug ? -1 : 1)), []);
  const [picked, setPicked] = useState<Fix | null>(null);
  const seen = judge === "FixReferee";
  const verdict = (f: Fix) => (seen ? f.referee : f.tests);

  return (
    <section id="fixes" className="bg-sky py-24 lg:py-40">
      <div className="page">
        <div className="grid items-end gap-x-16 gap-y-6 lg:grid-cols-12">
          <h2 className="text-title lg:col-span-8">{seen ? "FixReferee approved none of the 10 wrong ones." : "Ordinary tests approved all 40, including 10 wrong ones."}</h2>
          <p className="max-w-[52ch] text-lead text-ink/75 lg:col-span-4">Forty real AI fixes for changes like this. FixReferee checks each one against the city’s original files, with frozen rules and no AI. It never merges anything. A person decides.</p>
        </div>
        <div className="mt-9 flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
          <Segmented label="Who judges the fixes" options={JUDGES} value={judge} onChange={setJudge} />
          <ul className="flex flex-wrap gap-x-6 gap-y-2 text-[15px]">
            {(["bad", "good", "unknown"] as const).map((k) => <li key={k} className="flex items-center gap-2"><span aria-hidden className={`size-4 rounded-[5px] ${LOOK[k]}`} />{k === "bad" ? "Wrong" : k === "good" ? "Good" : "Not settled"}</li>)}
          </ul>
        </div>
        <LayoutGroup>
          <div className="mt-8 grid gap-x-10 gap-y-8 md:grid-cols-3">
            {COLUMNS.map((c) => {
              const inside = fixes.filter((f) => verdict(f) === c.key);
              return (
                <motion.div layout="position" key={c.key} className="border-t-2 border-ink pt-4">
                  <h3 className="flex items-baseline justify-between text-[19px] tracking-[-0.02em]"><span>{c.name}</span><span className="nums">{inside.length}</span></h3>
                  <div className="mt-4 flex min-h-[46px] flex-wrap content-start gap-2 md:min-h-[210px]">
                    {inside.map((f) => (
                      <motion.button key={f.slug} layoutId={f.slug} type="button" onClick={() => setPicked(f)} aria-pressed={picked?.slug === f.slug}
                        aria-label={`${f.model}. ${f.title}. ${LABEL[f.label]}`} whileHover={{ scale: 1.1 }} whileTap={{ scale: 0.92 }}
                        transition={{ type: "spring", stiffness: 210, damping: 24, delay: 0 }}
                        className={`size-[46px] rounded-[11px] ${LOOK[f.label]} ${picked?.slug === f.slug ? "outline-3 outline-offset-3 outline-ink" : ""}`} />
                    ))}
                  </div>
                </motion.div>
              );
            })}
          </div>
        </LayoutGroup>
        <div aria-live="polite" className={`mt-6 min-h-[76px] rounded-[18px] px-6 py-5 text-[16px] leading-relaxed transition-colors duration-200 ${picked ? "sticky bottom-4 z-10 bg-paper" : "bg-paper/35"}`}>
          {picked ? (
            <div className="flex items-start justify-between gap-4"><p>{picked.model} on “{picked.title.replaceAll("`", "")}”. It was {LABEL[picked.label]}. Ordinary tests {VERDICT[picked.tests]}. FixReferee {VERDICT[picked.referee]}. <a className="inline-flex items-center gap-0.5 font-medium underline underline-offset-4" href={`${LIVE}/fixes/${picked.slug}/`}>Read this fix <ArrowUpRight size={16} aria-hidden /></a></p>
              <button type="button" onClick={() => setPicked(null)} aria-label="Close these details" className="-mr-3 -mt-2 flex size-11 shrink-0 items-center justify-center rounded-full transition-colors duration-200 hover:bg-sky"><X size={18} aria-hidden /></button>
            </div>
          ) : <p>Choose any square to see which AI wrote it and what happened to it.</p>}
        </div>
        <p className="mt-6 max-w-[74ch] text-[15px] text-ink/75">This isn’t a fair test. I built FixReferee using these same changes, and it sent 22 of the 40 to a person. A later test on newer changes doesn’t settle it either.</p>
      </div>
    </section>
  );
}
