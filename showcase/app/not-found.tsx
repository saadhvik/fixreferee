import Link from "next/link";
export default function NotFound() {
  return (
    <main className="flex min-h-[100svh] flex-col justify-between bg-sky text-ink">
      <div className="page pt-24"><h1 className="max-w-[12ch] text-hero">This page left the report.</h1><p className="mt-8 max-w-[44ch] text-lead">The address may be mistyped, or the page has moved.</p>
        <p className="mt-8 flex flex-wrap gap-3"><Link href="/" className="inline-flex min-h-12 items-center rounded-full bg-paper px-6 font-medium">Go to the home page</Link><Link href="/lab" className="inline-flex min-h-12 items-center rounded-full px-6 font-medium ring-2 ring-inset ring-ink">Open the Lab</Link></p></div>
      <div aria-hidden className="settled text-paper" />
    </main>
  );
}
