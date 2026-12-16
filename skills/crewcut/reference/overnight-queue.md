# The Overnight Queue (Producer)

## Load it

- `crew.py queue add "<title>" --raw <file> [<file> ...] --format reel --look core [--script <path>] [--notes "..."]`
- `crew.py queue add-folder <folder> [--look core] [--format reel]`: one job per sub-folder (all its media) or per media
  file.
- `crew.py queue list`, `crew.py queue next` (marks the next job `editing` and prints it),
  `crew.py queue set <id> <status> [--project <id>] [--error "..."]`.
- Jobs are `HOME/queue/<id>.json` (`reference/formats.md`).

## Run it

**In this chat:** "start the queue" loops `queue next` -> the Editor's steps -> QA's pre-review gate ->
`crew.py review` -> `queue set <id> in_review --project <pid>`, until the queue is empty. Keep the context lean: one job
at a time, write the decision summary per job, and do not carry the previous job's frames into the next. Use subagents
for independent prep (transcribing, indexing) when it saves time.

**Unattended:** `crew.py queue schedule --at 01:00` creates a daily scheduled job (Windows Task Scheduler; a tagged
crontab line on macOS and Linux) that runs Claude Code headless in HOME with the prompt "Use the crewcut skill: run the
Overnight Queue, then write the morning report." Before creating it: the
user's yes (it is a standing change to their computer), and `claude auth status` must show the `claude` command signed
in (never sign in for the user). `crew.py queue schedule --status` shows it; `--remove` deletes it.

## The report

One chat message (or `HOME/queue/REPORT-<date>.md` when unattended) and one Claude line in each project's review room:
what is ready for review (with links), what failed (the reason, and what is needed), and what to look at first.
Nothing is rendered as a final until the user approves it.

## Limits

External-route jobs need the user's own editor: they are skipped unattended and listed in the report. A job that fails
twice is `failed`, and the queue carries on with the next one. The computer must be on and awake at the scheduled time.
