"use client";
import { useId } from "react";
import { motion } from "motion/react";
import { spring } from "@/lib/motion";

export function Segmented<T extends string>({ label, options, value, onChange }: { label: string; options: readonly T[]; value: T; onChange: (v: T) => void }) {
  const id = useId();
  return (
    <div role="radiogroup" aria-label={label} className={`inline-flex rounded-full p-1 bg-paper/35`}>
      {options.map((o, i) => {
        const on = o === value;
        return (
          <button key={o} type="button" role="radio" aria-checked={on} tabIndex={on ? 0 : -1} onClick={() => onChange(o)}
            onKeyDown={(e) => {
              const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
              if (!step) return;
              e.preventDefault();
              const at = (i + step + options.length) % options.length; const next = options[at];
              if (next) { onChange(next); (e.currentTarget.parentElement?.children[at] as HTMLElement | undefined)?.focus(); }
            }}
            className={`relative min-h-11 whitespace-nowrap rounded-full px-3 text-[15px] font-medium transition-colors duration-200 sm:px-5 ${on ? "" : "text-ink/75 hover:text-ink"}`}>
            {on ? <motion.span layoutId={`${id}-pill`} transition={spring} className={"absolute inset-0 rounded-full bg-paper"} /> : null}
            <span className="relative">{o}</span>
          </button>
        );
      })}
    </div>
  );
}
