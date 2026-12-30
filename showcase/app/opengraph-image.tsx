import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";
import { dotMasks, result, toMask } from "@/lib/scenario";
import { dollars } from "@/lib/format";

export const alt = "FixReferee. Miss one fee, and the report quietly shrinks.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

/** Drawn from the same data as the page: September 2026 with the $0.75 zone fee missed. One dot is 5,000 trips. */
export default async function Image() {
  const font = await readFile(join(process.cwd(), "node_modules/geist/dist/fonts/geist-sans/Geist-SemiBold.ttf"));
  const s = { month: "2026-09", off: "00100" };
  const masks = dotMasks(s.month, 5000), off = toMask(s.off);
  const gap = 15.4, cols = Math.floor(1072 / gap);
  const kept: string[] = [], empty: string[] = [], fallen: string[] = [];
  const dot = (x: number, y: number) => `M${(x - 5).toFixed(1)} ${y.toFixed(1)}a5 5 0 1 0 10 0a5 5 0 1 0-10 0`;
  masks.forEach((m, i) => { (m & off ? empty : kept).push(dot((i % cols) * gap + 6, Math.floor(i / cols) * gap + 6)); });
  const down = masks.filter((m) => m & off).length, wide = Math.floor(1200 / 11);
  for (let i = 0; i < down; i++) fallen.push(dot((i % wide) * 11 + 6, 54 - Math.floor(i / wide) * 10.6));
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: "#56b5f8", color: "#0b0b0c", fontFamily: "Geist", position: "relative" }}>
        <div style={{ display: "flex", padding: "52px 64px 0", fontSize: 88, lineHeight: 0.96, letterSpacing: "-0.05em", maxWidth: 1040 }}>Miss one fee, and the report quietly shrinks.</div>
        <svg width="1072" height="200" viewBox="0 0 1072 200" style={{ marginLeft: 64, marginTop: 40 }}><path d={kept.join("")} fill="#ffffff" /><path d={empty.join("")} fill="#ffffff" fillOpacity="0.22" /></svg>
        <div style={{ display: "flex", justifyContent: "space-between", padding: "0 64px", fontSize: 30, letterSpacing: "-0.02em", marginTop: 4 }}><span>FixReferee</span><span>{dollars(result(s).missing)} left out of one month</span></div>
        <svg width="1200" height="60" viewBox="0 0 1200 60" style={{ position: "absolute", left: 0, bottom: 0 }}><path d={fallen.join("")} fill="#ffffff" /></svg>
      </div>
    ),
    { ...size, fonts: [{ name: "Geist", data: font, weight: 600 }] },
  );
}
