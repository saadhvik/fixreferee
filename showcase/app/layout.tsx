import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import { Motion } from "@/components/motion-root";
import { checkData } from "@/lib/check-data";
import { SITE } from "@/lib/site";
import "./globals.css";

checkData();

const title = "FixReferee: miss one fee, and the report quietly shrinks";
const description = "Switch off a fee and watch real New York taxi trips fall out of the report. Then see the check that caught 10 wrong AI fixes ordinary tests had approved.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: { default: title, template: "%s | FixReferee" },
  description,
  openGraph: { title, description, type: "website", siteName: "FixReferee", url: "/" },
  twitter: { card: "summary_large_image", title, description },
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#56b5f8" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body><Motion>{children}</Motion></body>
    </html>
  );
}
