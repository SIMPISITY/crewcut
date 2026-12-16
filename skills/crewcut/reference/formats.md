# CrewCut data formats (the contract)

Everything CrewCut knows lives in plain files. The studio, the tools and Claude all read and write these shapes, so
keep them exact. Times are seconds (float). Dates are ISO 8601 in your computer's local time, with its offset. British
spelling in all text.

## Two folders

| Folder | What | Who changes it |
|---|---|---|
| ENGINE (the skill folder, for example `~/.claude/skills/crewcut/`) | the skill, crew files, references, starter kit, studio code, tools, `VERSION`, `HF_VERSION`, `CHANGELOG.md` | engine updates only |
| HOME `~/CrewCut/` (the environment variable `CREWCUT_HOME` moves it) | your config, rules, taste, voice, library, looks, scripts, research, radar, queue, change log, inbox, projects | you and Claude (an engine update never touches it) |

`tools/crew.py setup` creates HOME and seeds it from `starter-kit/` (`home/*.md` and `looks/`), copying and never
overwriting a file that exists.

```
CrewCut/
├─ config.json            settings (below)
├─ rules.md               your own editing rules: they ALWAYS win over the starter rules
├─ taste.md               your taste, learned from your notes (The Wrap adds lines here)
├─ voice.md               how you write: captions, hooks, scripts
├─ clients/<name>.md      optional: your notes for one client or brand (a plain file you keep; no tool needs it)
├─ changelog.jsonl        what was learned or changed, one JSON object per line
├─ inbox/                 events from the studio for Claude (notes submitted, approved, render done)
├─ library/styles/<id>/   style.json + block.html + demo.mp4 + thumb.jpg (+ camera.js for camera moves)
├─ looks/<id>/            look.json
├─ scripts/<slug>.md      scripts with frontmatter
├─ research/<slug>/       Style Lens study folders (and archive-<name>/ indexes from the Archivist)
├─ radar/                 config.json, latest.json, runs/, backlog.json, calendar.json, mine.json
├─ queue/                 Overnight Queue jobs (<id>.json) and reports
└─ AI Edited Content/<Project>/   (the projects folder: projects_root in config.json)
   ├─ raw/                camera · mic · screen (copies; your original files are never moved or changed)
   ├─ final/              full-v1.mp4 · full-v2.mp4 · hook-B-v1.mp4
   ├─ working/edit/       the edit: a HyperFrames project (live route)
   ├─ working/hooks/<ID>/ hook variations (live route)
   ├─ working/review/     notes.json, messages.jsonl, qa.md, snaps/, inbox/, D1.mp4 (external route drafts)
   ├─ working/renders/    review renders, sound pass sheets and render logs
   ├─ working/sound/      voice, music, sfx stems
   ├─ working/thumbnail/  thumbnail and cover
   └─ project.json
```

## config.json

```json
{
  "engine_version": "1.0.0",
  "projects_root": "<HOME>/AI Edited Content",
  "studio_port": 4777,
  "route": "live",
  "render_quality": "2k",
  "fps": 30,
  "update_check": "daily-ask",
  "last_update_check": null
}
```

`route` is the route a new project gets: `live` (HyperFrames code with the live preview room and one render) or
`external` (cut in your own editing app, such as CapCut, Premiere, DaVinci Resolve or Final Cut, and reviewed in the
same room as an exported draft). `--route` on `crew.py new` overrides it per project. An older object form
(`{ "own": "live" }`) is read as its `own` value. `studio_port` is overridden by the `CREWCUT_PORT` environment
variable and by `crew.py open --port`. Render quality: `draft` | `1080p` | `2k` | `4k`.

## project.json

```json
{
  "id": "ep-07-morning-routine",
  "title": "EP. 07 Morning routine",
  "format": "reel",
  "route": "live",
  "look": "core",
  "status": "in_review",
  "round": 1,
  "width": 1080, "height": 1920, "fps": 30, "duration": 72.1,
  "edit": { "kind": "hyperframes", "dir": "working/edit" },
  "hooks": [
    { "id": "A", "label": "original", "dir": "working/edit", "status": "approved" },
    { "id": "B", "label": "new effect", "dir": "working/hooks/B", "status": "in_review" }
  ],
  "finals": [ { "file": "final/full-v1.mp4", "quality": "2k", "at": "2026-12-16T18:02:00+00:00", "duration": 72.1, "bytes": 51234567 } ],
  "created": "2026-12-16T10:00:00+00:00",
  "updated": "2026-12-16T12:00:00+00:00"
}
```

- `format`: `reel` | `story` | `carousel` | `youtube` | `short` | `vlog` | `thumbnail` | `vsl` | `podcast-clip`.
- `status`: `draft` (being built) -> `in_review` -> `approved` -> `rendering` -> `final`. Notes after `final` reopen it
  as `in_review` with `round + 1`.
- `edit.kind`: `hyperframes` (`dir` holds `index.html`) or `video` (`file` is the draft to review, for example
  `working/review/D1.mp4`).
- `look`: the id of a folder in `HOME/looks` or `starter-kit/looks`. An unknown id is kept, with a note.
- The folder name is the project title made file-safe (`EP. 07 Morning routine`); `id` is its slug.

## working/review/notes.json

```json
{
  "project": "ep-07-morning-routine",
  "notes": [
    {
      "id": "n_20261216T101500_a1b2",
      "round": 1,
      "hook": "A",
      "status": "draft",
      "t": 12.433,
      "frame": 373,
      "tag": false,
      "shapes": [
        { "type": "circle", "points": [[0.42, 0.31], [0.58, 0.44]], "color": "#ff5a36" },
        { "type": "arrow",  "points": [[0.20, 0.80], [0.40, 0.62]], "color": "#ff5a36" },
        { "type": "pen",    "points": [[0.1, 0.1], [0.12, 0.11], [0.15, 0.13]], "color": "#ff5a36" }
      ],
      "text": "make this word land on the beat",
      "created": "2026-12-16T10:15:00+00:00",
      "submittedAt": null,
      "updatedAt": null,
      "approvedAt": null,
      "reply": null,
      "snapshot": null
    }
  ]
}
```

- Points are fractions of the frame (0 to 1, origin top-left). `circle` and `box` use two points (corners of the
  bounding box); `arrow` uses tail then head; `pen` is a polyline. `tag: true` means the note is about the whole frame
  (no shapes). The key `color` is spelled the CSS way.
- `status` and its outline colour in the studio: `draft` orange `#f08a24` (yours, not sent) -> `submitted` purple
  `#8b5cf6` (waiting on Claude) -> `updated` blue `#3b82f6` (Claude changed it; waiting on you) -> `approved` green
  `#16a34a`.
- `reply` is Claude's one-line answer saying what changed. `snapshot` is the composite PNG path when one exists
  (`working/review/snaps/<id>.png`); the studio also saves the bare drawing as `snaps/<id>-overlay.png` (transparent,
  frame-sized) so Claude can lay it over a HyperFrames snapshot.

## Events: HOME/inbox/ and the project review inbox

The studio tells Claude something happened by writing a file. While any project is in review, Claude runs
`crew.py wait` in the background: it returns the moment a new event lands in `HOME/inbox/`.

`HOME/inbox/<yyyymmddThhmmss>-<project>-<kind>.json`:

```json
{ "at": "2026-12-16T10:20:00+00:00", "project": "ep-07-morning-routine", "kind": "notes", "round": 1, "count": 3,
  "batch": "working/review/inbox/20261216T102000.json" }
```

`kind`: `notes` (Submit all) | `approved` (Approve) | `render-done` | `render-failed` | `hooks-approved` |
`message` (typed in the review room's Claude panel; the `text` field holds it) | `radar-question` | `cleanup-done`.
`crew.py done <event>` moves a handled event to `HOME/inbox/done/`.

The batch file (`working/review/inbox/<ts>.json`) holds the submitted notes exactly as in `notes.json`. After fixing
them, Claude sets each note's `status` to `updated` with a `reply` (`crew.py reply`), appends a message
(`crew.py say`), and moves the batch to `working/review/inbox/done/` (`crew.py batch-done`).

## working/review/messages.jsonl

One line per message shown in the review room's Claude panel:

```json
{"at":"2026-12-16T10:21:30+00:00","from":"claude","text":"Your edit is ready in the preview. Leave your notes and press Submit all."}
{"at":"2026-12-16T10:24:02+00:00","from":"you","text":"Submitted 3 notes (round 1)."}
```

## working/review/qa.md

Plain Markdown that Claude writes, one section per round: the decision summary (each significant choice made without
asking, as what, where, why and which rule) and every QA check as Passed, Failed or Not verified. The Wrap reads it.

## Styles: library/styles/<id>/style.json

```json
{
  "id": "punch-in-hook",
  "name": "Punch in on the hook",
  "kind": "camera",
  "description": "A fast 8-12% push on the first word of the hook, framed on the face.",
  "fires": "First word of the hook; never twice in a row.",
  "params": { "scale": 1.12, "duration": 0.12, "ease": "power3.out" },
  "files": { "block": "block.html", "demo": "demo.mp4", "thumb": "thumb.jpg" },
  "source": "starter",
  "added": "2026-12-16",
  "version": 1
}
```

`kind`: `camera` | `transition` | `visual` | `text` | `caption` | `sound` | `background` | `template`.
`source`: `starter` | `style-lens:<research slug>` | `you` | `team`. A style without a demo shows "no demo yet".
Starter styles also carry `use` (how to mount it in an edit) and `demo` (how `tools/style_demo.py` renders its demo).

## Looks: looks/<id>/look.json

A look is a whole edit style: its styles plus the rules for when each one fires.

```json
{
  "id": "core",
  "name": "Core",
  "colour": "#2f5bd3",
  "description": "One person talking to camera: voice on frame 1, one-word captions, punch in and out with a reason.",
  "for": "own",
  "styles": ["punch-in-hook", "punch-out-reset", "subtle-push", "face-follow", "word-captions"],
  "rules": [
    { "style": "punch-in-hook", "when": "the first word of the hook" },
    { "style": "punch-out-reset", "when": "a new idea starts after a punch-in" }
  ],
  "captions": { "font": "Montserrat ExtraBold", "case": "upper", "words": 1, "colour": "#ffffff", "y": 0.57, "size": 0.035 },
  "cuts": { "gap": 0.07, "keep_reaction": 1.0 },
  "sound": { "voice_lufs": -21, "music_db_under_voice": -24, "sfx_db_under_voice": -12 },
  "camera": { "punch_scale": 1.12, "max_changes_per_10s": 3 },
  "notes": "Free text: anything else that makes this look.",
  "updated": "2026-12-16"
}
```

- `id` equals the folder name. Code lists whatever folders exist; no look id is hard-coded.
- `for`: `own` (your channels), an audience (`"beauty brands"`), or a client's name (that client's notes still win).
- `captions.y` is the centre of the caption as a fraction of the frame height; `size` is the cap height as a fraction
  of the frame height. `cuts.gap` is the air kept after a sentence, in seconds; `keep_reaction` is how long a silent
  reaction beat may stay. `sound` levels are in LUFS (voice) and dB relative to the voice.

## Scripts: scripts/<slug>.md

```markdown
---
title: I let Claude edit my videos for 7 days
status: draft            # idea | draft | approved | shot | edited | posted
format: reel
project: null            # project id once it is edited
hook: "I let Claude edit my videos for 7 days. Here's what happened."
updated: 2026-12-16
---
The script, line by line.
```

## Radar: radar/

`radar/config.json`

```json
{
  "niche": "home workouts for busy parents",
  "handles": { "tiktok": ["@someone"], "youtube": ["@channel"], "instagram": ["someone"] },
  "mine": { "tiktok": null, "youtube": null, "instagram": null },
  "min_outlier": 3.0,
  "lookback_days": 7,
  "per_handle": 30,
  "every_hours": 12,
  "cookies_file": null,
  "notify": { "toast": true, "discord_webhook": null }
}
```

`notify.toast` shows a desktop notification when a run finds new outliers; `notify.discord_webhook` is optional (your
own webhook URL, `null` by default) and receives a short summary.

`radar/latest.json` (and the same shape in `radar/runs/<ts>.json`)

```json
{
  "run_at": "2026-12-16T06:00:00+00:00",
  "took_s": 41.2,
  "errors": [ { "platform": "instagram", "handle": "x", "error": "login required" } ],
  "items": [
    {
      "id": "tiktok:7300000000000000000",
      "platform": "tiktok", "handle": "@someone", "url": "https://...", "title": "Adapt or die...",
      "thumb": "https://...", "posted_at": "2026-12-15T20:00:00+00:00", "age_h": 10.0,
      "views": 1200000, "comments": 5400, "likes": 90000,
      "views_per_h": 120000, "comments_per_h": 540,
      "median_views": 5900, "outlier": 204.0
    }
  ]
}
```

Only items with `outlier >= min_outlier` and `age_h <= lookback_days * 24` are listed, sorted by `views_per_h`.

`radar/backlog.json`: `{ "items": [ { ...item, "status": "new|planned|remaking|remade|skipped", "planned_for": "2026-12-17", "remake_project": null, "added": "..." } ] }`
(every outlier ever seen lands here once, by `id`).

`radar/calendar.json`: `{ "plan": [ { "date": "2026-12-17", "item": "<backlog id>", "slot": "18:30", "status": "planned|posted" } ] }`.

`radar/mine.json` (written by `radar.py mine`), so Analytics can show which remakes beat your usual:

```json
{ "updated": "2026-12-16T10:00:00+00:00", "handles": { "tiktok": "@me" },
  "median_views": { "tiktok:@me": 5700 }, "errors": [],
  "posts": [ { "id": "tiktok:771...", "platform": "tiktok", "handle": "@me", "url": "https://...", "title": "...",
               "posted_at": "2026-12-10T23:10:17+00:00", "views": 7401, "comments": 33, "x": 1.29, "remake": false } ] }
```

`x` = views / your median on that platform; `remake` is true when the post matches a backlog item marked `remade`.

## Change log: changelog.jsonl

```json
{"at":"2026-12-16T18:10:00+00:00","kind":"learned","project":"ep-07-morning-routine","summary":"4 lessons saved to taste and rules","items":[{"what":"Gap between sentences","before":"0.08 s","now":"0.06 s","why":"you trimmed every gap in round 1"}]}
```

`kind`: `learned` | `style-added` | `look-changed` | `rule-added` | `engine-update` | `cleanup` | `radar-tuned`.

## Overnight Queue: queue/<id>.json

```json
{ "id": "q_20261216_01", "title": "Gut health myth", "raw": ["/path/to/cam.mp4"], "format": "reel",
  "look": "core", "script": "scripts/gut-health-myth.md", "notes": "punchy, under 60 s",
  "status": "queued", "project": null, "added": "2026-12-16T21:00:00+00:00", "error": null }
```

`status`: `queued` -> `editing` -> `in_review` (done: waiting for your notes) | `failed`.
