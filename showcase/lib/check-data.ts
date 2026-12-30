import lab from "@/data/lab.json";
import fixes from "@/data/fixes.json";
import detect from "@/data/detect.json";
import receipt from "@/data/receipt.json";
import months from "@/data/months.json";
import story from "@/data/story.json";
import { detectSchema, fixesSchema, labSchema, monthsSchema, receiptSchema, storySchema } from "@/lib/schema";

/** Runs on the server while pages are built. Throws, and so stops the build, if any file has the wrong shape. */
export function checkData() {
  labSchema.parse(lab); fixesSchema.parse(fixes); detectSchema.parse(detect); receiptSchema.parse(receipt);
  monthsSchema.parse(months); storySchema.parse(story);
}
