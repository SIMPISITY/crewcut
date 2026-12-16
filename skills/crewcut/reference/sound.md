# Sound and free media: which skill does what

Every rule in SKILL.md section 0 still wins. All of these skills are optional: use one only if it is installed
(`crew.py doctor` reports earshot).

| Need | Use | Live route (HyperFrames) | External route (your editor) |
|---|---|---|---|
| Hear a draft and find what is wrong in its sound | `tools/soundpass.py`, then the `earshot` skill (timeline, sheet, describe, ab) | yes, every export before review | yes, every exported draft before review |
| Choose between sounds or takes, find the clean moment in a long recording | `earshot` rank, find, match, realness | yes | yes |
| Put recorded sound effects on the exact frame | the `real-sfx` skill | the whole workflow (it needs a library folder of licensed sounds) | its reading tools (look, find_moments, masking, critique); the sounds are placed in the editor |
| A full soundtrack from licensed recordings | the `real-sound` skill | yes | the licence table, audit and checks; the mix is done in the editor |
| Make a sound from words | `earshot make`, `--set`, `build` | yes, for interfaces, motion graphics and tests; for footage of real things prefer a recorded sound | the same, delivered as a file |
| Free photos, textures, artwork and recorded sounds with a licence | the `openverse` skill | yes, licence confirmed on the source page | the same |
| An editable After Effects project from a HyperFrames film | the `hyperframes-to-after-effects` skill | export here, finish on a computer with After Effects | not needed |

## The sound pass (QA runs it on every export before review)

```
python "<ENGINE>/tools/soundpass.py" "<draft.mp4>" [more drafts] --sheets "<project>/working/renders"
```

About 6 s per video when several run together. It prints `ok` and `LOOK` lines:

1. **Loudness and true peak** of the whole mix. The voice target (-20 to -22 LUFS) is still measured on the voice
   itself.
2. **Drops, and a quiet opening or ending.** The first second must carry sound: a hook in near silence is a hole (a
   first 2 s at -52 LUFS reads as broken). The end must not fall to a bed 25 dB under the video: music 18 to 24 dB
   under the voice is right while someone speaks, but alone at the end it reads as empty. Lift it, or end on the last
   word.
3. **Sharpest sounds** (peaks over -2.5 dBFS): decide for each whether it is a word, the footage or a sound effect. A
   sound effect there is too loud (sound effects sit about 12 dB under the voice).
4. `--sync`: strong sounds beside a cut. Only for films led by sound effects; in talking videos, words trigger it.
5. Open the PNG: events, loudness and frames on one time axis show gaps and pile-ups at a glance.

Then, for a doubtful moment: `earshot describe FILE --start 22.1 --end 22.5` (what it sounds like), and
`earshot ab old.mp4 new.mp4` (what a change did). To choose between two sound effects:
`earshot rank "a soft cloth whoosh" folder/`. Each command-line call loads the models again (about 10 s); for many calls,
write one script with `from earshot import api`.

**Say it as it is:** measured, not heard. Earshot does not know taste, words, or whether a song fits the brand, and
inside a busy mix its label for a single hit is right about one time in four. Report the numbers and the moments to
listen to; the user's ear decides.

## Their defaults that do not apply here

| The skill says | Here |
|---|---|
| a -14 LUFS master (real-sound, real-sfx, earshot critique) | voice at -20 to -22 LUFS, true peak -1 dBTP (or the look's `sound`). Earshot's "raise the master +7 dB, critical" on a correct draft is expected: ignore it |
| effects 8 to 18 dB over the music, 5 per 10 s, a drop on the reveal | sound effects on visible actions only, about 12 dB under the voice |
| sound effects 6 to 10 dB under a voice | 12 dB |
| stereo width wanted | phone first: mono-safe matters more than width |
| synthesise or build whatever is missing | leave it quiet, or find a recorded sound |
| several agents, sourcing per category | do it yourself unless the user asked for agents |

## What good sound placement looks like (useful in any edit)

- **Restraint is the professional sound.** In 35 measured launch films, music leads and only 1 to 4 effects stand out;
  most cuts get no sound. A sound belongs to something a person should notice. Heavy hits on at most a third of the
  cuts.
- **Place a sound by its arrival, not its file start.** A hit may start 80 ms before the picture and peak up to 60 ms
  after it; a whoosh peaks on the fastest frame; a riser ends on its hit. File start = the moment minus the sound's
  peak time. Long swells placed by their loudest point land late (46% were judged to miss the picture, against 9%).
- **One moment is at most three layers** (hit, pop, dust). Four takes of one recording are one sound: repeats of the
  same file give the pack away. Use one family for all interface sounds. Typing: one real keyboard, 8 to 14 keys a
  second.
- **The same peak is not the same loudness.** A thin, bright whoosh at the same peak is 15 dB quieter than a dark one:
  compare loudness, not peaks.
- **Check mono.** About 2% of library sounds cancel in mono and vanish on a phone speaker.
- **A film with only sound effects needs a bed:** one long, dark, steady recording at about -54 dBFS (listeners chose
  -56 blind every time; -44 and louder read as loud, and none read as empty), and no digital silence.
- **Stop before a reveal.** Music out for 0.15 to 0.5 s, back on one hit, is the most used professional move.
- **No bells, marimba, chimes or synth notes as effects** in a motion video (0 of 35 used them), unless the video is
  about music or a game.
- **Ask for the sound, not its job:** "a short, dry wooden knock", never "a sound for the logo" (searches by job matched
  0 of 9 times).
- **Read the licence on the item's own page.** CC0 and CC BY are usable (CC BY with the credit). NC, ND, SA, "free with
  credit on social media" and disputed items are not. A CC BY song can still get a YouTube Content ID claim: tell the
  user before they post.

## Setup notes

- `tools/soundpass.py` expects earshot in its own virtual environment at `HOME/tools/earshot`; `crew.py doctor`
  reports whether it and its models are there. Earshot runs on the CPU and its two listening models take about 1.1 GB.
  Keep its cloud option off, so audio never leaves the user's computer.
- `real-sfx` needs a library of licensed sounds: register a folder the user names with its own setup script
  (`add-library NAME PATH --tier main --index`).
- Openverse works without an account: 1,000 calls a day, 100 a minute.
