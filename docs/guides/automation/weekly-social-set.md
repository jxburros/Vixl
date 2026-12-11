# A weekly social set from a data feed

[Documentation home](../../README.md) · [Guides](../README.md) · [Checked production](production.md) · [Sizes and layouts](../layout/sizes-and-layouts.md)

The job: every week a feed (the events calendar, the price list, the fixtures) turns into the same set of posts in
the same sizes. Set it up once. After that the week costs three commands, and a post that does not fit is held and
named instead of published.

The example is a venue's "this week" set: five events, three sizes, fifteen images.

**Who does what.** Vixl does not fetch feeds, and something has to start it each week. Your script (or a
spreadsheet export, or a CI step) writes the week's rows to `week.csv`; cron or CI runs three Vixl commands; Vixl
compares the CSV with last time, renders what changed, checks every post and writes a report.

| You bring | Vixl writes |
| --- | --- |
| `event.json`: the post as a recipe | `event-post.vixl`, `event-story.vixl`, `event-link.vixl`: one master per size |
| `week.csv`, rewritten each week by your script | `week/<size>/0001-….png` …, a `contact-sheet.png` and `production.json` per size |
| `campaign.json` and one small request per size | `.vixl-runs/data/week-<size>.json`: the snapshot each sync compares with |

## Set up once

### 1. The feed's shape

One row per post. `slot` is the key: it says which post a row is, so next week's Monday replaces this week's.

<!-- docs-test: save week.csv -->
```csv
slot,title,date,details
mon,Quiz Night,Mon · 14 Dec,"7 pm, teams of four"
wed,Open Mic,Wed · 16 Dec,"8 pm, sign up at the bar"
fri,Vinyl Friday,Fri · 18 Dec,"From 9 pm, bring a record"
sat,Harbour Night Market,Sat · 19 Dec,"6 pm to 11 pm, Pier 4"
sun,Sunday Roast,Sun · 20 Dec,"Noon to 4 pm, book ahead"
```

### 2. The template, in three sizes

<!-- docs-test: save event.json -->
```json
[
  {"type": "variable", "name": "slot", "value": "sat"},
  {"type": "variable", "name": "title", "value": "Harbour Night Market"},
  {"type": "variable", "name": "date", "value": "Wed · 30 Mar"},
  {"type": "variable", "name": "details", "value": "6 pm to 11 pm\nPier 4, Riverside Park\nFree entry"},
  {"type": "layout-apply", "name": "event-poster", "seed": 11, "palette": "cream-marigold",
   "title": "${title}", "label": "${date}", "body": "${details}", "cta": "Book a table", "caption": "pier4.example"}
]
```

```bash
vixl new instagram-post --seed 11 -o event-post.vixl
vixl -p event-post.vixl apply event.json
vixl new instagram-story --seed 11 -o event-story.vixl
vixl -p event-story.vixl apply event.json
vixl new og-image --seed 11 -o event-link.vixl
vixl -p event-link.vixl apply event.json
vixl -p event-post.vixl check
```

The layout re-composes itself per canvas, so one recipe covers all three
([three sizes from one recipe](template-api-migration.md#3-three-sizes-from-one-recipe)).

Make the sample values the worst case your feed can produce. The date block is sized for the sample date: with
"Sat · 19 Dec" as the sample, "Mon · 14 Dec" was a few pixels wider, wrapped to a second line and was held. With "Wed ·
30 Mar" as the sample, every date in testing fit.

### 3. Bind the feed to each size

A campaign file says how the outputs are made; a binding ties the CSV to it.

<!-- docs-test: save campaign.json -->
```json
{"spec": {"version": 1, "format": "png", "profile": "review", "repair_actions": ["auto"]}}
```

<!-- docs-test: save sync-post.json -->
```json
{"name": "week-post", "bind": {"data": "week.csv", "key": "slot",
  "to": {"spec": "campaign.json", "source": "event-post.vixl", "output": "week/post"}}}
```

<!-- docs-test: save sync-story.json -->
```json
{"name": "week-story", "bind": {"data": "week.csv", "key": "slot",
  "to": {"spec": "campaign.json", "source": "event-story.vixl", "output": "week/story"}}}
```

<!-- docs-test: save sync-link.json -->
```json
{"name": "week-link", "bind": {"data": "week.csv", "key": "slot",
  "to": {"spec": "campaign.json", "source": "event-link.vixl", "output": "week/link"}}}
```

- `profile: "review"` holds a post with any finding that needs a fix; review-level notes pass and are recorded
  ([check profiles](production.md#waivers-and-check-profiles)).
- `repair_actions: ["auto"]` tries the built-in repairs first. In testing, a 69-character title was fitted this way
  and the operations it took are listed under that post's `repair_operations`.
- Add `"dry_run": true` to a request to see the row diff and the planned outputs without writing anything.

<!-- docs-test: skip the review profile needs the document's real typefaces; the offline test workspace has only the proofing font, which the fonts check holds -->
```bash
vixl workflow data-sync --request sync-post.json
vixl workflow data-sync --request sync-story.json
vixl workflow data-sync --request sync-link.json
```

The first sync renders every row. What comes back, per size:

```text
{"name": "week-post", "first_sync": true,
 "rows": {"total": 5, "added": ["mon", "wed", "fri", "sat", "sun"], "changed": {}, "removed": [], "unchanged": 0},
 "variants": {"total": 5, "rendered": ["0001", "0002", "0003", "0004", "0005"], "reused": [], "held": []},
 "production": "week/post/production.json", "status": "completed"}
```

## Every week

Your scheduler (cron, a CI schedule) runs your own fetch script, then the same three commands, in the workspace
folder:

```text
python fetch_week.py > week.csv      # yours: read the feed, write the rows
```

<!-- docs-test: skip the review profile needs the document's real typefaces; the offline test workspace has only the proofing font, which the fonts check holds -->
```bash
vixl workflow data-sync --request sync-post.json
vixl workflow data-sync --request sync-story.json
vixl workflow data-sync --request sync-link.json
```

Each sync compares the CSV with its snapshot and renders only the rows that changed. A command exits 1 when a post
was held, so the scheduler can alert on it. A new week changes every row:

```text
"rows": {"total": 5, "added": [], "changed": {"mon": ["date"], "wed": ["date", "details", "title"], …}, "unchanged": 0}
```

A mid-week correction to one event renders that event in each size (3 of 15 files) and reuses the rest. New
versions get new file names (`0002-48784d98….png` beside the earlier `0002-bfa51d84….png`); old ones are kept, and
`production.json` always lists the current set.

**A held post.** A row whose text cannot be made to fit writes no file. The sync answers `"status":
"needs_review"` with the post under `held`, `production.json` says why (`withheld`, and the findings per post),
and the other posts are finished as usual. The held row is tried again on the next sync, so correct the feed and
run the command again.

Then package each size for whoever posts it:

<!-- docs-test: skip the review profile needs the document's real typefaces; the offline test workspace has only the proofing font, which the fonts check holds -->
```bash
vixl package --production week/post/production.json --source event-post.vixl --out week-post.zip --name "{doc}_{row}.{ext}"
```

The zip has the five current posts as `event-post_1.png` …, checksums, the check report and an offline proof page.
Held posts are listed under `held` and left out. Next week, choose a new zip name: an existing package is never
replaced ([delivery packages](production.md#delivery-packages)).

## What to check

1. The exit code and `status` of each sync.
2. `week/<size>/production.json`: `status` is `completed`, or `needs_review` with `withheld` saying how many posts
   were held and which rules held them.
3. `week/<size>/contact-sheet.png`: all the week's posts on one image. Thirty seconds, every week.
4. In the package result, `validation` (how many files the checks validated) and `held`.

## What it costs

Measured on Vixl 0.36.1, on a shared 4-core Linux container, fonts cached, one run each; your machine will differ:

| Step | Time |
| --- | --- |
| First sync: 5 rows × 3 sizes, 15 PNGs, checks included | 6.3 s |
| A new week: all 15 rendered again | 4.4 s |
| One corrected row: 3 rendered, 12 reused | 2.7 s |
| Package one size | under 1 s |

The new-week and corrected-row times were taken through one `vixl watch --once` run over the three bindings, not
through three separate `data-sync` commands, which each add a process start.

Setup is ten commands and six small files, once. The weekly run is three commands, plus a package per size. For an
agent it is one `vixl_apply(workflow='data-sync', …)` call per size.

## Limits

- **No photo per row on this route.** A campaign row cannot name an image file. For posts with a picture per row,
  render each size with `vixl render --data week.csv --out week-51-post`
  ([export every row](template-api-migration.md#5-export-every-row)): every row is checked, but there is no row
  diff and no `production.json`, and each week needs a new folder name.
- **Get the first sync to `completed`.** When a row is held on a binding's very first sync, the next sync numbers
  the rows differently and renders the finished ones again under new numbers. Fix the template (step 2's sample
  values are the usual cause) and start again with a new binding `name` and output folder. A row held in a later
  week keeps its number.
- **Watching instead of scheduling.** `vixl watch` with a `data-change` trigger runs the same syncs when the CSV
  changes ([watch mode](production.md#watch-mode)). In testing it reported a sync with a held post as `completed`
  and exited 0, so read `production.json` when you use it, or keep the three commands above.
- **Posting is yours.** Vixl writes files and a report; uploading and scheduling posts is the job of your social
  tool.

## Evidence

- [Marketing pack campaign](https://github.com/jxburros/VixlExamples/blob/main/marketing/output/campaign/production.json):
  three posts rendered from [`posts.csv`](https://github.com/jxburros/VixlExamples/blob/main/marketing/posts.csv)
  through a recipe and a production run, with their
  [contact sheet](https://github.com/jxburros/VixlExamples/blob/main/marketing/output/campaign/contact-sheet.png).
- [One campaign, six sizes](https://github.com/jxburros/VixlExamples/blob/main/eval-results/2026-10-12-gallery.md):
  brief T09 of the tool comparison, with its round-2 revision.
- [Loop collaborative campaign](https://github.com/jxburros/VixlExamples/blob/main/explorations/09-collab-campaign/README.md):
  one campaign across seven sizes.
- VixlExamples has no recurring run through `data-sync` yet. The timings above are from the commands
  on this page.
