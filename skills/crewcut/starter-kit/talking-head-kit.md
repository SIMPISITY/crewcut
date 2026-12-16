# Talking-head starter kit

The default recipe for one person talking to camera in 9:16 (a reel, TikTok or Short), with numbers. It is the `core`
look written out in full. Your own notes (`HOME/rules.md`, `taste.md`, any project or client notes) win over it, and so
does the look you choose. The full rule list, with ids, is `rules.md`.

## 1. Beat map (25 to 50 s; about 37 s is typical)

| Beat | Time | What happens |
|---|---|---|
| Hook | 0 to 2 s | Voice on frame 1. The claim, the "stop doing this" line or the question, said to the lens on a punched-in frame. The keyword headline is on screen from frame 0 and readable by 1.0 s. |
| Promise | 2 to 5 s | What they will learn, or why it matters. Punch back out to the base framing. |
| Points | 5 s to 6 s before the end | 1 to 5 points. Each point opens with a framing change on its first word, plus one graphic for its idea. |
| Recap | the last 4 to 6 s | A one-line takeaway, often as a note in the top band. |
| Call to action | the last 1 to 2 s | A comment prompt, a website screenshot or a branded end card. Hold about 1 s with a music fade; never end on the last syllable or a look at the crew. |

Write the beat map with times before cutting, and mark the visual chances: punch-ins, punch-outs, runs of jump cuts to
cover, room for text, moments for a graphic or a sound effect. Map the face position from frames first: the head
decides where text goes.

## 2. Pacing numbers

| What | Number |
|---|---|
| Visual change (a cut, a framing change, a graphic, B-roll) | every 2 to 4 s; minimal style 2 to 3 s, dynamic 0.8 to 1.5 s |
| Longest stretch without a visual change | about 6 s |
| Plain talking head plus captions | about 40 to 50% of the seconds |
| Pause cut inside a take | from 0.3 to 0.4 s (quiet = 12 dB under the voiced median), pads 0.08 to 0.16 s |
| Pause not worth cutting | one that saves under 0.2 s |
| Lead-in before speech | about 0.04 s |
| Air after a sentence end | 0.15 to 0.25 s |
| Air inside a phrase | about 0.08 s, never over 0.1 s |
| Shortest clip | about 0.6 s, unless it is one whole, clean word |
| Silent reaction beats kept | about 1 s |
| Pause after a key insight | 300 to 600 ms |
| Punch rate | at most about one punch per 2 sentences, never one per sentence |

Always: the last take of a repeated line, and never a take switch inside a sentence; cut the "3, 2, 1, go"; no pause
at any cut; never clip a word, judging a final s, ts, sh or th on the band above 2.5 kHz.

## 3. Camera kit

The base framing (1.0) is a mid-shot with the eyes at about y 0.32 to 0.36 (620 to 700 px). Framings must be clearly
different (1.0, 1.2, 1.4), never near-identical, and never the same scale on both sides of a cut.

| Move | When | Numbers | Style |
|---|---|---|---|
| Punch in (hook) | the first word of the hook, and the one biggest line | 1.0 to 1.10 for calm footage or soft 1080p, up to 1.15 to 1.25 on 4K | `punch-in-hook` |
| Punch out (reset) | the first word of the next idea after a punch-in, or a section change | back to 1.0, a hard cut by default | `punch-out-reset` |
| Subtle push to a graphic | a graphic lands on a still tripod shot and no punch is running | 1.0 to about 1.04 (at most 1.08) over 1 to 3 s; never stacked with a punch | `subtle-push` |
| Face-follow | the talent moves off centre inside a shot | framing from a face detector (OpenCV's YuNet), smoothed (sigma about 0.3 s), with a guard that reframes when the talent leans | `face-follow` |
| Hidden jump cut | a cut inside a run on one framing | alternate framings rather than slow zooms; a cut inside continuous speech keeps the same framing | |

Limits: stay inside the resolution (about 1.4x from 4K, about 1.15x from 1080p; 1080p crops above 1.25x go soft) and
keep chin, eyes and headroom. A big zoom gets a matched sound; a small reframe gets none.

Footage that changes the plan:
- **Hand-held shots get no zoom, punch or push** (they stay at 1.0); go wider instead.
- **Never stabilise tripod shots:** the stabiliser locks onto the talent and the wall swims. Class each clip from the
  median background motion outside the person.
- Stabilise every hand-held shot with a method that measurably beats the raw clip, or replace the shot. Prefer tripod
  takes (background moving under 0.3 px) for face shots.
- Sunglasses defeat face tracking: use fixed crops. Premium and expert looks stay static: see the `luxury` and
  `expert` looks.

## 4. Caption defaults

| Setting | Default |
|---|---|
| Words | one word at a time |
| Colour | white; an emphasis colour on keywords only, about 1 word in 6 at most |
| Edge | a soft shadow or thin outline, never a heavy stroke; a dark bottom gradient only if needed |
| Position | always centred horizontally, y about 0.57, never following the talent sideways |
| Low framing | chin at or below 0.55: move the captions down just enough (for example to 0.62) |
| Size | small: about 65 to 75 px, about 0.035 of the frame height |
| Case | capitals for one-word captions in English |
| Font | a clean, heavy sans (the starter style uses Montserrat Black); for other scripts, a font made for that script |
| Safe zone | y 0.12 to 0.78, 60 px from each side, 130 px clear on the right between y 0.42 and 0.80 |
| Timing | start about 70 ms after the sustained voice onset, never before it; one sentence per line; no caption under about 0.75 s inside a sentence |

Words said in English stay in Latin script in captions in another language; a brand whose logo is on screen is not
also captioned. Captions follow the framing and never cover a held product. Lock the style before building. The
`word-captions` style and `tools/hf_captions.py` build all of this.

## 5. Keyword headline above the head

- Three tiers: a small lowercase lead-in, a HUGE uppercase keyword and a small follow-up, revealed word by word with a
  fade or blur-in, the keyword last and largest.
- One accent colour, in the top band (0 to 0.30 of the height), at most about 0.75 of the frame width, up for 2 to 4 s
  and gone before the next idea.
- Fit it into the measured space above the hair for each shot, punch-ins included. With no room, use a panel above the
  person or chest height, never touching the head.
- Behind the head only through a clean cut-out.
- Style: `keyword-headline`; for the opening line, `title-card`.

## 6. Graphics rules

1. Every graphic is the word being said, made visible; not said, not on screen.
2. It lands ON the word and leaves when the idea ends, usually on a cut; a life of 1.5 to 4 s.
3. One main graphic at a time: captions plus one headline, card, B-roll window or icon row.
4. Lists of 3 or more build up item by item as they are named, then clear together (`build-up-list`).
5. The head zone (about 0.25 to 0.50 of the height, mapped per shoot) is sacred: above the head, beside the body, at the
   waist or in the bottom third; never half-cover the face.
6. Real visuals (cut-outs, 3D renders, real photo cards, interface cards), no emoji or clip-art.
7. Motion: in on the word in 0.2 to 0.28 s (a pop with a slight overshoot, or a slide-up and fade), out in about
   0.15 s.
8. Emphasis effects 1 to 3 per video (`flash-cut`, `lens-iris`, `whip-transition`, `zoom-through-card`); one graphic
   family per video.

| Zone (1080x1920) | Height | Use |
|---|---|---|
| Top band | 0 to 0.30 | keyword headlines, a B-roll band, a series title, a big logo when named |
| Head | about 0.25 to 0.50 | nothing |
| Beside the body | 0.40 to 0.75 | photo cards, notifications, floating products (on the free side) |
| Chest and waist | 0.55 to 0.75 | captions, icon rows, checklists, `proof-card` |
| Bottom third | 0.70 to 0.95 | product pairs, an app or brand card, a quiz card |

B-roll: literal to the phrase, in the top band (25 to 30% of the height, feathered) with the speaker under it, starting
and ending on main cuts, never repeated.

## 7. Sound

| Layer | Level |
|---|---|
| Voice | -20 to -22 LUFS, even between cuts; true peak at or below -1 dBTP |
| Music | barely audible, 18 to 24 dB under speech with ducking (about -24 for teaching); fades out over about 1.5 s |
| Sound effects | 10 to 14 dB under the voice peak (about 12), on visible events only, varied samples |
| Source | a library you have the rights to; not a track already used for the same brand or series; a new track per video in a batch |

Sound effects: a pop on text, a whoosh on cards and big zooms, a click on buttons, a till ring on money, never a
shimmer, a keyboard under typing. Never mute performed speech under music. With two cameras, use the angle with the
microphone under every shot. Clean noise and reverb; a 30 ms fade at any cut that pops; stereo and phase checked on the
export. Placement and the sound pass: `reference/sound.md`.

## 8. Colour

- Correct first (exposure, white balance, contrast), then a clean, natural, slightly warm look.
- Match every camera to one reference shot on skin and neutrals, measured. Check a sheet of every shot's middle frame:
  any shot that reads as another camera fails.
- One fixed white-balance correction per camera and shoot; never stretch levels until the whites clip. Log or HLG
  footage gets its LUT or tone-map before review.
- Skin natural; no crushed blacks, clipped highlights, heavy saturation, banding or flicker.

## 9. QA before review

Mark each Passed, Failed or Not verified in `working/review/qa.md`; never Passed unchecked.

- [ ] Every cut: no out-point inside sound, no in-point inside sound, no next word leaking in; high-band hiss scan after every clip end
- [ ] The render re-transcribed against the captions: no doubles, none uncaptioned, none leaving early, captions matching the framing
- [ ] Scripted: no repeated line; every changed wording or number flagged
- [ ] Every kept line is the talent (loudness table and mouth strip); no prompt or crew line
- [ ] Hook graphic from frame 0, the hook's point by 1 to 2 s; voice on frame 1
- [ ] Every face shot looks at the lens over all its frames (within about 9 degrees horizontal, 7 vertical), checked on 300 px crops
- [ ] Shake on the background: tripod shots untouched, hand-held shots stabilised and steady; focus measured on the eye band
- [ ] No two neighbouring shots at the same scale, no zoom past the resolution limit, no zoom on hand-held shots
- [ ] Nothing on the face or hair at any framing; one main graphic; a 2 fps sweep for overlaps and edges
- [ ] Captions centred at y about 0.57, inside y 0.12 to 0.78; the last line captioned (last 1 s checked at 8 fps)
- [ ] Voice -20 to -22 LUFS, true peak at or below -1 dBTP, stereo and phase within 1 dB, music never over a word; the sound pass run
- [ ] Colour matched across cameras on the shot sheet; skin natural
- [ ] Ending: a call to action or end card, about 1 s of hold, no look at the crew, nothing running past the end
- [ ] Export: H.264 MP4, 1080x1920 (or the project's render quality); drafts as `D1.mp4`, finals as `final/full-v1.mp4`
- [ ] Rhythm judged from playback of the render, never from stills; at most 3 fix rounds on one problem, then tell the user
