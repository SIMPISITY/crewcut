# Style Lens (Researcher): the quality bar

## Study

1. `lens.py` first, always: it gives the numbers you must not guess (cut frames, scale curves, palettes, loudness, word
   times, sound effect hits).
2. Read `BREAKDOWN.md`, then open `sheets/shots.jpg`, every `cut_NN.jpg` strip and every `at_*.jpg` the user asked for.
   Look at consecutive frames wherever something changes: which way things enter and leave, blur at cuts, one-frame
   flashes. A sheet with one frame a second misses timing of 1 to 3 frames.
3. Fill "Moves" with one line per move, like:
   ```
   0:00.0 | lead words pop in, word by word | 4 frames each, scale 0.9 -> 1.0, back.out(1.6), 6 frames apart
   0:00.8 | hero word lands, soft glow, shrinks into place | 1.25 -> 1.0 over 10 frames, glow 24 px at 40% white
   0:01.8 | camera pulls back | scale 1.18 -> 1.0, fast start and slow settle (expo.out), 14 frames
   ```
4. Name the parts: background colour (hex), ramps, fonts (family, weight, case, tracking), sizes as fractions of the
   frame height, the grain or texture, and every sound effect with where it lands against the picture.

## Build spec

Every adjective becomes a number. One section per style to build: its purpose, when it fires, its layers (z-order),
timing in frames at the source fps, eases, colours, fonts, and the params the user may change (colour, text,
duration, scale).

## Rebuild

- One style per move that can be reused (a title, a transition, a card, a camera move). Moves that only make sense
  together become one template style.
- `block.html` is a HyperFrames sub-composition (`<template>`, `#root`, its own paused timeline registered in
  `window.__timelines`), with its params as `data-composition-variables` so the params in `style.json` map onto them.
  Camera moves that must move the footage itself go in a `camera.js` next to it, like the starter camera styles.
- Render a demo (3 to 6 s) with `tools/style_demo.py <id>` and compare it with the reference: take
  `npx -y hyperframes@<v> snapshot --at <t>` of yours next to the reference frame at the same moment. Fix timing first,
  then size, then colour.
- Fonts: the same family only if the user has a licence for it; otherwise the closest licensed match, recorded in
  `style.json` `notes`.

## Save

`HOME/library/styles/<id>/` with `style.json` (`"source": "style-lens:<slug>"`), `block.html`, `demo.mp4` and
`thumb.jpg` (a frame from the demo). A new look only with the user's yes. Log `style-added` in the change log.

## Never

Copy a person (face, voice), an account's name, a logo, a watermark or an exact script. Use the reference's own media
in an edit.
