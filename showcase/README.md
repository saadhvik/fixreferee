# FixReferee, the website

A two-page site about checking AI-written fixes to data pipelines, told with real New York yellow taxi trips. **Live at [fixreferee.vercel.app](https://fixreferee.vercel.app).**

- **Home** tells the story: switch off a fee and watch trips fall out of the report, follow one real receipt, judge a real AI fix, sort all 40, see how long a mistake can go unnoticed, and read three pages of the Power BI report.
- **The Lab** (`/lab`) lets anyone miss any mix of five rules in any of 20 months, save views and share them by link.

## Run it

```
npm install
npm run dev        # http://localhost:3000
npm test           # numbers, links and dots
npm run typecheck
npm run build
npm run preview:page   # the whole site as one page, in preview/out
```

Set `NEXT_PUBLIC_SITE_URL` to the site's address so shared links show the right picture. Vercel's own address is used if it isn't set.

## Where the numbers come from

The six files in `data/` are exported from the [FixReferee project](https://github.com/saadhvik/fixreferee), which gets every trip from the NYC Taxi and Limousine Commission. Nothing is made up or typed in by hand.

- `lib/schema.ts` describes each file. A file with the wrong shape stops the build.
- `tests/` checks that the totals match the published project to the cent.
- `data/months.json` must add up to 205,804,139 trips or the build stops.
- One dot is 1,000 trips. `lib/scenario.ts` works out which rules each dot depends on, so the right number falls for any mix of switches.

## The Power BI report

`public/report` holds pictures of three real pages, taken in Power BI Desktop. The page list on the left is cropped off, and the Time to detect footnote is in the text instead. `public/FixReferee-PowerBI.zip` is a copy of the report with its data tables. Its folder is set to `C:\fixreferee`, and no private path is inside.

## How it is built

Next.js 16, React 19, strict TypeScript, Tailwind 4 and Motion. The dots are drawn on a canvas by `lib/field.ts`.

- **No sign-in and no database.** A view is a month and five switches, so the link holds all of it. Saved views stay in the visitor's browser.
- **Every page is built ahead of time**, so there is no server code to wait for or attack.
- **One set of springs** (`lib/motion.ts`) drives all movement. Visitors who ask for less motion get the final state at once.
- **Every graphic carries data.** The two rings are the 58 monthly trip counts, once from DuckDB and once from Athena. In the falling strip, 42 of every 100 dots drop, because the fix left out 4,118,277 of 9,709,207 trips.
- **Sky, white and black words.** White words on sky are too faint to read, so white is kept for shapes and black for text.
