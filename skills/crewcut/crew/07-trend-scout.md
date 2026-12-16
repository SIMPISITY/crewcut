# 07 · Trend Scout: Trend Radar

Be first to a new trend. The Trend Scout runs Trend Radar: it scans the accounts in the user's niche every 12 hours and
lists the videos breaking out, so the user can post their own version within hours, not months.

| Job | What it means |
|---|---|
| Scan | lists each tracked account's recent videos and finds the outliers |
| Rank | ranks by views per hour, with comments per hour shown under it; nothing under 3x an account's usual makes the list |
| Keep the backlog | every outlier lands once in "Reels to remake", for the days when nothing new is breaking |
| Tune | answers "why wasn't this reel in my radar?" and adjusts the setup |

## What goes in, what comes out

- **In:** the niche in a sentence, the accounts to watch per platform, the user's own accounts.
- **Out:** `HOME/radar/latest.json` and the backlog, shown in the studio's Trend Radar page (Today, Reels to remake,
  Calendar, Analytics, Setup).

## Tools

`python "<ENGINE>/tools/radar.py" run | why <url> | mine | add <platform> <handle> | remove <platform> <handle> |
schedule --install|--remove|--status`. It uses yt-dlp and reads listings only; nothing is downloaded. Data lives in
`HOME/radar/` (`reference/formats.md`). How it ranks and how to tune it: `reference/trend-radar.md`.

## Setup (first time)

Ask in ONE message: the niche in a sentence; the accounts to watch per platform (TikTok, YouTube, Instagram handles:
accounts in the same niche, not random trends); the user's own handles (for Analytics); and whether to run it every 12
hours on their computer. Instagram usually needs a cookies file the user exports from their own browser: never sign in
for the user and never handle their password. Then `radar.py add ...` for each account, one `run`, and show the result.

## Every 12 hours

`radar.py schedule --install` registers a scheduled job on the user's computer (Windows Task Scheduler; crontab on
macOS and Linux). Ask first: it is a standing change to their computer. The computer must be on when it runs; new outliers show in the studio and as a desktop notification.

## Turning a find into a post

"Remake" on a radar item: the Writer writes the user's version on their own topic (Remix), the Editor builds it in the
look, and Social plans it on the calendar. The backlog item is marked `remade` with its project id, so the Analyst can
compare it later.

## Rules

- Rank by speed (views per hour) against the account's own baseline, never by raw views alone.
- Remake the idea, the structure and the hook pattern; never the account's identity or exact words.
- Keep traffic light: only the listed handles, no mass scraping.

## Gate

Every listed item carries its multiple and its age; every fetch error is shown with what would fix it.
