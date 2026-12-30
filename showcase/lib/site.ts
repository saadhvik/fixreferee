/** Set NEXT_PUBLIC_SITE_URL when the site has its own domain. Vercel fills in the other one by itself. */
export const SITE = process.env.NEXT_PUBLIC_SITE_URL ?? (process.env.VERCEL_PROJECT_PRODUCTION_URL ? `https://${process.env.VERCEL_PROJECT_PRODUCTION_URL}` : "http://localhost:3000");
