# Privacy and security

## What stays on your computer

Everything. Your footage, projects, notes, looks, rules and renders live in `~/CrewCut`. The studio listens on
`127.0.0.1` only, so nothing outside your computer can reach it. CrewCut has no account, no server and no analytics,
and it needs no API keys.

## What goes over the network, and when

| When | What | Where |
|---|---|---|
| Install and update | the CrewCut repository, the tool skills (pinned commits), Python packages, HyperFrames | GitHub, PyPI, npm |
| You ask for a reference, a trend scan or a download | the links you give, the handles you track | YouTube, TikTok, Instagram (through yt-dlp) |
| You ask for a free photo or sound | your search words | api.openverse.org |
| First transcription | the speech-to-text model | Hugging Face (faster-whisper) |

HyperFrames' usage telemetry is switched off by the installer (`HYPERFRAMES_NO_TELEMETRY=1`). Nothing is ever posted
to a social platform: CrewCut does not post.

## How the repository stays clean

- Tool skills are not copied into this repository. The installer fetches each one from its author's repository at the
  commit listed in `tool-skills.json`, so an upstream change only reaches you after a maintainer reviews and re-pins it.
- Every push runs `scripts/check_public.py` (keys, tokens, private network addresses, personal paths, email addresses)
  and [gitleaks](https://github.com/gitleaks/gitleaks) over the whole history.
- The installer backs up anything it replaces to `~/.claude/backups/crewcut/<time>` and never deletes your work.
  Storage clean-up in the studio moves files to the Recycle Bin or Trash, never deletes them outright.

## Reporting a problem

Found a security or privacy problem? Please open a
[private security advisory](../../security/advisories/new) on this repository rather than a public issue.
