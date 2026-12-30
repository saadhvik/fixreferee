"use client";
import { useEffect } from "react";
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "motion/react";

/** A number that rolls to its new value and always lands on the exact one. */
export function Ticker({ value, format, className }: { value: number; format: (n: number) => string; className?: string }) {
  const still = useReducedMotion();
  const n = useMotionValue(value);
  const text = useTransform(n, format);
  useEffect(() => {
    if (still) { n.jump(value); return; }
    const run = animate(n, value, { duration: 1.1, ease: [0.16, 1, 0.3, 1] });
    return () => run.stop();
  }, [value, still, n]);
  return <motion.span className={`nums ${className ?? ""}`}>{text}</motion.span>;
}
