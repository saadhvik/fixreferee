import labJson from "@/data/lab.json";
import fixesJson from "@/data/fixes.json";
import detectJson from "@/data/detect.json";
import receiptJson from "@/data/receipt.json";
import monthsJson from "@/data/months.json";
import storyJson from "@/data/story.json";
import type { Detect, Fixes, Lab, Months, ReceiptData, Story } from "@/lib/schema";

// lib/check-data.ts checks these shapes at build time. Only the types are used here, so no checking code reaches the browser.
export const LAB = labJson as unknown as Lab;
export const FIXES = fixesJson as unknown as Fixes;
export const DETECT = detectJson as unknown as Detect;
export const RECEIPT = receiptJson as unknown as ReceiptData;

export const MONTHS = monthsJson as unknown as Months;
export const STORY = storyJson as unknown as Story;

export type { Verdict } from "@/lib/schema";
export type Fix = Fixes["fixes"][number];
export type Often = "Every day" | "Every week" | "Every month";
export const LIVE = "https://d87lriqk1c7mf.cloudfront.net";
export const GITHUB = "https://github.com/saadhvik/fixreferee";
