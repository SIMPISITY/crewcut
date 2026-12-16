# Starter rules

The rules every new CrewCut edit starts from, with the numbers that make them checkable. They come from real, reviewed
edits and stay only where they held up. They are defaults: **your own notes always win** (`HOME/rules.md`, `taste.md`,
`voice.md`, and any project or client notes you keep), and so does the look you choose. Where a rule says "the brief",
read "the brief, or your instructions" when there is no brief.

Rule ids (CUT-03, CAP-07) are for reference: QA, decision summaries and The Wrap cite them. The talking-head recipe,
with a beat map, is in `talking-head-kit.md`. Sizes assume a 1080x1920 frame; y values are fractions of the frame
height from the top.

## Cuts and takes

- **CUT-01** Never clip a word: trim every piece edge to the voice, and check both sides of every cut for a clipped word or a tiny leftover sound.
- **CUT-02** No pause at a cut: each clip starts about 0.04 s before speech (measured against the speech level, not breath or room tone) and ends right after its last word has fully decayed, soft tail included.
- **CUT-03** Sentence ends keep 0.15 to 0.25 s of air; joins inside a phrase stay tight, about 0.08 s and never more than about 0.1 s.
- **CUT-04** Judge quiet final consonants (s, ts, sh, th, -tion) on the band above 2.5 kHz, never on the broadband level. Never cap an out-point on a guess that the next sound is the next word: re-transcribe across the cut first.
- **CUT-05** Cut the "3, 2, 1, go" on every shot, including a quiet "one, go" at -40 to -49 dB right before the first word.
- **CUT-06** Cut pauses inside a take from about 0.3 to 0.4 s (quiet means 12 dB under the take's voiced median), with 0.08 to 0.16 s pads. Never cut a pause that saves under about 0.2 s: it only adds a framing jump.
- **CUT-07** Keep the pauses that mean something (a breath before a big line, comic timing, an emotional beat), and keep silent reaction beats of about 1 s.
- **CUT-08** No clip under about 0.6 s unless it is a whole, clean word: drop a lone breath or filler, and join a short clip with words in it to its neighbour.
- **CUT-09** Keep the last take of a repeated word or sentence and, after a stutter or restart, only the corrected attempt. Never switch takes inside a sentence: if the last take only re-says the end, play the whole sentence from the earlier full take.
- **CUT-10** A take boundary sits in silence, and a cut inside continuous speech keeps the same framing: framing changes go after a finished sentence.
- **CUT-11** In a two-shot dialogue, never cut the pauses between quick back-and-forth lines: each cut jumps both people.
- **CUT-12** Before picking takes, build a loudness table per line (the 80th percentile of 20 ms levels). The person on camera usually reads about -18 to -29 dB and voices off camera about -34 to -45 dB: keep only the loud lines.
- **CUT-13** Confirm every kept line with a mouth strip (face crops at 4 to 5 fps) and the speaker's pitch. If no mouth on screen moves, it is an off-camera line; a matching pitch does not prove who spoke. Still unsure: cut it, and tell the user which lines went on suspicion.
- **CUT-14** A phrase heard twice in a row is a line fed from off camera followed by the performance: keep only the second, the one the lips match.
- **CUT-15** On shoots where someone reads lines aloud for the talent, pick lines only from the loud speech bursts, each transcribed on its own. Text that a whole-file transcript places in quiet stretches is the prompt (the talent ran 15 to 25 dB louder on phone audio).
- **CUT-16** Keep only lines that belong to the script; cut lines said to the crew, except in point-of-view skits where the person behind the camera is part of the script.
- **CUT-17** Keep only confident moments to camera: cut any frame where the talent looks away, at the crew, up, confused or hesitant. Prefer shots smiling at the lens for openings and endings. When unsure, cut it.
- **CUT-18** Keep face shots clear from 1 s before to 2 s after every crew or director line, start shots after the talent has settled into the pose, and cover set-up or application moments with inserts that show no face.
- **CUT-19** Every demo or B-roll shot starts with the action already happening, 0.1 to 0.3 s before its peak, never on the still pose before it.
- **CUT-20** Never use the same stretch of footage twice in one video, and never repeat a B-roll shot or angle.
- **CUT-21** Use J and L cuts (the sound leads or trails the picture by a few frames) where a hard cut on both feels abrupt: a new section, a cut to or from B-roll, a reaction.
- **CUT-22** When a spoken line names a reaction or an action (screaming, laughing), put that actual moment on screen with its own sound.

## Pacing

- **PACE-01** Aim for a visual change (a cut, a framing change, a graphic, B-roll) every 2 to 4 s on a talking head: 2 to 3 s in minimal styles, 0.8 to 1.5 s in dynamic ones. It is a guideline, not a quota: the strongest rhythm wins, not the fastest.
- **PACE-02** Never more than about 6 s with no visual change. About 40 to 50% of the seconds are plain talking head with captions; never 10 s of stacked graphics.
- **PACE-03** "No aggressive cuts" means no jarring cuts (runs of jump cuts on one framing, cuts mid-gesture, text that jumps), never slow pacing: short-form stays fast.
- **PACE-04** Before stacking jump cuts on one framing, try a reframe, a reaction or B-roll: eight jump cuts in a row feel basic.
- **PACE-05** Hold 300 to 600 ms after a key insight.
- **PACE-06** Never force cuts onto every beat of the music; land big reveals and section changes on a musical accent where it fits.

## Camera

- **CAM-01** Every zoom has a reason (a key line, a reaction, contrast, a section change, energy): never one per sentence, never to hit a count. A static shot is fine.
- **CAM-02** Use clearly different framings (1.0, 1.2, 1.4), never near-identical crops, and never the same scale on both sides of a cut.
- **CAM-03** Hide jump cuts by alternating framings on the cuts (for example 1.0 and 1.2) rather than with slow zooms, with at most about one punch per 2 sentences.
- **CAM-04** Punch in on the stressed word (the hook, the key line) and punch back out to the base framing at the next idea, for contrast. The scale is a choice per look (see the end of this file).
- **CAM-05** Stay inside the resolution: about 1.4x from 4K and about 1.15x from 1080p (1080p crops above 1.25x go soft on export). Keep chin, eyes and headroom, with no unexplained crop jumps.
- **CAM-06** No zoom, punch-in or push on hand-held shots: keep them at 1.0 and go wider.
- **CAM-07** Stabilise hand-held shots with a method that measurably lowers camera-only motion against the raw clip; replace the shot if no method clearly beats the raw clip.
- **CAM-08** Never run tripod footage through a stabiliser: it locks onto the talent and the wall swims. Class each clip as tripod or hand-held from the median background motion outside the person.
- **CAM-09** Steadiness, in order of choice: a tripod take (background moving under 0.3 px), then the steadiest window of a hand-held take, then a stabilised hand-held take. Judge on the background only, and build face shots from the tripod camera when a shoot has one.
- **CAM-10** Aim at the median shake of approved reference edits (a mean of about 0.7 px), not at their worst tenth (2.2 to 3.8 px is too lenient a bar).
- **CAM-11** Never hold a subject locked across seconds of hand-held camera travel (the picture bends): use a short, steady window, and check every stabilised shot for bending in motion.
- **CAM-12** Stabilise over the delivered range only, with no handles (handles changed the lock from 1.4 to 7.8 px per frame), and check framing after stabilising: the stabiliser's zoom can crop products.
- **CAM-13** Straighten crooked frames (level the horizon) as standard prep.
- **CAM-14** Never crop a two-shot so that faces sit at or past the frame edge: prefer the full frame to a tight middle crop.
- **CAM-15** Frame the talent from a face detector (OpenCV's YuNet works), smoothed (sigma about 0.3 s), with a guard that reframes when the talent leans. Head-shape centres drift about 50 px when the head turns, and sunglasses defeat tracking: use fixed crops there.
- **CAM-16** When a scene was shot from two angles, alternate them; never one angle for the whole video.
- **CAM-17** For in-camera whip or zoom transitions, cut blur to blur on the frames both clips share, with a dissolve of 2 to 3 frames at most, so the move never plays twice.

## Graphics

- **GFX-01** Every graphic is the word being said, made visible. If nobody says it, it is not on screen.
- **GFX-02** A graphic lands on the word and leaves when the idea ends, usually on a cut: a life of 1.5 to 4 s. Only frame graphics (a logo, a series title, a quiz card) stay longer.
- **GFX-03** One main graphic at a time: captions plus one headline, card, B-roll window or icon row.
- **GFX-04** A list of 3 or more builds up item by item as each is named, and clears all together, with no empty or greyed slots for items not yet said.
- **GFX-05** Free side: with the talent right of centre, side graphics go on the left, and the other way round; headlines align to the free side.
- **GFX-06** Real things look real: cut-out photos with no box for objects, 3D renders for products, real photos in cards for people. No emoji, clip-art or generic stock icons (clean white line doodles are fine).
- **GFX-07** A hook graphic is on screen from frame 0, and the hook keyword is readable by 1.0 s.
- **GFX-08** Tag each script line with a graphic (an idea to a headline, a noun to a cut-out or photo card, a list to a build-up, a number to a highlight box, a brand to its logo, a question to an interface card), keep only the strongest 50 to 60%, and use one graphic family per video.
- **GFX-09** Graphics enter fast and smooth (a 0.2 to 0.28 s pop with a slight overshoot, or a short slide-up and fade), never a hard cut-in; exits lift or fade in about 0.15 s. Swapping content in one spot keeps the card steady and rolls the content over with about 0.1 s of overlap.
- **GFX-10** Emphasis effects (a light leak, a red tint flash, a black-and-white freeze, a big word behind the head) stay at 1 to 3 per video.
- **GFX-11** B-roll is literal to each phrase, starts and ends on main-video cuts, has clean first frames (no home screen, empty floor or back of a head), and is punched in on phone screens so their text reads. Search the whole folder, and say which words have no footage.
- **GFX-12** Never build a fake phone screen or other missing footage yourself: tell the user what to ask for.
- **GFX-13** Text and graphics never cover the product or the talent: put stock footage in a panel above the person, with them reframed below, and never add a label box that repeats what the captions already say.
- **GFX-14** Quiz formats get a visible timer with a normal clock (1 tick per second), a quiet "correct" ding, a ta-da on the win, and the point added the moment the answer is given.

## Captions

- **CAP-01** Default: one word at a time, small, white, with a soft shadow or thin outline (never a heavy stroke), always centred horizontally at y about 0.57 and never following the talent to one side. A dark bottom gradient only when white captions need it.
- **CAP-02** When the chin sits at or below about 0.55 (low framing), move the captions down just enough to clear it (for example to 0.62).
- **CAP-03** Sizes: captions about 65 to 75 px tall (about 0.035 of the frame height), card labels about 48 to 55 px, keywords about 95 to 125 px.
- **CAP-04** One-word captions in English read best in capitals. Fast formats may use 1 to 3 words; premium and interview pieces, phrases of 4 to 7 words.
- **CAP-05** Lock one caption style before building and keep it to the end. The emphasis colour goes on keywords only, about 1 word in 6 at most.
- **CAP-06** One caption line holds words of one sentence only, and a short phrase is never broken across two captions when it fits in one.
- **CAP-07** A caption starts with the voice, never before it: about 70 ms after a sustained onset (one that lasts at least 80 ms), never on a breath or a lip click.
- **CAP-08** Transcript word times run 0.1 to 0.3 s early (up to 0.8 s at the start of a take) and stretch over pauses: time captions from speech onsets, or from a re-transcription of the export, never from raw transcript times.
- **CAP-09** No caption under about 0.75 s inside a sentence (join up to 4 words or 26 characters), and captions run on across gaps under 0.35 s.
- **CAP-10** Every spoken word is on screen exactly once, names included, and a caption stays until its last word is said.
- **CAP-11** Captions follow the framing: when the frame switches, the caption moves on the same frame, and a caption that straddles the switch is split there.
- **CAP-12** A caption that starts exactly on a picture cut can flash a frame early: start it 2 frames in. A word that spans a cut is never captioned twice.
- **CAP-13** In captions in another language, words said in English stay in Latin script, and scripts never mix inside one word. A brand name whose logo or card is on screen is not also captioned.
- **CAP-14** Bilingual captions are pairs matched by meaning, one pair at a time, in fixed line slots set from the font metrics, never touching each other.
- **CAP-15** Transcribe in the spoken language: a transcript run in the wrong language mode drifted up to about 2.5 s. In right-to-left captions, write spoken numbers so the line keeps its direction, and check on a rendered frame.
- **CAP-16** Text behind the talent only with clean edges (hair, hands, movement) and readable text; otherwise it goes above the head.
- **CAP-17** Captions never cover a product held at chest height: put the line between chin and product, or above the heads in tight two-shots.

## Safe zones

- **SAFE-01** Essential text stays inside y 0.12 to 0.78, at least 60 px from each side, and 130 px clear on the right between y 0.42 and 0.80 (where the platform's buttons sit). Check on rendered frames.
- **SAFE-02** Platform interface zones: top 250 px, bottom 320 px (400 px or more on TikTok and ads), sides 90 to 120 px.
- **SAFE-03** The head zone (about 0.25 to 0.50 of the frame height, mapped per shoot and per punch-in) is sacred: graphics go above the head, beside the body, at the waist or in the bottom third, and never half-cover the face.
- **SAFE-04** When there is room above the head, headlines, cards and logos go there, clear of the measured top of the head. A graphic that must reach the head goes behind it, through a clean cut-out of the person.

## Sound and loudness

- **SND-01** Voice at -20 to -22 LUFS, even between cuts, with true peak at or below -1 dBTP. This is quieter than the -14 LUFS master some tools aim for: for talking videos, the voice target wins.
- **SND-02** Music barely audible: 18 to 24 dB under speech, with ducking (about -24 for teaching, about -18 for lifestyle). It never covers a word.
- **SND-03** Sound effects sit 10 to 14 dB under the voice peak (about 12), only on purpose (zooms, text reveals, transitions, product reveals, comic beats, section changes), with varied samples. A big zoom gets a matched whoosh or soft impact; a small reframe gets none.
- **SND-04** Graphic sound effects: a pop on text, a whoosh on cards, a notification sound, a click on buttons, a till ring on money, never a shimmer. Typing text gets keyboard sounds. Repeated dings sit low (about -20 dB).
- **SND-05** Music and sound effects come from a library you have the rights to: read the licence. Do not reuse a track already used for the same brand or series, and give each video in a batch its own track.
- **SND-06** Never mute spoken or performed audio and cover it with music: music sits under speech and never replaces it.
- **SND-07** Keep source audio only where the talent clearly talks to camera, plus any reaction the script points at. Mute crew cues, private chat and other stray sound, and let the music carry those parts.
- **SND-08** On two-camera shoots, find the angle with the microphone by measurement (a much lower noise floor, for example a 10th-percentile level of -56 dB against -37 dB), sync the angles by cross-correlating their sound envelopes to about 1 ms, and use only that angle's audio under every shot.
- **SND-09** Music, in order of choice: the exact track the brief or its reference names; then a track like the reference's or the brand's past edits; then a library bed, only if it fits the brand's energy. Match the audience and the culture, and ask when unsure.
- **SND-10** Lip-sync check before cutting: if the talent mouths words that are not on the camera track, get the song first and sync it to their lips.
- **SND-11** Listen to the first seconds of every trend or reference track (clicks, ticks, about 0.4 s of silence before it starts), and start the video where the action and the music start.
- **SND-12** Music fades out (about 1.5 s) and is trimmed to the end of all the video, end card included, so nothing runs past the end.
- **SND-13** Check stereo and phase on every export: each channel and the mono sum within about 1 dB of each other. A raw file with one silent channel gets a dual-mono copy before building.
- **SND-14** Clean the voice as standard (no background noise, no reverb) and add a 30 ms fade at any cut that pops. Heavy voice isolation only when the user allows it: it can sound processed.
- **SND-15** Set loudness with a measured gain (measure, then apply), and bake the gain into the audio file: some editors ignore clip volume on imported audio.

## Colour

- **COL-01** Correct first (exposure, white balance, contrast), then grade the look. Grading, stabilising and levelling are standard prep, not optional polish.
- **COL-02** Match every shot to one reference shot per video on skin and neutral areas (white-balance gains, exposure, saturation), measured, not by eye alone.
- **COL-03** Before export, look at a sheet of every shot's middle frame in order: any shot that reads as a different camera fails.
- **COL-04** Skin stays natural: no crushed blacks, clipped highlights, heavy saturation or sharpening, and no banding or flicker across cuts.
- **COL-05** Default look: clean, natural and slightly warm, with lifted contrast, following the reference's mood.
- **COL-06** Use one fixed white-balance correction per camera and shoot, measured on neutral subjects: automatic balance per shot over-corrects frames that are mostly one colour. Never stretch levels until the whites clip.
- **COL-07** Check `color_transfer` on every new batch: log footage needs its LUT, matched to the approved edit; S-Log LUTs crush ordinary Rec.709 footage; HLG clips are tone-mapped after crop and scale.

## Type and layout

- **TYPE-01** Design every overlay on the full 1080x1920 frame at scale 1.0, and preview it over real frames with the safe-zone box.
- **TYPE-02** One palette, one type system and one motion language per video. Ease in and out; no gratuitous bounce, spin or generic "pro" effects.
- **TYPE-03** Few, clean, premium graphics: fill plus a soft shadow, smooth fades, consistent sizes, small rather than big.
- **TYPE-04** Keyword headline: a small lead-in, a HUGE keyword and a small follow-up, revealed word by word, in one accent colour, in the top band, at most about 0.75 of the frame width, up for 2 to 4 s.
- **TYPE-05** Sizes: literal cut-outs about 0.15 to 0.25 of the frame width with a soft shadow; photo cards about 0.25 to 0.35, with a rounded or white border and a drop shadow.
- **TYPE-06** Text is aligned: lines in one card share one exact edge (the right edge for right-to-left text) or one centre axis, and a label and its field centre as a group. Measure widths, never guess.
- **TYPE-07** Text keeps one fixed position for its whole life, appears and leaves on cuts, and never jumps between top and bottom.
- **TYPE-08** Multi-line display titles sit tight: a line height of about 1.05x the size, not a font's default of about 1.4x. Check the spacing on a rendered frame.
- **TYPE-09** Solid cards and phone screens are fully opaque, and any grade layer sits below the graphics so brand colours are not tinted.
- **TYPE-10** Product cut-outs: the brand's own packshots first; otherwise a local matting model, then remove the colour spill, choke the edge 1 to 2 px, feather about 1 px, and check at 200% on white, on black and on the real frame.
- **TYPE-11** Set figures in a sans where a display serif's numerals mislead.
- **TYPE-12** Fonts render at different sizes for the same point size, and Latin text set in an Arabic font can run about 1.6x larger: check every text width on an exported frame.

## Words on screen

- **WORD-01** Never invent dialogue, figures or claims: every number, price, spec or product name on screen was said, or is in the brief or the brand kit. Check each one.
- **WORD-02** On-screen copy uses the brief's own wording when there is a brief; do not write your own storyline copy over it.
- **WORD-03** When what was filmed or said differs from the brief, the cut, the captions and any on-screen questions follow the footage and the voice.
- **WORD-04** Captions follow what the talent actually says, in their own dialect, not the brief's written version. When the user corrects a line by ear, the user wins over the transcript.
- **WORD-05** Leave an unclear word uncaptioned rather than guess, and never put an unclear date or place on screen.
- **WORD-06** Hook copy: the first spoken line is the claim, the question or the relatable situation (never "hey guys"), and the topic is on screen from frame 1.
- **WORD-07** Spell brand, product and people's names and figures exactly as the brief does, and apply the user's caption fix list.
- **WORD-08** No em dashes or en dashes in captions or copy, and one spelling system per video.
- **WORD-09** Statement text carries no emoji or icon after it, even when the brief's line has one.
- **WORD-10** Caption text comes from each kept region transcribed on its own (punctuated, with no merged retakes), and section titles read aloud are captioned in the script's spelling.
- **WORD-11** When the brief gives no title wording or template, ask for both before editing: titles cause the most change requests.

## Openings and endings

- **END-01** No silent open: the voice starts on frame 1, even in a cinematic concept.
- **END-02** The hook lands in the first 1 to 2 s: a visual change plus the spoken or written point.
- **END-03** No abrupt endings: end talking videos on about 1 s of hold with a music fade, never on the last syllable.
- **END-04** Never end on a performer breaking character or glancing at the crew: check the last 3 s at 4 to 5 fps on a face crop and cut before it.
- **END-05** Every video keeps its call to action or follow line. The ending is a soft call to action: a comment prompt, a highlighted question, the brand line, a website screenshot or a branded end card. When the user's notes want no end card, there is none.
- **END-06** Skit and game reels end on the reaction or a line that invites comments, and cut on the laugh so they loop.

## Formats

- **FMT-01** Game formats start on the first item with no intro card and end right after the last. The deciding move and its result stay in one uncut piece, and the cause of every game event is shown.
- **FMT-02** A podcast cut-down opens on a claim, question or number in its first 8 to 12 words, ends on a payoff, and never joins two answers into one claim.
- **FMT-03** Product and music-only pieces cut on a grid from the track (skincare 0.8, 1.6 or 2.0 s; perfume 1.1 to 1.5 s): pick the track, mark the beats, then assign the shots, bursts first and holds after.
- **FMT-04** Casual talking videos are cut least: 10 to 25% shorter, at most one jump cut per 5 to 10 s, no sound effects, no B-roll, no word-pop captions.
- **FMT-05** Typical lengths: a talking head runs 25 to 50 s (about 37 s is typical), a short product piece 6 to 30 s.
- **FMT-06** Stop-motion "items appear" pieces get a cute pop on every item.

## Brand and assets

- **BRAND-01** Every edit is the look, plus the user's notes for this brand or client, plus the brief's reference video. The user's notes and corrections beat the reference, which beats the look's defaults and this file.
- **BRAND-02** Never mix one brand's style into another's, and never reuse one client's footage, name or identity in another client's edit.
- **BRAND-03** Use the brand's exact hex colours and fonts. Ask for a missing font instead of silently substituting, and flag any stand-in.
- **BRAND-04** Use real logos (official files) and real products, never drawn placeholders or AI stand-ins.
- **BRAND-05** Never show a brand's competitor.
- **BRAND-06** Use only licensed assets: the brand's own files, a library you have the rights to, downloads the user approved. No generated media in brand work unless the user asks for it, and never generated people in place of real ones.
- **BRAND-07** Premium and luxury: one static framing, small letter-spaced type with no boxes or pills and away from the face, no countdown timer, no logo watermark (the logo on the end card only). See the `luxury` look.
- **BRAND-08** Beauty edits pass six checks before delivery: no abrupt ending, the product in focus, every product shown applied, the statement text in the brand's style, a warm grade, upbeat music that fits the audience. See the `beauty` look.
- **BRAND-09** With no brand kit, use your best judgement and say so in the decision summary.

## Delivery

- **DEL-01** Brand deliveries: H.264 MP4 at 1080x1920 and 30 fps (60 only when effects need it); 4K only when asked. Own content: the project's render quality.
- **DEL-02** Trending audio only when the rights allow it, noted in the decision summary. If licensing blocks what the brief needs, ask at the start; never deliver a substitute and flag it afterwards.
- **DEL-03** Paid posts carry the platform's ad disclosure (for example #AD at the top left) for the whole video, and no unlicensed film or TV clips go in.
- **DEL-04** No invented timestamps, scores, timers, testimonials or scarcity, and places and products are shown as they are.

## QA

- **QA-01** Mark every check Passed, Failed or Not verified, never Passed unchecked. A Fail on cuts, captions, facts, face coverage, audio or export blocks the hand-off. Never call an edit done without looking at the render.
- **QA-02** At every cut, check that the out-point does not end inside sound, the in-point does not start inside it, and no next word leaks in. Listen to every tight end at a sentence end.
- **QA-03** Scan the high band (above about 5 kHz) for 0.3 s after every clip end: more than 12 dB over the floor is a cut hiss, so extend the clip to silence.
- **QA-04** Re-transcribe the render and compare it with the captions: no word captioned twice, none left uncaptioned, no caption leaving before its word is said, captions matching the framing. Read every missing, extra or mismatched word against the audio, and confirm doubles with a 3 to 5 s window.
- **QA-05** Kept speech with no caption is a repeated line until proven otherwise: listen to every such stretch.
- **QA-06** Scripted videos: compare the render's transcript with the script. No line repeats, and every changed wording or number is flagged.
- **QA-07** Re-transcribe the final export against the captions and the script: it catches clipped last words.
- **QA-08** Look at the last 1 s of the render at 8 fps: the last line is captioned, and no caption bleeds onto the end card.
- **QA-09** Judge rhythm from playback of the render, never from stills alone.
- **QA-10** Review every shot as a dense strip (about 6 frames across it, or one every 0.2 s), never as first, middle and last stills.
- **QA-11** Every face shot passes an eye-contact check over all its frames: looking at the lens within about 9 degrees horizontally and 7 degrees vertically, blink score under 0.35, confirmed by eye on 300 px face crops. Gaze estimated from face landmarks alone is not reliable enough.
- **QA-12** Measure shake on the render's background: a locked style allows about 0.9 px typical and 2.0 px worst jitter, with sway failing above 30 px/s; a hand-held style allows 2.5 and 4.0 px.
- **QA-13** Measure focus before a clip becomes a hero shot or an ending: the variance of the Laplacian on the eye band fails below 0.45x the video's other face shots, or below 60. Check products at 100% by eye, and reject soft clips.
- **QA-14** Look for crew hands and arms on the review sheet: no tool detects them.
- **QA-15** Check face and hair overlap on every final and every framing, and sweep at 2 fps for overlaps and for text past the frame edge.
- **QA-16** No black frames, flash frames, gaps or offline media; no flashes faster than 3 per second for more than 1 s. Check every graphic's fades, not only its solid frames.
- **QA-17** At most 3 fix rounds on one problem; then stop and tell the user exactly what is wrong and where.
- **QA-18** Accuracy: no cut changes the meaning or joins two answers into a claim the speaker did not make, and every message the brief requires is in.

## Working with notes

- **NOTE-01** Start in one message: check the tools, read the user's notes and the look, then ask ONE question for whatever is still missing.
- **NOTE-02** Read the brief fully, script and comments both. Match footage by its script, not by page numbers or concept labels.
- **NOTE-03** Play every reference video across its whole length and copy its format before planning; odd shooting choices (landscape, people reaching out of frame) are clues to it.
- **NOTE-04** Write down the must-includes (call to action, names, claims, logo, disclosure) and the must-avoids before planning, and say what the reference is for.
- **NOTE-05** Pick ONE edit type and treat its numbers as defaults, not quotas; a mixed brief takes the main type plus named techniques from a second.
- **NOTE-06** Write the beat map (hook, body, payoff or call to action, with times) and mark the visual chances before cutting. Map the face position from frames first.
- **NOTE-07** Transcribe every clip with the strongest model you have, in the spoken language, and read all of it before cutting. A garbage transcript means listen harder, not "no speech".
- **NOTE-08** When the user supplies approved or earlier edits, measure them first (cuts, shot lengths, loudness, text boxes) and write the spec down before cutting.
- **NOTE-09** A re-edit is not a rebuild: study every reference edit shot by shot and every brief note, then re-pick each shot with measured checks before building.
- **NOTE-10** With each draft, write the decision summary (each significant choice as what, where, why and which rule) and the checks that ran, with what they flagged, in `working/review/qa.md`.
- **NOTE-11** Never skip or guess a note: match every note to its frame, ask about any unclear one, fix the clear ones, and list each as done or asked.
- **NOTE-12** Touch only what the note names, check what depends on the fix, verify by playing a stretch around the mark, then run the checks on the whole draft. Offer 2 to 3 strong options, never many.
- **NOTE-13** When a note can be read two ways, apply the literal reading relative to the last version the user watched; still unclear, ask.
- **NOTE-14** When the user changes the edit themselves (in the code or in their editor), their version becomes the master: compare against it before any rebuild.
- **NOTE-15** External route: number drafts per round of notes (D1, D2); your own fixes inside a round keep the same number.
- **NOTE-16** When the user says "always" or "never", write that sentence as a rule in `HOME/rules.md` (or in the client's notes) in the same turn, in their words, with the date and the video. A one-off note stays with its project.
- **NOTE-17** Never change raw footage or source files, and never send or post anything without the user's say-so.

## Choices that depend on the look

These have no single right answer. Each look sets its own; ask once per brand when it matters and record the answer in
the user's notes.

1. **Punch scale on tripod talking heads.** 1.10 keeps 1080p footage sharp and reads calm; 1.15 to 1.25 reads punchier
   and wants 4K or very sharp footage. `core` uses 1.15. Hand-held footage gets no zoom at all.
2. **Dissolves and sound effects in premium edits.** Short soft dissolves (about 6 frames) at real cuts and no tick or
   pop sounds read as elegant; some brands want hard cuts only, with a subtle sound on each graphic.
3. **Italic emphasis words.** Some styles set the stressed word in serif italics; others never use italics. Follow the
   user's taste; neither is the default.
