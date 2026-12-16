<p align="center">
  <a href="media/crewcut-film.mp4"><img src="media/crewcut-preview.gif" alt="CrewCut in 75 seconds: raw footage in, your style out" width="100%"></a>
</p>

<h1 align="center">CrewCut</h1>

<p align="center">
  <b>Your AI content crew, inside Claude Code.</b><br>
  Raw footage in. Your style out. Review it live, render it once, and every video teaches the next one.
</p>

<p align="center">
  <a href="#install-in-one-paste">Install</a> ·
  <a href="#what-you-can-say">What you can say</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#the-crew">The crew</a> ·
  <a href="#features">Features</a> ·
  <a href="SECURITY.md">Privacy</a>
</p>

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-tested-2f5bd3">
  <img alt="macOS and Linux" src="https://img.shields.io/badge/macOS%20%7C%20Linux-beta-555">
  <img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-111">
  <img alt="Runs locally" src="https://img.shields.io/badge/runs-100%25%20local-0a7">
</p>

---

CrewCut turns Claude Code into the **creative director of an 11-role content crew**. Give it raw footage and it edits in
your look. It opens a **review room** in your browser where you draw notes right on the frame. It fixes every note,
replies to each one, and **renders once** when you approve. When the video is done it runs **The Wrap**: what it learned
from your notes becomes your taste and rules (only when you say yes), so the next edit starts closer to what you want.

Everything runs on your computer. No account, no API keys, no uploads.

<p align="center"><a href="media/crewcut-film.mp4"><b>▶ Watch the 75-second film</b></a></p>

## Install in one paste

Open **Claude Code** (the Code tab in the Claude desktop app, or `claude` in a terminal) and paste:

```text
Install CrewCut from https://github.com/SIMPISITY/crewcut: clone it, read SETUP.md, and follow it.
```

Claude clones the repo, tells you what it will install, asks two quick questions and runs the installer for your system.
Then start a new session and say **"open the studio"**.

<details>
<summary><b>Install it yourself instead</b></summary>

```bash
git clone https://github.com/SIMPISITY/crewcut.git
cd crewcut
```

| System | Run |
|---|---|
| Windows | double-click `INSTALL.cmd` |
| macOS, Linux (beta) | `bash install.sh` |

Options (add them to either): `--skills core` (13 tool skills instead of about 80), `--skills none`, `--with-earshot`
(the "ears" that listen to every draft, about 3 GB), `--no-claude-md`, `--check`, `--uninstall`.

The installer adds Git, Python, Node.js and FFmpeg if they are missing (winget on Windows, Homebrew on macOS, your
package manager on Linux). It sets up CrewCut's own Python in `~/CrewCut/.venv`, so system Python is never touched. It
backs up anything it replaces to `~/.claude/backups/crewcut/`. Run it again any time to update.

</details>

## What you can say

| You say | CrewCut does |
|---|---|
| "Edit this" + your footage | cuts it in your default look and opens it in the review room |
| "Use Core" / "punch in on the hook" | applies a whole look, or one style, by name |
| "Study this edit" + a link | **Style Lens**: breaks a reference down frame by frame and adds its moves to your library |
| "Make me three new hooks for this video" | hook variations ready to test |
| "Turn this reel into my version" | **Remix**: same structure, your voice, your look |
| "What's breaking out in my niche?" | **Trend Radar**: outliers by views per hour against each account's normal |
| "Edit these overnight" | **Overnight Queue**: every video taken to review-ready while you sleep |
| "Three thumbnails and titles for this" | the Designer's options, side by side |
| "Find B-roll for this script" | the Archivist searches your own footage, line by line |
| "Make this my look" | locks the current edit's style in as a named look |
| "What did you learn?" | **The Wrap** for the last finished video |
| "Free up space" | a dry run first, then Clean up, Delete raw or Final only (to the Recycle Bin or Trash) |

## How it works

```text
  raw footage ─▶ the crew edits in your look ─▶ review room ─▶ approve ─▶ render once ─▶ The Wrap
                                                    ▲    │                                     │
                                       Claude fixes │    │ you draw notes on frames            │
                                       every note   └────┘                                     │
                                                                                               ▼
                                                          your taste and rules get better every video
```

1. **Brief.** You say what you want, in plain words. Claude picks the crew roles, says the plan in one line, and starts.
2. **Edit.** On the `live` route the edit is code ([HyperFrames](https://github.com/heygen-com/hyperframes)) that plays
   instantly in the studio. On the `external` route you cut in CapCut, Premiere, Resolve or Final Cut, export a draft, and
   review it here the same way.
3. **Review room.** Scrub to any frame, draw a circle or an arrow, type a note, press **Submit all**. Claude is woken the
   moment notes arrive, fixes each one at its exact frame, replies, and the preview reloads by itself.
4. **Render once.** Nothing renders until you press Approve. Then one render, checked (duration, frames, loudness) before
   anyone calls it done.
5. **The Wrap.** Claude lists what it learned, with real numbers ("gap between sentences 0.08 s to 0.06 s, you trimmed
   every gap in round 1") and asks once: save these to your taste and rules? Your notes always win over the starter kit.

## The crew

Claude is the creative director. The crew lives inside it: each role has its inputs, its outputs, its tools and a gate
the work must pass.

| Role | Does |
|---|---|
| **Editor** | raw footage to a finished edit: cuts, camera, graphics, sound, colour, captions |
| **Designer** | YouTube long-form, thumbnails, titles, carousels, stories, series covers |
| **Archivist** | indexes your footage (read only), finds B-roll per script line, cuts vlogs |
| **Social** | captions in your voice, hook variations, the posting plan (it never posts) |
| **Producer** | the Overnight Queue, in the chat or on a schedule |
| **Researcher** | Style Lens: studies a reference and rebuilds it as styles with demos |
| **Trend Scout** | Trend Radar: outliers in your niche, the remake backlog |
| **Writer** | hooks, scripts, Remix, words on screen |
| **Analyst** | your numbers against your own median, the weekly plan, hook tests |
| **Brand** | looks, the style library, fonts, colours, voice and taste |
| **QA** | checks before review, before render and after render: sync, faces, captions, safe zones, loudness, frames |

## Features

**CrewCut Studio.** A local web app on `http://127.0.0.1:4777`: Library, Looks, Scripts, Projects, Review, Trend Radar,
Change log, Storage, Settings. It opens beside the chat and updates live.

**Looks and styles.** A *style* is one move (a punch-in on the hook, word captions, a whip transition, a proof card) with
its code, its settings, a rendered demo and a rule for when it fires. A *look* is a whole edit made of styles. CrewCut
ships 6 starter looks (**Core**, **Beauty**, **Luxury**, **Arcade**, **Expert**, **Playful**) and 14 styles, and every
reference you study adds more.

**Starter rules with real numbers.** Cut gaps, caption heights, safe zones per platform, punch scales, loudness targets,
colour, endings and QA, written as rules you can read and change. Your own `rules.md`, `taste.md` and `voice.md` sit on
top and always win.

**The sound pass.** With earshot installed, every draft is listened to before you see it: loudness, holes, quiet openings
and endings.

**Storage you control.** Every project keeps raw, working and final files together and reopens exactly as approved.
Three clean-up levels, always a dry run first, always to the Recycle Bin or Trash.

**About 80 tool skills, from their own authors.** HyperFrames (captions, graphics, kinetic type, rendering), FFmpeg,
earshot and real-sound, YouTube downloads, three.js, and motion packs for explainers, ads, data, maps, lower thirds and
more. The installer fetches each one from its original repository at a reviewed commit. See [CREDITS.md](CREDITS.md).

## Requirements

- [Claude Code](https://claude.com/claude-code) (the desktop app's Code tab or the CLI) with a Claude plan that includes it
- Windows 10 or 11 (tested), macOS 13+ or Linux (beta)
- Python 3.10+, Node.js 22+, Git, FFmpeg (the installer adds them)
- About 3 GB of disk for the tools, plus room for your footage. A GPU is optional (faster transcription).

## Honest limits

- CrewCut does not post to Instagram, TikTok or YouTube, and never sends anything without your yes.
- Trend Radar runs on your computer on a schedule, so the computer has to be on. Instagram needs a cookies file.
- Title and thumbnail scores are Claude's reasoned estimates, and it says so.
- macOS and Linux are in beta: the installer and the studio are covered by CI on all three systems, but real-world
  reports are welcome.

## Privacy

Your footage and projects stay in `~/CrewCut`. The studio only listens on your own computer. The network is used to
install, to fetch what you ask for (a reference video, a trend scan, a free photo), and for nothing else. HyperFrames'
telemetry is switched off. Details: [SECURITY.md](SECURITY.md).

## Update or remove

```bash
git -C ~/crewcut pull && python ~/crewcut/install.py   # update (your work is never overwritten)
python ~/crewcut/install.py --uninstall                # remove (~/CrewCut stays until you delete it)
```

## Licence

[MIT](LICENSE). Tool skills keep their own licences ([CREDITS.md](CREDITS.md)).
