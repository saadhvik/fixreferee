import { describe, expect, it } from "vitest";
import { checkData } from "@/lib/check-data";
import { labSchema, monthsSchema } from "@/lib/schema";
import { DETECT, FIXES, LAB, MONTHS, RECEIPT, STORY } from "@/lib/data";
import { blamed, clean, decode, dotMasks, encode, result, toMask } from "@/lib/scenario";
import { exact, millions, percent } from "@/lib/format";

describe("the data files", () => {
  it("have the right shape", () => expect(checkData).not.toThrow());
  it("stop the build if a count is broken", () => expect(labSchema.safeParse({ ...LAB, months: [{ ...LAB.months[0], t: "3,242,414" }] }).success).toBe(false));
  it("stop the build if a month is missing", () => expect(monthsSchema.safeParse(MONTHS.slice(1)).success).toBe(false));
  it("the bad fix leaves out 42 of every 100 trips", () => expect(percent(STORY.leftOut / STORY.checked)).toBe("42.4%"));
  it("the chart adds up to the published amount, give or take rounding each day to a dollar", () => {
    for (const c of DETECT) for (const [day, dollars] of Object.values(c.found)) {
      expect(Math.abs(c.days.filter((d) => d[0] >= 0 && d[0] < day).reduce((n, d) => n + d[4], 0) - dollars)).toBeLessThanOrEqual(day / 2 + 1);
    }
  });
});

describe("the numbers match the published project", () => {
  it("September 2026", () => {
    expect(exact(result({ month: "2026-09", off: "00000" }).cents)).toBe("$124,262,983.16");
    expect(exact(result({ month: "2026-09", off: "00001" }).missing)).toBe("$17,157,989.39");
    const two = result({ month: "2026-09", off: "00110" });
    expect(exact(two.missing)).toBe("$57,061,057.39");
    expect(millions(two.twice)).toBe("$8.3M");
    expect(percent(result({ month: "2026-09", off: "00100" }).share)).toBe("37.5%");
  });
  it("January 2023", () => expect(exact(result({ month: "2023-01", off: "10000" }).shown)).toBe("$127,399.75"));
  it("the receipt adds up", () => expect(RECEIPT.charges.reduce((n, [, c]) => n + c, 0)).toBe(RECEIPT.total));
  it("40 fixes: 10 wrong, 27 good, 3 unsettled, as in the README", () => {
    const f = FIXES.fixes.filter((x) => !x.later);
    const n = (l: string, v: string) => f.filter((x) => x.label === l && x.referee === v).length;
    expect(f.length).toBe(40);
    expect(f.every((x) => x.tests === "APPROVE")).toBe(true);
    expect([n("bad", "REJECT"), n("good", "APPROVE"), n("good", "NEEDS_HUMAN"), n("unknown", "NEEDS_HUMAN")]).toEqual([10, 8, 19, 3]);
  });
  it("six changes: $5.3M, $24.3M and $105.9M left out before a warning", () => {
    const sum = (o: "Every day" | "Every week" | "Every month") => millions(DETECT.reduce((n, c) => n + c.found[o][1], 0) * 100);
    expect([sum("Every day"), sum("Every week"), sum("Every month")]).toEqual(["$5.3M", "$24.3M", "$105.9M"]);
  });
});

describe("the dots", () => {
  it("fall in the right number for every month and every mix of switches", () => {
    for (const m of LAB.months) {
      const masks = dotMasks(m.m, 1000);
      for (const [off, row] of Object.entries(m.x)) {
        const fell = masks.filter((x) => x & toMask(off)).length;
        expect(Math.abs(fell - row[2] / 1000), `${m.m} ${off}`).toBeLessThan(2.5);
      }
    }
  });
});

describe("the Lab's sentence", () => {
  it("blames only rules that some trip needed that month", () => {
    expect(blamed({ month: "2026-09", off: "01000" })).toEqual([]);
    expect(blamed({ month: "2026-09", off: "01100" })).toEqual([2]);
  });
  it("blames nothing when the total does not move, and something when it does", () => {
    for (const m of LAB.months) for (const [off, row] of Object.entries(m.x))
      expect(blamed({ month: m.m, off }).length > 0, `${m.m} ${off}`).toBe(row[2] !== m.x["00000"]![2]);
  });
});

describe("shared links", () => {
  it("round trip", () => expect(decode(`#${encode({ month: "2026-09", off: "00110" })}`)).toEqual({ month: "2026-09", off: "00110" }));
  it("ignore anything unexpected", () => {
    for (const bad of ["", "#receipt", "#2026-10-00000", "#2026-09-2", "#<script>", "#1999-01-00000"]) expect(decode(bad)).toBeNull();
  });
  it("cannot miss a rule that had not started", () => expect(clean({ month: "2023-01", off: "11111" }).off).toBe("10000"));
});
