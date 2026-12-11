# SVG_FUNNEL

Public workspace for building SVG assets that funnel into **SlipCurve Drawings**.

- Build SVGs here; finished assets live in `svg/`.
- This repo is served as a GitHub Pages site so assets can be linked and pulled directly.
- Naming: lowercase kebab-case, e.g. `svg/pump-schematic.svg`.


## For agents: what this repository is

SVG_FUNNEL holds SlipCurve's MasterFormat takeoff symbols in their full-quality form, so they can be
made beautiful here without touching SlipCurve. It is to the Symbol Library what the Landbraid mirror is
to SlipCurve GIS: a public repository that SlipCurve reads at run time, with the built-in packs as the
fallback when it cannot.

- `svg/<division>/<key>-<style>.svg`: the SVG art of every symbol, 948 symbols in three styles
  (`engineer`, `trades`, `layperson`). `<division>` is the two-digit MasterFormat division, or `an` for
  the shared annotation set. Names are lowercase kebab-case, as above.
- `svg/<division>/renders/<key>-still.webp`, `-small.webp`, `-turn.webp`: photoreal renders of a real
  product (1024 px still, 240 px still, 24-frame turntable). Only symbols that have one.
- `svg/<division>/renders/<key>-hero.webp`: the same product as an opaque 1024 px studio still on a dark
  sweep (round 2 renders on). Optional: a render without it is still complete.
- `catalog.json`: one record per symbol with every file's path, size and sha256, and for each render
  its product-source record. SlipCurve reads this file.
- Since format version 2 the catalogue is split, because one file grew past the 1 MiB cap.
  `catalog.json` is the index: format, repository, site, raw, styles, svgWrap, importedFrom, licence,
  `rigs` (each studio rig once, its id `rig-` plus the first 12 hex of the sha256 of its content) and
  `divisions`, where each division also lists `files`: the path, bytes and sha256 of
  `svg/<division>/symbols.json`. That file holds the division's symbol records, one per line, and each
  render names its rig by id (`"rig": "rig-9fd0c562a58e"`) instead of repeating it. A division that
  outgrows one file goes on in `symbols-2.json` and so on; the save does that on its own.
- `tools/common.py` reads the split into the old single-dict form and writes it back, so the tools
  work on one dict. `tools/catalog_v1.py --against <commit>` rebuilds the old single file from the split
  and compares it with that commit's catalog.json, as JSON and as bytes.
- `tools/`: the import, build and check scripts. Python 3, Pillow for render imports, Node for the
  SlipCurve comparison. No GitHub Actions.
- `.nojekyll`: GitHub Pages serves every file as it is.

## The rule: no invented values

Nothing in this repository is typed from memory or guessed.

- The SVG art was imported byte for byte from SlipCurve's packs (`engine/symbols/div*.js`). A file is
  `svgWrap.prefix` + the pack's artwork string + `svgWrap.suffix`, and `importedSha256` is the sha256 of
  that artwork string. The check proves it.
- Every render carries a `source`: the products it depicts (manufacturer, catalogue number, description,
  URLs of the product page and the drawing or datasheet), and `dimSources`, the render pipeline's own
  line for every value group. `values` sorts those lines by what each says about itself: `read` (printed
  on a document), `measured` (scaled from a drawing), `approximate` (estimated where no source gives the
  value), `notSourced` (a rendering choice), `other`. A line is never reworded.
- A render built on one or more approximate values carries `render.approximate`: which values were
  estimated and from what, as the specs give it. Approximate is allowed (Gabriel, 2026-12-10) only when
  the record says so: an import whose `dimSources` hold an approximate line without that record is refused.
  A render built only from a maker's overall envelope carries `render.generic` the same way.
- Pixel sizes, frame counts and frame durations in the catalogue are read from the files.
- A render with no product URL or no `dimSources` fails the check and SlipCurve refuses it.
- If a value cannot be sourced, say so in `dimSources` under NOT SOURCED, or estimate it and mark it
  APPROXIMATE with what the estimate rests on. Never leave an estimate unmarked.

## How symbols flow into SlipCurve

1. This repository is published at https://gostrogis.github.io/SVG_FUNNEL/ by GitHub Pages.
2. SlipCurve's `engine/mc-symbols-funnel.js` reads `catalog.json` from that site, and from
   https://raw.githubusercontent.com/GOSTROGIS/SVG_FUNNEL/main/ when the site does not answer. Every
   request goes through SlipCurve's network layer with no credentials.
   With format version 2 it reads the index, then the symbols files of the divisions it needs (all of
   them by default), and writes each render's rig back in from the rigs table. If any of those files
   cannot be read, that source counts as unread and the next one is tried. It still reads a version 1
   single file.
3. Each render record is handed to `MCSYM.attachRender()`, which refuses a render with no source, a path
   outside `svg/` or a style other than trades or layperson. The SVG sanitiser is unchanged and no image
   is ever put inside an SVG.
4. The Symbol Library shows the render in the Trades and Plain views and in the detail panel, with its
   products and sources. The turntable loads only when asked for.
5. When the catalogue cannot be read (opened from disk, offline, not published) SlipCurve draws exactly
   what its built-in packs draw. They are the offline fallback.

SVG art redrawn here is not yet swapped into SlipCurve at run time. SlipCurve lists the redrawn files
(the catalogue marks each `redrawn: true`) so the packs can be regenerated from them.

## How to work here

Before every push:

```bash
python3 tools/catalog.py build      # refresh sizes, hashes and redrawn marks after an edit
python3 tools/catalog.py check      # exit 1 on any failure
python3 tools/catalog.py check --slipcurve ../slipcurve   # also compare the art with SlipCurve's packs
```

Never edit `catalog.json` or a `symbols.json` by hand: change the files, then run build, which rewrites
both, their sizes and hashes. Commit `catalog.json` and `svg/` together (`git add -A catalog.json svg`
takes the symbols files too). The check fails on a symbols file the index does not name, a hash that
does not match, a rig id that is not made from its content, a rig no render names, or a rig written out
in a symbols file.

Redraw a symbol: edit `svg/<division>/<key>-<style>.svg` and keep the frame (`viewBox="0 0 54 48"`, the
svgWrap prefix and suffix). Run build, then check. Engineer art draws in `currentColor`.

Add a render: put `<key>.png`, `<key>_240.webp` and `<key>_turn.webp` in a folder and the pipeline's
`specs.json` beside them, then

```bash
python3 tools/import_renders.py --out <folder> --specs <folder>/specs.json \
    --renderer "<renderer and version>" --run "<which run>" <key>
```

The PNG master is never copied: it is encoded once to the still WebP (quality 90) and its size and
sha256 are recorded. A key must already be a symbol in the catalogue.

Round 2 renders come from the batch runner, which names its files `<key>.png`, `<key>-240.webp`,
`<key>-turn.webp` and `<key>-hero.png`. Import them with `--layout r2 --rig _rig2`. The hero PNG is
encoded once to `<key>-hero.webp` the same way as the still, and the catalogue records it under
`render.hero` with its master's size and sha256. Records made before the hero existed stay valid.

Add a symbol: add it to SlipCurve's kit and regenerate its packs (`node tools/symbolgen.mjs` there),
then re-import here with `python3 tools/import_slipcurve_art.py ../slipcurve`. The import keeps every
SVG redrawn here unless `--force` is given, and keeps every render.

## Licence notes

No licence note came with the SVG art. The packs name their source as the owner's kit (SlipCurve
`tools/symbolkit`, 2026-09-07), and each symbol keeps its `artSrc` record. No licence note came with
the renders. Each render names the products it depicts and the public documents its sizes came from.
The renders are made by the SlipCurve render pipeline (Blender, Cycles). Product names and catalogue
numbers belong to their manufacturers.

## Memo, 2026-12-08: electrical and mechanical sourcing complete

Every physical symbol in MasterFormat Divisions 21, 22, 23, 25, 26, 27 and 28 (289 symbols) is now
sourced or skipped with a reason. Symbol sourcing is paused here, as Gabriel asked.

| Division | Symbols | Rendered | Sourced, waiting to render | Skipped |
|---|---|---|---|---|
| 21 Fire suppression | 20 | 2 | 16 | 2 |
| 22 Plumbing | 41 | 6 | 13 | 22 |
| 23 HVAC | 32 | 17 | 15 | 0 |
| 25 Integrated automation | 14 | 0 | 13 | 1 |
| 26 Electrical | 125 | 26 | 40 | 59 |
| 27 Communications | 24 | 3 | 16 | 5 |
| 28 Electronic safety and security | 33 | 4 | 12 | 17 |
| Total | 289 | 58 | 125 | 106 |

- Each sourced symbol is built from one real product's dimensioned drawing. Its source, document number
  and any flagged value are in `source/src/specs.json`, and its status in `source/src/manifest.json`.
- A skipped symbol keeps its 2D art. Its reason is under `hold` in the manifest: most makers publish only
  an overall size for a shaped housing, a drawing disagrees with its own dimensions, or the maker's site
  refuses script downloads (Eaton, Schneider, Littelfuse, Acuity). A hand-downloaded PDF can reopen one.
- The 125 sourced symbols render on the PC kit and are pushed here as they finish.
