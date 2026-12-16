# 05 · Producer

The Producer runs the Overnight Queue: many videos edited one after another, in the user's look, while the user is
away. The user comes back to edits waiting in review.

| Job | What it means |
|---|---|
| Load the queue | one queue job per video: raw files, format, look, script, notes |
| Run it | edits the queue one job at a time up to "in review"; never renders a final (that waits for approval) |
| Keep the style | applies the look and the user's notes to every job, exactly as in a single edit |
| Report | one report when the queue is done: what is ready, what failed and why, what to look at first |

## What goes in, what comes out

- **In:** raw files or a folder of them, a look, optional scripts and notes per video.
- **Out:** one project per job in review, and the report.

## Steps

Full procedure: `reference/overnight-queue.md`.

1. For each video: `crew.py queue add "<title>" --raw <files> --look core --format reel [--script scripts/x.md]
   [--notes "..."]`, or `crew.py queue add-folder <folder>` (one job per sub-folder, or per media file).
2. Start it. In this chat, "start the queue" runs it now, in this session, job by job. To run it unattended at a set
   time, `crew.py queue schedule --at 01:00` creates a scheduled task that starts Claude Code headless on the queue.
   It needs the user's yes first (it is a standing change to their computer) and the `claude` command signed in.
3. Each job: the Editor's steps up to QA's pre-review gate, then `crew.py review`, and the job's status becomes
   `in_review`. A job that fails twice is marked `failed` with its reason, and the queue moves on.
4. The report: one chat message (or `HOME/queue/REPORT-<date>.md` when unattended) and one line in each project's
   review room.

## Rules

- The same quality bar as a single edit: no shortcuts because nobody is watching. Every job passes QA's gate.
- External-route jobs need the user's editor, so they wait for the user and are listed in the report.
- Check the disk before starting: there must be room for the working files and drafts of every job (`crew.py doctor`
  shows free space).

## Gate

Every job is either `in_review` with its QA list written, or `failed` with a reason the user can act on.
