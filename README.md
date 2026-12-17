# Vietnam Wander content tool

Researches real places, exact map pins and 12 months of trends, checks them,
and writes them into the app's `assets/mock/`. Python 3.11+, no installs.

Design: `../vietnam-wander/docs/superpowers/specs/2026-12-17-content-tool-design.md`

## Keys

Reads `../vietnam-wander/env.json` (`GEMINI_API_KEY`, `MAPTILER_KEY`).
A local `env.json` here with `GEMINI_TOOL_KEY` wins. Google Search in Gemini
needs billing on for the key's Google project.

## Commands

    python3 content.py build dalat            # one destination → out/dalat.json
    python3 content.py build "Mộc Châu"       # a new destination
    python3 content.py build --all            # every destination in the app
    python3 content.py trends                 # 12 months → out/trends.json
    python3 content.py check                  # check out/ merged with the app's data
    python3 content.py import                 # check, then write assets/mock

Read `out/report.md` before importing. App checkout elsewhere: `VW_APP=/path`.

## Tests

    python3 -m unittest discover -s tests -t .
