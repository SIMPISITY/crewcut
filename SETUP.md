# Setting up CrewCut (instructions for Claude)

The user pasted this repository into Claude Code and wants CrewCut installed. Follow these steps in order. Keep the user
informed in short lines; do not ask for anything you can find out yourself.

## 1. Get the repository

Clone it into the user's home folder, or update it if it is already there:

```
git clone https://github.com/SIMPISITY/crewcut.git ~/crewcut
# already there:  git -C ~/crewcut pull --ff-only
```

If `git` is missing, the platform installer in step 3 installs it; on Windows you can download the ZIP from GitHub and
unzip it to `%USERPROFILE%\crewcut` instead.

## 2. Tell the user what will happen, then ask two things

Say in a few lines what the installer does:

- copies the `crewcut` skill (and its small `openverse` helper) into `~/.claude/skills`;
- creates the work folder `~/CrewCut` (projects, looks, rules, taste) with its own Python environment in
  `~/CrewCut/.venv`, so system Python is never touched;
- installs the programs it needs if they are missing: Git, Python 3.10+, Node.js 18+, FFmpeg (winget on Windows,
  Homebrew on macOS, apt/dnf/pacman on Linux; the user may see a permission prompt);
- downloads HyperFrames (the renderer) and the tool skills from their original authors' repositories, at reviewed commits;
- adds a short marked block to `~/.claude/CLAUDE.md` and two keys to `~/.claude/settings.json` (the HyperFrames version
  and telemetry off). Everything it replaces is backed up to `~/.claude/backups/crewcut/`.

Then ask (AskUserQuestion when you have it, else plain text, recommended answer first):

1. **Tool skills:** Full, about 80 motion, sound, 3D and video skills (recommended) / Core, the 13 the crew uses most /
   None.
2. **earshot**, the "ears" that listen to every draft before review (about 3 GB with its models): No for now
   (recommended, add it later) / Yes.

## 3. Run the installer

From the repository folder, with the answers as options (`--skills core`, `--skills none`, `--with-earshot`):

| System | Command |
|---|---|
| Windows | `powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 [options]` |
| macOS, Linux | `bash install.sh [options]` |

The first run takes 5 to 20 minutes (Python packages and HyperFrames are the big parts). Run it in the background if
your tools allow, and tell the user it is working. If you cannot run commands, give the user the command to paste into
a terminal.

## 4. Read the result

The installer ends with `CrewCut is ready` or with a list of things to look at. For each one:

- a missing program: install it (or tell the user exactly what to install), then run the installer again;
- a failed download: check the network and run it again (it resumes and skips what is already done);
- anything else: show the user the line and what it means.

`python ~/.claude/skills/crewcut/tools/crew.py doctor` runs the checks again at any time.

## 5. Hand over

New skills load in a new Claude Code session. Tell the user:

> CrewCut is installed. Start a new Claude Code session and say "open the studio", or drop in raw footage and say
> "edit this". Your work lives in `~/CrewCut`; your own notes there always win over the starter rules.

If this session can already use the skill, run `python ~/.claude/skills/crewcut/tools/crew.py open` and show the
studio URL it prints (default `http://127.0.0.1:4777`) in a browser pane.

## Updating and removing

- Update: `git -C ~/crewcut pull`, then run the installer again. Projects, looks and rules in `~/CrewCut` are never
  overwritten.
- Remove: `python ~/crewcut/install.py --uninstall`. It takes out the skills it installed, its CLAUDE.md block and the two
  settings it added, and leaves `~/CrewCut` for the user to keep or delete.
