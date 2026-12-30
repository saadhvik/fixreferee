"use client";
import { useEffect, useRef } from "react";
import { useReducedMotion } from "motion/react";
import { STORY } from "@/lib/data";

const SHARE = STORY.leftOut / STORY.checked;
/** Spreads the misses evenly, so exactly 42 of every 100 dots fall, like the real 4,118,277 of 9,709,207. */
const falls = (i: number) => Math.floor((i + 1) * SHARE) !== Math.floor(i * SHARE);
const GAP = 22, R = 4.5, H = 104, LINE = 26, SPEED = 58;

/** Trips run along a line into the query. The ones the fix still rejects drop out at the gate. */
export function Drop() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const still = useReducedMotion();
  useEffect(() => {
    const c = canvas.current, ctx = c?.getContext("2d");
    if (!c || !ctx) return;
    let w = 0, raf = 0, start = 0, shown = false;
    const draw = (t: number) => {
      const gate = Math.round(w * 0.46);
      ctx.clearRect(0, 0, w, H);
      ctx.fillStyle = "#a3d9ff"; ctx.fillRect(0, LINE - 1, w, 2);
      ctx.strokeStyle = "#0b0b0c"; ctx.lineCap = "round"; ctx.lineWidth = R * 2; ctx.beginPath();
      const run = t * SPEED, lead = Math.floor(run / GAP);
      for (let i = lead; i > lead - Math.ceil(w / GAP) - 3; i--) {
        const x = run - i * GAP; const past = x - gate;
        let y = LINE;
        if (falls(((i % 9709) + 9709) % 9709) && past > 0) y = LINE + (past / 62) ** 1.7 * 26;
        if (y > H + R) continue;
        ctx.moveTo(x, y); ctx.lineTo(x, y + 0.01);
      }
      ctx.stroke();
      ctx.fillStyle = "#56b5f8"; ctx.beginPath(); ctx.roundRect(gate - 4, 2, 8, LINE * 2 - 4, 4); ctx.fill();
    };
    const tick = (now: number) => { if (!start) start = now - 9000; draw((now - start) / 1000); raf = shown ? requestAnimationFrame(tick) : 0; };
    const fit = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1); w = c.clientWidth;
      c.width = Math.round(w * dpr); c.height = Math.round(H * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); draw(9);
    };
    const ro = new ResizeObserver(fit); ro.observe(c);
    const io = new IntersectionObserver(([e]) => { shown = Boolean(e?.isIntersecting) && !still; if (shown && !raf) raf = requestAnimationFrame(tick); });
    io.observe(c);
    return () => { ro.disconnect(); io.disconnect(); cancelAnimationFrame(raf); };
  }, [still]);
  return (
    <figure className="mt-6">
      <canvas ref={canvas} role="img" aria-label="Dots run along a line to a gate, and 42 of every 100 drop out there." className="block w-full" style={{ height: H }} />
      <figcaption className="mt-1 text-[15px] text-ink/75">After the fix, 42 of every 100 trips I could check still drop out.</figcaption>
    </figure>
  );
}
