import { z } from "zod";

// Every number on the site comes from four files, exported from the project's own results.
// They are checked while the site is being built, so a broken export stops the build instead of reaching a visitor.
const whole = z.number().int();
const verdict = z.enum(["APPROVE", "REJECT", "NEEDS_HUMAN"]);
const found = z.tuple([z.number(), z.number()]);

export const labSchema = z.object({
  rules: z.array(z.object({ id: z.string(), name: z.string(), start: z.string() })).length(5),
  months: z.array(z.object({ m: z.string().regex(/^\d{4}-\d{2}$/), t: whole, c: whole, x: z.record(z.string().regex(/^[01]{5}$/), z.tuple([whole, whole, whole, whole])) })),
});
export const fixesSchema = z.object({
  changes: z.record(z.string(), z.object({ title: z.string(), date: z.string() })),
  fixes: z.array(z.object({
    slug: z.string().regex(/^[a-z0-9-]+$/), change: z.string(), title: z.string(), model: z.string(),
    label: z.enum(["good", "bad", "unknown"]), referee: verdict, tests: verdict, later: z.boolean(),
  })),
});
export const detectSchema = z.array(z.object({
  name: z.string(),
  days: z.array(z.tuple([z.number(), z.string(), z.number(), z.number(), z.number()])),
  found: z.object({ "Every day": found, "Every week": found, "Every month": found }),
}));
export const receiptSchema = z.object({
  file: z.string(), row: z.number(), pickup: z.string(), miles: z.number(), total: z.number(),
  charges: z.array(z.tuple([z.string(), z.number()])),
});
/** Every month's trips. They must add up to the published total, so a missing month stops the build. */
export const monthsSchema = z.array(z.tuple([z.string().regex(/^\d{4}-\d{2}$/), whole])).length(58)
  .refine((m) => m.reduce((n, [, trips]) => n + trips, 0) === 205_804_139, "The months do not add up to 205,804,139 trips");
export const storySchema = z.object({ fix: z.string(), checked: whole, leftOut: whole });
export type Lab = z.infer<typeof labSchema>;
export type Fixes = z.infer<typeof fixesSchema>;
export type Detect = z.infer<typeof detectSchema>;
export type ReceiptData = z.infer<typeof receiptSchema>;
export type Months = z.infer<typeof monthsSchema>;
export type Story = z.infer<typeof storySchema>;
export type Verdict = z.infer<typeof verdict>;
