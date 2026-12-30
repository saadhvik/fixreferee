"use client";
import { motion } from "motion/react";
import { spring } from "@/lib/motion";

/** On means the query knows this rule. */
export function RuleSwitch({ name, known, disabled, note, onToggle }: { name: string; known: boolean; disabled?: boolean; note?: string; onToggle: () => void }) {
  const knob = known ? "bg-sky" : "bg-current";
  return (
    <button type="button" role="switch" aria-checked={known} disabled={disabled} onClick={onToggle}
      className="group flex min-h-11 items-center gap-3 text-left text-[15px] font-medium disabled:opacity-35">
      <span aria-hidden className={`relative flex h-[26px] w-[46px] shrink-0 items-center rounded-full p-[3px] transition-colors duration-200 ${known ? "bg-paper justify-end" : "justify-start ring-2 ring-inset ring-current"}`}>
        <motion.span layout transition={spring} className={`size-5 rounded-full ${knob} ${known ? "" : "scale-75"}`} />
      </span>
      <span className="flex flex-col items-start leading-tight">
        <span><span className={`strike ${known ? "" : "strike-on"}`}>{name}</span></span>
        {note ? <span className="text-[13px] font-normal text-ink/75">{note}</span> : null}
      </span>
    </button>
  );
}
