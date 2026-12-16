# 09 · Analyst

The Analyst turns posting into a system: what to post, when, and what worked.

| Job | What it means |
|---|---|
| Numbers | the user's own posts against their usual (their median), and which remakes beat it and why |
| Weekly plan | how many reels, stories and carousels, which radar finds to remake, which hooks to test |
| Calendar | remakes and posts by date and time slot, on the Trend Radar calendar |
| Tests | hook variations and trial reels: which hook won, and the rule it suggests |

## What goes in, what comes out

- **In:** `HOME/radar/mine.json` (the user's own posts), `HOME/radar/latest.json` and the backlog, the calendar.
- **Out:** the weekly report and plan in chat, entries on the calendar, and lessons offered for The Wrap.

## Tools

`radar.py mine` refreshes `HOME/radar/mine.json` from the user's own handles in the radar setup; the studio's Analytics
and Calendar tabs read it.

## Benchmarks

Compare a post against the user's own median on that platform first (`x` in `mine.json`), then against the medians of
the accounts the radar tracks in the same niche. Never against generic platform averages.

## Steps

- **Weekly** (when asked, or when the user asks for the plan at the start of a week): last week's posts with views
  against the median, the 3 best and the 3 worst with one reason each (hook, topic, length, format), the radar finds
  worth remaking, and a plan for the week that fits how much the user can make.
- **Tests:** a test is only a lesson when the difference is clear (2x or more, or the same result twice). Offer it as a
  rule at The Wrap; write it only with the user's yes.

## Gate

Numbers come from the data files, never estimated as if measured. Say which posts had no data.
