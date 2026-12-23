# Research files

What an agent writes before `python3 content.py stage`. One JSON file per
destination, plus one per month of trends. Keep them in
`research/<YYYY-MM>/` (e.g. `research/2027-01/mocchau.json`); they are the
record of where each fact came from.

## A destination (new or existing)

```
Stages research written by hand (or by another agent) instead of Gemini.

Input (JSON):
  destination: name, plus for a new one: province, region, intro, bestMonths, tags, photo,
               aliases, suggestedDays, island, optional pin {lat, lng, source}
  places:      type, name, address, pricePerPerson, priceLevel, hours, rating, description,
               tags, outdoor, photo, category, sources, optional pin {lat, lng, source}
               (a pin taken from map data, e.g. OpenStreetMap; otherwise looked up by name)
  templates:   [{days, dayPlaces: [[place name, ...], ...]}]
  prepTodos:   [{group, title}]  (new destinations)
```

- `destination.name` decides the id (`Mộc Châu` → `mocchau`). An existing
  destination keeps its id and data; only new places are added.
- `pin`: give it whenever you have real coordinates (OpenStreetMap is
  best); without one the tool looks the name up on OpenStreetMap and drops
  the place if nothing matches near the destination.
- `photo` here is the **built-in** stand-in picture (one of
  `config.PHOTOS`, e.g. `rice-terrace`); real photos come later from
  `content.py photos`.
- `sources`: links you used, so a person can check.
- Descriptions: Vietnamese, 60–220 characters, no emoji.
- Example: `research/2026-12-trekking/taxua.json`.

## A month of trends

```
{"month": 1,
 "tiktokKeywords": ["…", "…"],            // 6-10 searches people make that month
 "seasonalDestinationIds": ["mocchau", …], // 4-6 destination ids, best first
 "dishPlaceIds": ["…"],                    // 3-5 food place ids worth trying
 "sampleTemplateIds": ["mocchau-2d", …],   // plan ids to suggest
 "reasons": {"mocchau": "Hoa mận nở trắng đồi"}}
```

Every id must exist after import (`check` says which don't). Example:
`research/2026-12-trekking/trends-12.json`.
