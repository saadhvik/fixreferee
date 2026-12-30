"use client";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import * as Dialog from "@radix-ui/react-dialog";
import { AnimatePresence, motion } from "motion/react";
import { FIXES, GITHUB, LAB, LIVE } from "@/lib/data";
import { monthName } from "@/lib/format";
import { spring } from "@/lib/motion";
import { homeHref, labHref, sectionHref } from "@/lib/routes";
import { clean, type Scenario } from "@/lib/scenario";
import { setScenario, useScenario } from "@/lib/store";

/** The month where missing this one rule leaves out the most. */
function worst(i: number): Scenario {
  const off = "00000".slice(0, i) + "1" + "00000".slice(i + 1);
  const month = [...LAB.months].sort((a, b) => (b.x[off]?.[3] ?? 0) - (a.x[off]?.[3] ?? 0))[0]!.m;
  return { month, off };
}

export function CommandMenu({ open, setOpen }: { open: boolean; setOpen: (o: boolean) => void }) {
  const router = useRouter();
  const now = useScenario();
  const [text, setText] = useState("");
  const go = (href: string) => {
    setOpen(false); setText("");
    if (!href.startsWith("http")) { router.push(href); return; }
    const a = document.createElement("a"); a.href = href; a.click();
  };
  // Set the view as well as the address: moving between two views of the Lab does not reload the page.
  const lab = (s: Partial<Scenario>) => { const next = clean({ ...now, ...s }); setScenario(next); go(labHref(next)); };
  const fixes = useMemo(() => FIXES.fixes.filter((f) => !f.later), []);
  const item = "flex min-h-11 cursor-pointer items-center justify-between gap-4 rounded-[12px] px-3.5 text-[16px] data-[selected=true]:bg-sky";
  const group = "[&_[cmdk-group-heading]]:px-3.5 [&_[cmdk-group-heading]]:pb-1.5 [&_[cmdk-group-heading]]:pt-4 [&_[cmdk-group-heading]]:text-[14px] [&_[cmdk-group-heading]]:text-ink/75";
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <AnimatePresence>
        {open ? (
          <Dialog.Portal forceMount>
            <Dialog.Overlay asChild forceMount><motion.div className="fixed inset-0 z-[70] bg-sky/45 backdrop-blur-[8px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.16 }} /></Dialog.Overlay>
            <Dialog.Content asChild forceMount aria-describedby={undefined}>
              <motion.div initial={{ opacity: 0, scale: 0.96, y: -10 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.98, y: -6, transition: { duration: 0.12 } }} transition={spring}
                className="fixed inset-x-3 top-[12svh] z-[80] mx-auto max-w-[620px] overflow-hidden rounded-[24px] bg-paper text-ink shadow-[0_0_0_1px_rgb(0_90_160/0.08),0_40px_120px_rgb(0_90_160/0.35)]">
                <Dialog.Title className="sr-only">Jump to a page, a month or a fix</Dialog.Title>
                <Command loop>
                  <Command.Input autoFocus value={text} onValueChange={setText} placeholder="Find a month, a fee or a fix" className="h-16 w-full border-b border-ink/12 bg-transparent px-5 text-[19px] outline-none placeholder:text-ink/60" />
                  <Command.List className="max-h-[min(56svh,440px)] overflow-y-auto overscroll-contain p-2">
                    <Command.Empty className="px-4 py-8 text-ink/75">Nothing matches. Try “March 2026”, “airport” or “Claude”.</Command.Empty>
                    <Command.Group heading="Go to" className={group}>
                      {[["Home", homeHref], ["The Lab", labHref()], ["One ride, thrown away", sectionHref("receipt")], ["The fix that said one thing and did another", sectionHref("fix")], ["All 40 fixes", sectionHref("fixes")], ["How long until someone notices", sectionHref("time")], ["The Power BI report", sectionHref("report")], ["What it can’t tell you", sectionHref("limits")], ["The code on GitHub", GITHUB]].map(([name, href]) => <Command.Item key={name} value={name} onSelect={() => go(href!)} className={item}>{name}</Command.Item>)}
                    </Command.Group>
                    <Command.Group heading="Miss one rule in the Lab" className={group}>
                      {LAB.rules.map((r, i) => <Command.Item key={r.id} value={`Miss the ${r.name}`} onSelect={() => lab(worst(i))} className={item}>Miss the {r.name}</Command.Item>)}
                    </Command.Group>
                    <Command.Group heading="Open a month in the Lab" className={group}>
                      {[...LAB.months].reverse().map((m) => <Command.Item key={m.m} value={monthName(m.m)} onSelect={() => lab({ month: m.m })} className={item}>{monthName(m.m)}</Command.Item>)}
                    </Command.Group>
                    {text.length > 1 ? (
                      <Command.Group heading="Fixes" className={group}>
                        {fixes.map((f) => <Command.Item key={f.slug} value={`${f.model} ${f.title} ${f.slug}`} onSelect={() => go(`${LIVE}/fixes/${f.slug}/`)} className={item}><span className="truncate">{f.title.replaceAll("`", "")}</span><span className="shrink-0 text-[14px] opacity-80">{f.model}</span></Command.Item>)}
                      </Command.Group>
                    ) : null}
                  </Command.List>
                </Command>
              </motion.div>
            </Dialog.Content>
          </Dialog.Portal>
        ) : null}
      </AnimatePresence>
    </Dialog.Root>
  );
}
