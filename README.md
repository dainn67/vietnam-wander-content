# Vietnam Wander content tool

Keeps the app's catalog in `data/` (places, destinations, plans, trends,
photos), checks it, and publishes it for the app to download. Python 3.11+,
no installs.

Design: `../vietnam-wander/docs/superpowers/specs/2026-12-17-content-tool-design.md`

## Keys

Only the Gemini commands (`build`, `trends`) need keys: `GEMINI_API_KEY`
(and optionally `MAPTILER_KEY`) from the environment, or a git-ignored
`env.json` here. Never commit keys.

## Commands

    python3 content.py build dalat            # one destination → out/dalat.json
    python3 content.py build "Mộc Châu"       # a new destination
    python3 content.py build --all            # every destination in the app
    python3 content.py trends                 # 12 months → out/trends.json
    python3 content.py check                  # check out/ merged with data/
    python3 content.py import                 # check, then write data/

Read `out/report.md` before importing.

## Tests

    python3 -m unittest discover -s tests -t .
