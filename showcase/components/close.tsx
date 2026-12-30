import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { GITHUB, LIVE } from "@/lib/data";
import { labHref } from "@/lib/routes";

const LINKS = [["The code on GitHub", GITHUB], ["FixReferee rejecting a real pull request", `${GITHUB}/pull/1`], ["Play five rounds against it", `${LIVE}/play/`], ["Each month’s check, live", `${LIVE}/monitor/`]] as const;

export function Close() {
  return (
    <footer className="bg-air text-ink">
      <div className="page pb-10 pt-20 lg:pt-32">
        <h2 className="max-w-[12ch] text-hero">Now break a report yourself.</h2>
        <Link href={labHref()} className="mt-10 inline-flex min-h-14 items-center rounded-full bg-paper px-8 text-[18px] font-medium transition-transform duration-200 ease-out-soft hover:scale-[1.03] active:scale-[0.97]">Open the Lab</Link>
        <div className="mt-24 grid gap-10 border-t-2 border-ink pt-6 lg:mt-36 lg:grid-cols-12">
          <p className="text-lead lg:col-span-5">FixReferee is a project by <a href="https://github.com/saadhvik" className="font-semibold underline underline-offset-4">Saadhvik Muddana</a>.</p>
          <ul className="lg:col-span-7">
            {LINKS.map(([name, href]) => <li key={href}><a href={href} className="group flex min-h-12 items-center justify-between border-b border-ink/25 text-[17px] font-medium hover:border-ink">{name}<ArrowUpRight size={20} aria-hidden className="transition-transform duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5" /></a></li>)}
          </ul>
        </div>
        <p className="mt-10 text-[14px]">Source: NYC Taxi and Limousine Commission trip records, January 2022 to October 2026.</p>
      </div>
    </footer>
  );
}
