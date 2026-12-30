"use client";
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="flex min-h-[100svh] flex-col justify-center bg-sky text-ink">
      <div className="page"><h1 className="max-w-[14ch] text-title">Something stopped this page from drawing.</h1><p className="mt-6 max-w-[48ch] text-lead text-ink/75">Your saved views are safe in this browser. Try again, and if it stops here twice, go back to the home page.</p>
        <p className="mt-8 flex flex-wrap gap-3"><button type="button" onClick={reset} className="min-h-12 rounded-full bg-paper px-6 font-medium">Try again</button><a href="/" className="inline-flex min-h-12 items-center rounded-full px-6 ring-2 ring-inset ring-ink font-medium">Go to the home page</a></p></div>
    </main>
  );
}
