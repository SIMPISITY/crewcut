# CrewCut change log

Newest first. An engine update never touches HOME (`~/CrewCut`): your styles, looks, scripts, taste, rules and
settings stay as they are.

## 1.0.0 (2026-12-16): first public release

- **The crew:** Claude as creative director of 11 crew roles (Editor, Designer, Archivist, Social, Producer,
  Researcher, Trend Scout, Writer, Analyst, Brand, QA), each with its inputs, outputs, tools, steps and gate.
- **CrewCut Studio** on `http://127.0.0.1:4777`, started with `crew.py open`: Library, Looks, Scripts, Projects,
  Review, Trend Radar, Change log, Storage and Settings.
- **The review room:** draw notes on exact frames (Draft, Submitted, Updated, Approved), press Submit all; Claude fixes
  each note, replies, and the preview reloads. `crew.py wait` wakes Claude the moment notes arrive. Approve, then
  render once.
- **Two edit routes:** `live` (the edit is HyperFrames code that plays live and renders once) and `external` (cut in
  any editing app, review the exported draft with the same frame-accurate notes).
- **Looks:** a whole edit style by name. Six starter looks (`core`, `beauty`, `luxury`, `arcade`, `expert`, `playful`)
  and 14 starter styles with rendered demos.
- **Style Lens** (`tools/lens.py`): studies any reference edit frame by frame and rebuilds its style into the library.
- **Trend Radar** (`tools/radar.py`): outliers in your niche every 12 hours, a remake backlog, a calendar and your own
  numbers.
- **Overnight Queue:** many edits taken to review-ready, one after another, while you are away.
- **Hook variations** and **Remix** (a reel you like, rebuilt as your own version).
- **The Wrap:** after every finished video, what was learned becomes taste and rules, saved only on your yes.
- **The sound pass** (`tools/soundpass.py`, with earshot): loudness, holes, quiet openings and endings, before review.
- **Storage:** Clean up, Delete raw or Final only, always with a dry run first, to the Recycle Bin or Trash.
- Starter rules and a talking-head kit with concrete numbers for cuts, pacing, camera, captions, safe zones, sound,
  colour, endings and QA.
- HyperFrames pinned in one place (`HF_VERSION`). Windows fully tested; macOS and Linux in beta.
