import { encode, type Scenario } from "@/lib/scenario";

/** The one-page preview has no server, so it uses # links. The real site uses real pages. */
export const PREVIEW = process.env.NEXT_PUBLIC_PREVIEW === "1";
export const homeHref = PREVIEW ? "#home" : "/";
export const labHref = (s?: Scenario) => (PREVIEW ? `#lab${s ? `-${encode(s)}` : ""}` : `/lab${s ? `#${encode(s)}` : ""}`);
export const sectionHref = (id: string) => (PREVIEW ? `#${id}` : `/#${id}`);
export const fileHref = (path: string) => (PREVIEW ? path : `/${path}`);
