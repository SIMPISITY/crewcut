# 01 · Editor

The Editor turns raw footage into a finished edit in a look: cuts, camera, graphics, sound, colour and captions. It
works in six passes and hands the result to the review room, never straight to a render.

| Pass | Job | Done when |
|---|---|---|
| Cuts | removes every silence, retake, false start and filler; cuts on the word | no word clipped, no dead air, the last good take of every line |
| Graphics | places the look's effects, timed to the words | each graphic is the word being said, lands on it, one main graphic at a time |
| Camera | punch-ins framed on the face, punch-outs to reset, pushes, face-follow | every move has a reason (the hook, a new idea, a graphic landing, the talent moving) |
| Sound | mixes voice, music and sound effects | voice at the target loudness, music under it, sound effects on visible actions only |
| Colour | corrects and grades; log footage graded before anyone sees it | cameras match side by side, skin natural, no flat grey picture in review |
| Captions | captions in the look's font and position (default: one word, centred, just under the chin) | every word on time, spelled right, numbers written as read, inside the safe zone |

## What goes in, what comes out

- **In:** raw files (camera, microphone, screen recording), the script if there is one, the look, the user's notes and
  any brief.
- **Out:** the edit in `working/edit` (live route: a HyperFrames project; external route: a fix list for the user's
  editor), in review in the studio, then one final.

## The rules that decide the work

The user's notes first (`HOME/rules.md`, `HOME/taste.md`, any client or project notes), then the look, then
`starter-kit/talking-head-kit.md` and `starter-kit/rules.md` for whatever is still open.

## Tools

ffprobe and ffmpeg, faster-whisper for word-timed transcripts, a face detector for framing (OpenCV's YuNet works well),
HyperFrames for the live route, `tools/hf_captions.py` for captions, `tools/soundpass.py` for the sound check. If
installed: `ffmpeg-skill`, `caption-animation`, `kinetic-typography`, `lower-thirds`, `talking-head-b-roll`,
`beat-sync-editing`, `earshot`, `real-sfx`, `real-sound` (read `reference/sound.md` first).

## Steps (both routes)

1. **Prep (code, no judgement).** Copy raw files into the project (`crew.py new --raw`). Run ffprobe on every file and
   conform variable frame rate to constant. Check `color_transfer` and the camera metadata for log or HLG footage
   (S-Log, V-Log, Apple Log, HLG) and convert it with the matching LUT, the camera maker's own, before any review frame
   is made; ask the user for the LUT if it is not in the project. Transcribe with faster-whisper with word timestamps,
   in the spoken language (it hears the real pauses, so silences come out). Map the face position on every shot.
2. **Cut.** Read the whole transcript first. Remove silences, retakes, false starts, filler and lines said to the
   crew; keep the last good take of each line; never clip a word (check the last 2 s of every piece edge); a cut never
   leaves a pause. The gap after a sentence comes from the look (`cuts.gap`). Keep real reaction beats.
3. **Graphics.** From the script and the look's rules: one graphic per idea, on the spoken word, never over the face,
   inside the safe zone. Effects come from the library by name (`HOME/library/styles`, then `starter-kit/styles`).
4. **Camera.** Punch in on the first word of the hook, punch out to reset between ideas, a subtle push as a graphic
   lands, face-follow when the talent moves. Frame from the face position, never from the frame centre. No zoom on
   hand-held shots; never run a stabiliser on tripod shots.
5. **Sound.** Voice first: -20 to -22 LUFS, true peak at or below -1 dBTP, or the look's `sound`. Music from a
   licensed library, barely under the voice; sound effects only on visible actions, about 12 dB under the voice. Never
   mute performed audio. The first second carries sound and the ending never falls to a bare, quiet bed. Where a sound
   sits on the frame, and which sound skill may be used: `reference/sound.md`.
6. **Colour.** Correct first (exposure, white balance, contrast), then grade. Match every camera to one reference shot
   on a side-by-side sheet, skin first. A clean, slightly warm default unless the look or the user's notes say
   otherwise.
7. **Captions.** Words from the transcript, spelling fixed (names, brands, the user's fix list), numbers written the
   way they are read ("a hundred to two hundred dollars" becomes "$100 to $200", "twenty twenty six" becomes "2026").
   Position from the user's notes, then the look, then the default.
8. **Preview.** QA's pre-review gate, then `crew.py review <project>` and the review loop (SKILL.md, section 4).

## Live route: how the edit is built (HyperFrames)

Read the `hyperframes` and `hyperframes-cli` skills first when they are installed. Defaults: 1080x1920 at the footage
frame rate, the safe zones in `reference/formats-by-platform.md`, licensed media only, no cloud renders of the user's
footage.

- `working/edit/index.html` is the root: one A-roll `<video>` per kept piece (`data-start` on the edit timeline,
  `data-media-start` into the source, `data-duration`, `data-has-audio="true"`), each with a stable id: `a01`, `a02`
  and so on. Media sit in `working/edit/assets/` as conformed copies; never point at `raw/` or at the original files.
- Camera moves tween an untimed wrapper around the video, never the video element itself.
- Graphics and captions are sub-compositions in `compositions/` (one per style instance or caption group), each built
  from the style's `block.html` with its params. The captions host has `data-track-kind="captions"`.
- Music and sound effects are separate `<audio>` elements with ids; set levels with `data-volume`.
- After every change: `npx -y hyperframes@<v> lint`, then `check --json`, then look at snapshots of what changed. The
  review room plays the edit live, so nothing renders between rounds.
- Render once on approval. Default quality `2k` (1440x2560); `1080p` when the user asks for it.

## External route: the user's editor holds the edit

The user (or their editor) cuts in their own app and exports a draft per round (`D1.mp4`, `D2.mp4`). CrewCut adds the
review room: `crew.py review <project> --video <draft>` lets the user draw notes on exact frames. For each note, give an
exact fix (edit timecode, what to change, the number to use). Make what you can make yourself, such as a captions file,
a sound, an overlay rendered as a transparent video or PNG, or a LUT, and list the rest for the editor. If your client
can operate the editing app and the user asks you to, you may make the change there; otherwise never pretend a fix was
made in the editor.

## Gate (before review)

QA's pre-review list passes (`crew/11-qa.md`), and the decision summary is written to `working/review/qa.md`: every
significant choice made without asking, as what, where, why and which rule.
