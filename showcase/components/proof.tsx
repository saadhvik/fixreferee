import { Rings } from "@/components/rings";

const LIMITS = [
  ["“Correct” is my own answer.", "A trip counts as genuine if its charges add up to its total. The city does not publish an official answer."],
  ["App-booked trips can’t be checked.", "The city’s files leave some of their charges blank. They were 34.5% of charges in October 2026."],
  ["Six changes is a small test.", "I had seen all six before I chose the alarm level."],
  ["FixReferee asks for help a lot.", "It sent 22 of 40 fixes to a person instead of deciding."],
] as const;

export function Proof() {
  return (
    <section id="limits" className="bg-sky py-24 lg:py-40">
      <div className="page grid gap-x-16 gap-y-14 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-6">
          <h2 className="text-title">205,804,139 real trips, counted twice.</h2>
          <p className="mt-6 max-w-[48ch] text-lead text-ink/75">They fill the 58 monthly files New York’s Taxi and Limousine Commission published from January 2022 to October 2026. I counted them in DuckDB, then again in Amazon Athena, and all 11,732 results matched.</p>
          <Rings />
        </div>
        <div className="lg:col-span-6 lg:pt-3">
          <h3 className="text-[24px] tracking-[-0.025em]">What it can’t tell you</h3>
          <dl className="mt-5">
            {LIMITS.map(([name, why]) => (
              <div key={name} className="border-t border-ink/15 py-5 last:border-b">
                <dt className="text-[18px] font-semibold tracking-[-0.015em]">{name}</dt>
                <dd className="mt-1 max-w-[56ch] text-[16px] leading-relaxed text-ink/75">{why}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}
