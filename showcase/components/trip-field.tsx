"use client";
import { useEffect, useRef, type RefObject } from "react";
import { useReducedMotion } from "motion/react";
import { Field } from "@/lib/field";
import { dotMasks, toMask, type Scenario } from "@/lib/scenario";

export const TRIPS_PER_DOT = 1000;

/** Draws the dots over a whole section. `slot` is where the report sits; missed trips land on the section's floor. */
export function TripField({ scenario, stage, slot, floor, color }: { scenario: Scenario; stage: RefObject<HTMLElement | null>; slot: RefObject<HTMLElement | null>; floor: RefObject<HTMLElement | null>; color: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const field = useRef<Field | null>(null);
  const first = useRef(true);
  const still = useReducedMotion() ?? false;
  const { month, off } = scenario;

  useEffect(() => {
    const c = canvas.current, s = stage.current, b = slot.current, g = floor.current;
    if (!c || !s || !b || !g) return;
    const f = new Field(c); f.color = color; f.still = still; field.current = f; first.current = true;
    const fit = () => {
      const a = s.getBoundingClientRect(), d = b.getBoundingClientRect();
      f.resize(a.width, a.height, { x: d.left - a.left, y: d.top - a.top, w: d.width, h: d.height }, a.height, g.offsetHeight);
    };
    fit();
    const ro = new ResizeObserver(fit); ro.observe(s); ro.observe(b);
    const fine = window.matchMedia("(pointer: fine)").matches;
    const move = (e: PointerEvent) => { const a = s.getBoundingClientRect(); f.touch({ x: e.clientX - a.left, y: e.clientY - a.top }); };
    const leave = () => f.touch(null);
    if (fine) { s.addEventListener("pointermove", move, { passive: true }); s.addEventListener("pointerleave", leave); }
    return () => { ro.disconnect(); f.stop(); s.removeEventListener("pointermove", move); s.removeEventListener("pointerleave", leave); field.current = null; };
  }, [stage, slot, floor, color, still]);

  useEffect(() => { field.current?.setDots(dotMasks(month, TRIPS_PER_DOT), toMask(off), first.current); first.current = false; }, [month, stage, slot, floor, color, still]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { field.current?.setOff(toMask(off)); }, [off]);
  return <canvas ref={canvas} aria-hidden className="pointer-events-none absolute inset-0 size-full" />;
}
