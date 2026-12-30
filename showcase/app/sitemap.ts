import type { MetadataRoute } from "next";
import { SITE } from "@/lib/site";
export default (): MetadataRoute.Sitemap => [{ url: SITE, priority: 1 }, { url: `${SITE}/lab`, priority: 0.8 }];
