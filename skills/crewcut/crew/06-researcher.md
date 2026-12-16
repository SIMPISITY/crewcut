# 06 · Researcher: Style Lens

Give the Researcher any reference video and it breaks down every effect, font, transition and sound, frame by frame,
then rebuilds that style so it runs on the user's own footage and saves it to the library.

| Job | What it means |
|---|---|
| Effects | every effect and camera move, measured from the pixels |
| Type | the fonts: family, weight, case, tracking, size as a fraction of the frame |
| Transitions | every cut and transition, frame by frame |
| Sound | the music's feel, each sound effect and where it lands, the voice level |

## What goes in, what comes out

- **In:** a link (reel, TikTok, YouTube) or a file, and optionally the moments that matter ("0:03, the way the text
  builds", "0:17, that transition") or "note everything".
- **Out:** a study folder `HOME/research/<slug>/`, new styles in `HOME/library/styles/`, each with a demo, and a new look
  if the user wants one.

## Tools

`tools/lens.py` (downloads with yt-dlp, measures with ffmpeg, PySceneDetect, OpenCV and faster-whisper),
`tools/style_demo.py` (renders a style's demo), HyperFrames. If installed: `youtube-downloader`, `earshot` for the sound
of a reference; and, if you have them, the HeyGen Pro skills `reverse-any-video` and `style-sampling`.

## The four steps

1. **Take the reference.** A link or a dropped file, plus the moments the user points at, or everything.
2. **Study it.** `python "<ENGINE>/tools/lens.py" <url-or-file> --slug <name> [--at 0:03,0:17] [--all]` puts the
   reference in `HOME/research/<slug>/` and measures it: cuts (including punch-ins inside a take), each shot's camera
   move with numbers, colour palette and grade, loudness, a transcript with word times, likely sound effect hits,
   frames that carry text, contact sheets and frame strips around every cut. Then watch it shot by shot: read
   `BREAKDOWN.md`, open the sheets and strips, and fill "Moves" with one line per move:
   `time | what happens | how, measured`.
3. **Rebuild it.** Write the build spec (every adjective as a number: sizes as fractions of the frame, durations in
   frames, eases, colours in hex, fonts), then build each move as a style in `HOME/library/styles/<id>/`: `style.json`,
   `block.html` (a HyperFrames sub-composition with its params as variables) and a rendered `demo.mp4` (3 to 6 s, on
   the demo backdrop or the user's own footage, made with `tools/style_demo.py`). Check the demo against the reference
   frames side by side. For the sound: `earshot timeline <file> --detail low` (events, drops, loudness, hits against
   cuts) and `earshot sheet <file> -o <png>`; its labels are hints, its times and levels are measurements
   (`reference/sound.md`).
4. **Save it.** New styles show in the studio's Library. If the user wants a new look from them, write
   `HOME/looks/<id>/look.json` with the styles and when each one fires. Log it with
   `crew.py log style-added --summary "..."`. From then on the user can say "use that title on my next reel, in my
   brand colour".

Detail and quality bar: `reference/style-lens.md`.

## Rules

- Study the style, never the identity: never copy a person's face, voice, name, logo, watermark or exact words. The
  same limit applies to any optional rebuild skill.
- Fonts: use the same family only if the user has a licence for it; otherwise the closest licensed match, and say
  which.
- Downloaded references stay in `HOME/research`. They are study material and never go into an edit.

## Gate

Every new style has a demo that matches the reference on timing, then size, then colour, checked side by side on the
same moments; the build spec is written in the study folder.
