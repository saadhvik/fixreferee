"use client";
import { Suspense, lazy, useEffect, useState } from "react";
import Link from "next/link";
import { Search } from "lucide-react";
import { homeHref, labHref, sectionHref } from "@/lib/routes";

// Loaded the first time it is opened, or when the pointer nears the button.
const load = () => import("@/components/command-menu").then((m) => ({ default: m.CommandMenu }));
const CommandMenu = lazy(load);

const LINKS = [["The fix", "fix"], ["40 fixes", "fixes"], ["Time to notice", "time"], ["Power BI", "report"], ["Limits", "limits"]] as const;

export function Nav({ lab = false }: { lab?: boolean }) {
  const [open, setOpen] = useState(false);
  const [used, setUsed] = useState(false);
  useEffect(() => { if (open) setUsed(true); }, [open]);
  const [mac, setMac] = useState(false);
  useEffect(() => {
    setMac(/Mac|iPhone|iPad/.test(navigator.userAgent));
    const key = (e: KeyboardEvent) => { if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); setOpen((o) => !o); } };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  return (
    <>
      <a href="#main" className="fixed left-4 top-2 z-[60] -translate-y-20 rounded-full bg-paper px-5 py-3 font-medium text-ink focus:translate-y-0">Skip to the content</a>
      <header className="pointer-events-none fixed inset-x-0 top-3 z-50 flex justify-center px-3 lg:top-5">
        <nav aria-label="Main" className="pointer-events-auto flex items-center gap-1 rounded-full bg-paper/70 p-1.5 pl-5 text-ink shadow-[inset_0_0_0_1px_rgb(255_255_255/0.7),0_0_0_1px_rgb(0_90_160/0.08),0_10px_34px_rgb(0_90_160/0.2)] backdrop-blur-xl backdrop-saturate-150">
          <Link href={homeHref} className="mr-3 flex min-h-11 items-center text-[17px] font-semibold tracking-[-0.03em]">FixReferee</Link>
          {lab ? null : LINKS.map(([name, id]) => <a key={id} href={sectionHref(id)} className="hidden min-h-11 items-center rounded-full px-3.5 text-[15px] text-ink/80 transition-colors duration-200 hover:text-ink lg:flex">{name}</a>)}
          <button type="button" onClick={() => setOpen(true)} onPointerEnter={() => { void load(); }} aria-label="Search and jump to a page" className="flex size-11 items-center justify-center gap-2 rounded-full text-ink/80 transition-colors duration-200 hover:text-ink lg:w-auto lg:px-3">
            <Search size={18} aria-hidden /><kbd className="hidden font-sans text-[14px] lg:inline">{mac ? "⌘" : "Ctrl"} K</kbd>
          </button>
          <Link href={lab ? homeHref : labHref()} className="flex min-h-11 items-center rounded-full bg-sky px-5 text-[15px] font-medium transition-transform duration-200 ease-out-soft hover:scale-[1.03] active:scale-[0.97]">{lab ? "Home" : "Open the Lab"}</Link>
        </nav>
      </header>
      {used ? <Suspense fallback={null}><CommandMenu open={open} setOpen={setOpen} /></Suspense> : null}
    </>
  );
}
