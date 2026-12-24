# Runbook: monthly content update for Vietnam Wander

You are updating the places, trends and photos the Vietnam Wander app
downloads. The app reads what this repo publishes on GitHub Pages
(`public/v1/`). Work in this repo only. Talk to the developer in plain
words; they review before anything goes live.

## Goal

Before each month starts: next month's trends (what Vietnamese travellers
search for, which destinations are in season) and 3–6 trending
destinations, each with real places (sights, food, stays, transport),
exact pins, short Vietnamese descriptions and free photos with credits.

## Never

- Remove a destination or place id, or reuse one for something else. Saved
  trips in the app point to them. Fix a wrong record by changing its fields.
- Use an id starting with `ai-` (reserved for the app).
- Use a photo whose license has NC or ND, or one without an author.
- Push, or publish to GitHub, without the developer's OK.
- Write an API key into any file, commit or message.
- Edit `public/` by hand; only `publish` writes it.

## Monthly steps

1. **Research** next month on the web: trends and 3–6 destinations in
   season (existing ones are fine; check `data/destinations.json`). For each
   destination, write `research/<YYYY-MM>/<id>.json`, and write
   `research/<YYYY-MM>/trends-<M>.json` for the month. Format and examples:
   `research/README.md`. Prefer real pins from OpenStreetMap.
2. **Stage**: `python3 content.py stage research/<YYYY-MM>/*.json`
3. **Read `out/report.md`**: places without a pin were dropped; a pin
   far from its destination is wrong. Fix the research file and stage again.
4. **Check, then import**: `python3 content.py check`, fix every LỖI
   (error), then `python3 content.py import` (writes `data/`).
5. **Photos**: `python3 content.py photos --limit 60`. Look at each pick in
   the output (title and author). A wrong picture (wrong place, a map, an
   insect…) gets replaced or dropped:
   `python3 content.py photos --set <id> "File:<Commons file name>.jpg"` or
   `python3 content.py photos --clear <id>`.
6. **Check again**: `python3 content.py check`
7. **Report**: `python3 content.py diff` shows what would change against
   the live version. Show the developer: new destinations and places,
   changed trends, new photos, and anything you were unsure about. Drop or
   fix whatever they reject (before publishing, nothing is promised yet).
8. **Publish**: `python3 content.py publish` (refuses on any error). Tell
   the developer the new version.
9. **After their OK**: `git add -A && git commit -m "content <version>"`
   and `git push`. GitHub Pages serves it within a few minutes.
   Changed their mind before the push? Undo the publish with
   `git restore data/published_ids.txt public/ && git clean -fd public/`,
   fix, and go back to step 7.

## Adding one place or destination on request

Write a research file for it (step 1), then steps 2–9.

## Fixing a published mistake

Edit the record in `data/` (never delete it), run
`python3 content.py check`, then steps 7–9.

## What the app does with it

After it opens, the app reads `v1/manifest.json`. A newer version is
downloaded, checked (hash, every id it knows still there) and used from the
**next** launch. Photos download in the background; until then the
built-in picture shows. With no network the app keeps its last good copy,
or the one built into it.

## Tests

`python3 -m unittest discover -s tests -t .` must pass before publishing
changes to the tool itself.
