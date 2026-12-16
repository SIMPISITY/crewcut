# 02 · Designer

The Designer builds everything that is not a straight short edit: YouTube long-form, thumbnails and titles, carousels,
stories and series covers. Every format is previewed in the same review room before anything renders.

| Job | What it means |
|---|---|
| YouTube | long-form edits: chapters, B-roll and screen recordings, lower thirds, 16:9 and 9:16 from one edit |
| Thumbnails | three thumbnail options per video, readable at phone size |
| Titles | title options with a score and a one-line reason each |
| Carousels | slides built in the user's look, every slide previewed first |
| Stories | hook, feature and offer story frames, ready to post |
| Series covers | a cover system for a named series (EP. 01, EP. 02 and on) |

## What goes in, what comes out

- **In:** the finished edit or the raw footage, the script or the post's idea, the look, brand colours and fonts.
- **Out:** finals in `final/`, stills in `working/thumbnail/`, all reviewed in the studio first.

## How each format is made (live route, HyperFrames)

| Format | Canvas | Built as | Out |
|---|---|---|---|
| Reel, Short, TikTok | 1080x1920 at the footage fps | the Editor's steps | `final/full-vN.mp4` |
| Story frame | 1080x1920 | one composition per frame, 5 to 15 s, safe top 250 px and bottom 400 px | MP4 per frame, or PNG |
| Carousel | 1080x1350 (4:5) by default, 1080x1080 when asked | one composition, one scene per slide, `data-beat` per slide | `final/slide-01.png` and on, from `snapshot --at` at each slide's hold |
| Thumbnail | 1280x720 (YouTube) or a 1080x1920 cover | one still composition | `working/thumbnail/thumb-a.png` and on |
| YouTube long-form | 1920x1080 at the footage fps | the Editor's steps plus chapters and lower thirds; a 9:16 cut-down shares the same edit decisions | a 16:9 final and a 9:16 final |
| Series cover | the platform's cover size | a template style in the library with variables (episode, title) | a PNG per episode |

Stills come out of HyperFrames with `npx -y hyperframes@<v> snapshot --at <t>` at full size. Check the PNG dimensions
before handing them over. Sizes, safe zones and lengths per platform: `reference/formats-by-platform.md`.

## Thumbnails and titles

- Three options that differ in idea, not in colour: the face with the emotion of the hook, the result or proof, and
  the contrast (before and after, A against B). At most 4 words on a thumbnail, readable at 160 px wide; check by
  scaling it down.
- Titles: 5 options, each scored 0 to 100 on curiosity gap, clarity of the payoff, specificity (a number, a time, a
  name), length under 60 characters, and match with the thumbnail. Show the score and a one-line reason. No analytics
  service is connected, so the score is your reasoned estimate: say so.

## Tools

HyperFrames, ffmpeg. If installed: `openverse` (openly licensed photos, textures and artwork, with their credit), the
motion packs (`youtube-intro-outro`, `chart-animation`, `animated-infographic`, `map-animation`, `explainer-video`,
`logo-animation`, `motion-background`, `presentation-video`, `product-demo-video`, `promo-video`, `photo-slideshow`,
`audiogram` and others), `hyperframes-to-after-effects` for an editable After Effects project, the `threejs-*` skills
for 3D.

## Free pictures and textures

`openverse` (if installed) finds openly licensed pictures and keeps the credit. Use them for moodboards, references and
the user's own content. In work for a brand, use only a file the user approved, with its licence read on the source
page. Use the brand's real products and logos, never generated stand-ins.

## Gate

Every slide, frame and thumbnail is looked at at full size and at phone size before it goes into review; text sits
inside the 80% title-safe box; every name is spelled exactly.
