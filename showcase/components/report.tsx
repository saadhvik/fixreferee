"use client";
import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Download } from "lucide-react";
import { soft } from "@/lib/motion";
import { PREVIEW, fileHref } from "@/lib/routes";
import { Segmented } from "@/components/segmented";

const PAGES = ["Summary", "Root cause", "Time to detect"] as const;
type Page = (typeof PAGES)[number];
const ABOUT: Record<Page, { file: string; found: string; more: string; alt: string }> = {
  Summary: {
    file: "report/summary.webp",
    found: "Look every day, not once a month.",
    more: "Five actions, each with an owner and a date. The first is an alarm when a query rejects over 3% of a day’s charges. It finds five of the six changes the next morning.",
    alt: "The report’s Summary page. Checking daily leaves $5.3M out, checking monthly leaves $105.9M out. A table lists five actions with a reason, an owner and a date.",
  },
  "Root cause": {
    file: "report/root-cause.webp",
    found: "A query left alone since 2022 would report $37,352 of $124.3M.",
    more: "Each step up is a change it never learned. The $1.00 surcharge explains the most, 39.2% of September 2026’s gap.",
    alt: "The report’s Root cause page for September 2026. A step chart climbs from $37,352 to $124,262,983: $1.00 surcharge $48.7M, Helix $1.3M, $0.75 zone fee $38.2M, $2.00 airport fee $18.8M, Lyft code $17.2M.",
  },
  "Time to detect": {
    file: "report/time-to-detect.webp",
    found: "Two checks together find all six changes.",
    more: "One watches the share of charges rejected. The other lists every new code and amount. I chose the 3% level after seeing these changes, so it still has to prove itself on new ones.",
    alt: "The report’s Time to detect page. Both checks find 6 of 6 changes with 10 other alerts in 58 months. Left out: $5.3M checked daily, $24.3M weekly, $105.9M monthly.",
  },
};

export function Report() {
  const [page, setPage] = useState<Page>("Summary");
  const now = ABOUT[page];
  return (
    <section id="report" className="bg-air py-24 text-ink lg:py-40">
      <div className="page">
        <div className="grid items-end gap-x-16 gap-y-6 lg:grid-cols-12">
          <h2 className="text-title lg:col-span-8">The same trips, in a <span className="whitespace-nowrap">nine-page</span> Power BI report.</h2>
          <p className="max-w-[46ch] text-lead text-ink/75 lg:col-span-4">It answers what a manager would ask next: what went missing, why, and what to do first.</p>
        </div>
        <div className="mt-9"><Segmented label="Report page" options={PAGES} value={page} onChange={setPage} /></div>
        <div className="mt-7 grid gap-x-16 gap-y-3 lg:grid-cols-12" aria-live="polite">
          <h3 className="max-w-[24ch] text-[clamp(1.5rem,2.3vw,2.2rem)] leading-[1.1] tracking-[-0.035em] lg:col-span-6">{now.found}</h3>
          <p className="max-w-[62ch] text-[17px] leading-relaxed text-ink/75 lg:col-span-6">{now.more}</p>
        </div>
        <div role="region" aria-label={`${page} page of the report`} tabIndex={0} className="mt-8 max-w-[1296px] overflow-x-auto rounded-[20px] bg-paper p-2 shadow-[0_24px_70px_rgb(0_80_145/0.18)]">
          <div className="relative aspect-[1280/808] min-w-[860px] overflow-hidden rounded-[13px] bg-[#f1f5f7]">
            <AnimatePresence initial={false}>
              {/* eslint-disable-next-line @next/next/no-img-element -- already sized and compressed */}
              <motion.img key={page} src={fileHref(now.file)} alt={now.alt} width={1280} height={808} loading="lazy" decoding="async"
                initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={soft} className="absolute inset-0 size-full" />
            </AnimatePresence>
          </div>
        </div>
        <p className="mt-3 text-[14px] text-ink/75 lg:hidden">Swipe the picture to see the whole page.</p>
        <div className="mt-7 flex flex-wrap items-center gap-x-6 gap-y-4">
          {PREVIEW ? null : <a href={fileHref("FixReferee-PowerBI.zip")} download className="inline-flex min-h-12 items-center gap-2 rounded-full bg-paper px-6 font-medium transition-transform duration-200 ease-out-soft hover:scale-[1.03] active:scale-[0.97]"><Download size={18} aria-hidden />Download the report file</a>}
          <p className="max-w-[60ch] text-[15px] text-ink/75">These are pictures of the real report. The amounts are what-ifs: no real report is known to have lost them.</p>
        </div>
      </div>
    </section>
  );
}
