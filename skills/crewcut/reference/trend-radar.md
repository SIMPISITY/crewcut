# Trend Radar: how it ranks and how to tune it

## The numbers

- Baseline per account: the median views of its last `per_handle` videos (default 30).
- Outlier = views / baseline. Only videos with `outlier >= min_outlier` (default 3x) that are younger than
  `lookback_days` (default 7) make the list.
- Ranked by views per hour (views / hours since posting), with comments per hour shown under it. A high comment rate
  means the topic starts conversations, a strong sign for a remake.

## The studio's Trend Radar page

| Tab | What |
|---|---|
| Today | the breakouts from the latest runs, fastest first, with Remake and Skip |
| Reels to remake | the backlog of proven outliers, for the days when nothing new is breaking |
| Calendar | remakes and posts by date, with the weekly plan |
| Analytics | your own posts against your median, and which remakes worked |
| Setup | niche, accounts per platform, your own accounts, threshold, lookback, how often, Run now |

## Tuning by asking

"Why wasn't this reel in my radar?" -> `radar.py why <url>`. Typical answers and fixes:

- the account is not tracked -> offer `radar.py add <platform> <handle>`;
- it is below the threshold (the answer shows its multiple) -> offer a lower `min_outlier` for that niche, or leave it;
- it is older than `lookback_days`;
- a fetch error (Instagram without a cookies file, a private account, a rate limit) -> say what is needed.

Every change to the setup is a `radar-tuned` line in the change log.

## Running on a schedule

`radar.py schedule --install [--every-hours N]` registers a job on your computer (Windows Task Scheduler; a crontab
line on macOS and Linux) that runs `radar.py run` every `every_hours` hours; `--status` shows it and `--remove`
deletes it. Ask the user first: it is a standing change to
their computer. It runs only while the computer is on.

## Platforms

TikTok and YouTube Shorts work without signing in, through yt-dlp. Instagram usually needs a cookies file the user
exports from their own browser (Setup, cookies file path). Never sign in for the user or handle their password.
