#!/usr/bin/env python3
"""CrewCut installer for Windows, macOS and Linux (Python 3.10+, standard library only).

    python install.py                  install or update: the CrewCut skill, its Python, HyperFrames, the tool skills
    python install.py --skills core    only the core tool skills (default: full, about 80)
    python install.py --skills none    no tool skills
    python install.py --with-earshot   also install earshot, the "ears" that listen to every draft (about 3 GB)
    python install.py --no-claude-md   do not add the short CrewCut block to ~/.claude/CLAUDE.md
    python install.py --no-deps        skip the Python packages and the HyperFrames download
    python install.py --check          only run the checks
    python install.py --uninstall      take CrewCut out again (your ~/CrewCut folder and its projects stay)
    python install.py --profile DIR    install into DIR as if it were your home folder (for testing)

Safe to run again at any time to update. It never deletes your work: ~/CrewCut (projects, looks, rules, taste) is only
ever added to, and anything it replaces goes to ~/.claude/backups/crewcut/<time> first.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent
ENGINE_SRC = REPO / "skills" / "crewcut"
WIN = os.name == "nt"
MARK_START = "<!-- crewcut:start -->"
MARK_END = "<!-- crewcut:end -->"
SOURCE_MARKER = ".crewcut-source"
EARSHOT_REPO = "Leonxlnx/earshot"
EARSHOT_REF = "7a7f7c5c70"  # fallback only: the pin in tool-skills.json wins

CLAUDE_MD_BLOCK = f"""{MARK_START}
## CrewCut

For any video or content task (edits, reels, TikToks, Shorts, YouTube, captions, hooks, scripts, thumbnails, trends,
reference studies, review notes, renders, batches, freeing up space), load the **`crewcut`** skill first and follow it:
you are the creative director of its crew, the work runs through CrewCut Studio and its review room, nothing renders
before the user approves, and every finished video ends with The Wrap. The user's own notes in `~/CrewCut` always win.
{MARK_END}"""

problems: list[str] = []


# ----------------------------------------------------------------------------------------------- small helpers
def step(text: str) -> None:
    print(f"\n== {text}", flush=True)


def note(text: str) -> None:
    print(f"   {text}", flush=True)


def problem(text: str) -> None:
    problems.append(text)
    print(f"   ! {text}", flush=True)


def which(name: str) -> str | None:
    return shutil.which(name)


def run(cmd: list[str], cwd: Path | None = None, timeout: int | None = None, quiet: bool = False,
        env: dict | None = None) -> int:
    try:
        r = subprocess.run(cmd, cwd=str(cwd) if cwd else None, timeout=timeout, env=env,
                           stdout=subprocess.DEVNULL if quiet else None, stderr=subprocess.DEVNULL if quiet else None)
        return r.returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"   ({cmd[0]}: {e})")
        return 1


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if WIN else "bin/python")


def backup(path: Path, area: str, ctx: dict) -> None:
    """Move an existing file or folder into this run's backup folder."""
    if not path.exists():
        return
    dest = ctx["backup"] / area / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(dest))
    ctx["backed_up"].append(str(dest))


def copy_tree(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git", "node_modules"))


# ------------------------------------------------------------------------------- tool skills from upstream
# Each tool skill comes from its author's GitHub repository as the plain archive of one pinned commit
# (codeload.github.com/<owner>/<repo>/tar.gz/<commit>). No git needed, nothing to go stale between runs, and the
# commit in tool-skills.json is exactly what lands on the computer.
UA = {"User-Agent": "crewcut-installer"}


def download_repo(repo: str, ref: str, cache: Path) -> Path:
    """Download (once) the archive of one commit and return its path."""
    cache.mkdir(parents=True, exist_ok=True)
    stem = repo.replace("/", "__")
    path = cache / f"{stem}-{ref[:12]}.tar.gz"
    if path.exists() and path.stat().st_size > 0:
        return path
    for old in cache.glob(f"{stem}-*.tar.gz"):  # an earlier pin of the same repo
        old.unlink(missing_ok=True)
    url = f"https://codeload.github.com/{repo}/tar.gz/{ref}"
    part = path.with_suffix(".part")
    last: Exception | None = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, \
                    open(part, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            with tarfile.open(part, "r:gz") as t:  # make sure it is a whole archive before keeping it
                t.getmembers()
            part.replace(path)
            return path
        except Exception as e:  # network hiccup, half a download
            last = e
            part.unlink(missing_ok=True)
            time.sleep(2)
    raise RuntimeError(f"download failed: {url} ({last})")


def _members(t: tarfile.TarFile) -> tuple[str, list[tarfile.TarInfo]]:
    ms = t.getmembers()
    root = ms[0].name.split("/", 1)[0] if ms else ""  # GitHub archives hold one folder: <repo>-<commit>/
    return root, ms


def find_skills(archive: Path) -> dict[str, str]:
    """Map skill name -> folder (relative to the repository root) for every SKILL.md in the archive."""
    found: dict[str, str] = {}
    with tarfile.open(archive, "r:gz") as t:
        root, ms = _members(t)
        for m in ms:
            if not m.isfile() or not (m.name == f"{root}/SKILL.md" or m.name.endswith("/SKILL.md")):
                continue
            rel = m.name[len(root) + 1:]
            folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
            f = t.extractfile(m)
            text = f.read().decode("utf-8", "replace") if f else ""
            mm = re.search(r"^name:\s*['\"]?([A-Za-z0-9_.\-]+)", text, re.M)
            name = mm.group(1) if mm else (folder.rsplit("/", 1)[-1] or root)

            def rank(fo: str) -> tuple:  # prefer the folder named after the skill, then the shortest path
                return (fo.rsplit("/", 1)[-1] != name, fo.count("/"), len(fo))
            if name not in found or rank(folder) < rank(found[name]):
                found[name] = folder
    return found


def read_file(archive: Path, rel: str) -> str | None:
    with tarfile.open(archive, "r:gz") as t:
        root, ms = _members(t)
        for m in ms:
            if m.isfile() and m.name == f"{root}/{rel}":
                f = t.extractfile(m)
                return f.read().decode("utf-8", "replace") if f else None
    return None


def list_root(archive: Path) -> list[str]:
    with tarfile.open(archive, "r:gz") as t:
        root, ms = _members(t)
        return [m.name[len(root) + 1:] for m in ms if m.name.count("/") == 1 and m.name.startswith(root + "/")]


def extract_folder(archive: Path, folder: str, dest: Path) -> int:
    """Extract one folder of the archive into dest: regular files and folders only, never outside dest."""
    dest.mkdir(parents=True, exist_ok=True)
    base = dest.resolve()
    n = 0
    with tarfile.open(archive, "r:gz") as t:
        root, ms = _members(t)
        prefix = f"{root}/{folder}/" if folder else f"{root}/"
        for m in ms:
            if not m.name.startswith(prefix) or not (m.isfile() or m.isdir()):
                continue  # links, devices and everything outside the folder are skipped
            rel = m.name[len(prefix):]
            if not rel or rel.startswith(("/", "\\")) or ".." in Path(rel).parts:
                continue
            if any(part in (".git", "node_modules", "__pycache__") for part in Path(rel).parts):
                continue
            out = (dest / rel).resolve()
            if base != out and base not in out.parents:
                continue
            if m.isdir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            f = t.extractfile(m)
            if f is None:
                continue
            with open(out, "wb") as w:
                shutil.copyfileobj(f, w)
            if not WIN and m.mode & 0o111:
                out.chmod(0o755)
            n += 1
    return n


def install_tool_skills(ctx: dict) -> list[dict]:
    tier = ctx["args"].skills
    if tier == "none":
        note("skipped (--skills none)")
        return []
    spec = json.loads((REPO / "tool-skills.json").read_text(encoding="utf-8"))
    cache = ctx["state"] / "cache"
    skills_dir: Path = ctx["skills"]
    done: list[dict] = []
    kept, added, updated = [], 0, 0
    for src in spec["sources"]:
        wanted = {n: v for n, v in src["skills"].items() if tier == "full" or v["tier"] == "core"}
        if not wanted:
            continue
        try:
            archive = download_repo(src["repo"], src["ref"], cache)
        except Exception as e:  # network, repo gone
            problem(f"{src['repo']}: could not download ({e}); its {len(wanted)} skill(s) skipped")
            continue
        for name, info in wanted.items():
            target = skills_dir / name
            stamp = f"{src['repo']}@{src['ref']} {info['path'] or '.'}"
            marker = target / SOURCE_MARKER
            if target.exists() and not marker.exists():
                kept.append(name)  # the user's own copy of a skill with this name: never replaced
                continue
            if marker.exists() and marker.read_text(encoding="utf-8").strip() == stamp:
                done.append({"name": name, "repo": src["repo"], "ref": src["ref"]})
                continue
            try:
                staged = ctx["state"] / "staging" / name
                if staged.exists():
                    shutil.rmtree(staged)
                if extract_folder(archive, info["path"], staged) == 0 or not (staged / "SKILL.md").exists():
                    raise RuntimeError(f"no SKILL.md under '{info['path'] or '.'}' in the archive")
                (staged / SOURCE_MARKER).write_text(stamp + "\n", encoding="utf-8")
                if target.exists():
                    backup(target, "skills", ctx)
                    updated += 1
                else:
                    added += 1
                shutil.move(str(staged), str(target))
                done.append({"name": name, "repo": src["repo"], "ref": src["ref"]})
            except Exception as e:
                problem(f"{name}: could not copy from {src['repo']} ({e})")
    shutil.rmtree(ctx["state"] / "staging", ignore_errors=True)
    note(f"{len(done)} tool skills ready ({added} new, {updated} updated)")
    if kept:
        note(f"kept your own copies of: {', '.join(sorted(kept))}")
    return done


# ------------------------------------------------------------------------------------------------- the steps
def check_programs(ctx: dict) -> None:
    step("Programs")
    v = sys.version_info
    note(f"python {v.major}.{v.minor}.{v.micro}")
    if v < (3, 10):
        problem("Python 3.10 or newer is needed")
    for name, why in (("git", "updates CrewCut with git pull"), ("node", "runs CrewCut Studio and HyperFrames"),
                      ("npx", "runs HyperFrames"), ("ffmpeg", "reads and writes video"), ("ffprobe", "checks video")):
        p = which(name)
        if p and name == "node":
            out = subprocess.run([p, "--version"], capture_output=True, text=True).stdout.strip()
            major = int(re.sub(r"[^0-9.]", "", out).split(".")[0] or 0)
            note(f"node {out}" + ("" if major >= 22 else " (too old)"))
            if major < 22:
                problem("Node.js 22 or newer is needed: HyperFrames, the renderer, will not run on older versions. "
                        "Install the current LTS from https://nodejs.org, then run the installer again")
        elif p:
            note(f"{name}: found")
        else:
            problem(f"{name} not found ({why}). " + ("Run install.ps1 / INSTALL.cmd, which installs it with winget."
                                                       if WIN else "Run install.sh, which installs it with Homebrew "
                                                       "or your package manager."))


def install_bundled(ctx: dict) -> list[str]:
    """The skills that ship in this repo: crewcut itself, plus small helpers written for it (openverse)."""
    step("CrewCut skill")
    version = (ENGINE_SRC / "VERSION").read_text(encoding="utf-8").strip()
    ctx["skills"].mkdir(parents=True, exist_ok=True)
    installed = []
    for src in sorted(p for p in (REPO / "skills").iterdir() if (p / "SKILL.md").exists()):
        target: Path = ctx["skills"] / src.name
        if target.is_symlink():
            note(f"{target} is a link (a developer setup): left as it is")
            continue
        if target.exists() and not (target / SOURCE_MARKER).exists() and src.name != "crewcut":
            note(f"kept your own copy of {src.name}")
            continue
        if target.exists():
            backup(target, "skills", ctx)
        copy_tree(src, target)
        (target / SOURCE_MARKER).write_text(f"bundled crewcut {version}\n", encoding="utf-8")
        installed.append(src.name)
    note(f"installed CrewCut {version} ({', '.join(installed)}) into {ctx['skills']}")
    return installed


def install_python(ctx: dict) -> Path:
    """CrewCut's own Python environment in ~/CrewCut/.venv (works the same everywhere, never touches system Python)."""
    step("Python packages (CrewCut's own environment)")
    venv = ctx["home"] / ".venv"
    py = venv_python(venv)
    if not py.exists():
        note(f"creating {venv}")
        if run([sys.executable, "-m", "venv", str(venv)]) != 0 or not py.exists():
            problem("could not create the Python environment (on Debian/Ubuntu: sudo apt install python3-venv)")
            return Path(sys.executable)
    if ctx["args"].no_deps:
        note("skipped (--no-deps)")
        return py
    run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--upgrade", "pip"], quiet=True)
    note("installing packages (first run: a few minutes)...")
    rc = run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(REPO / "requirements.txt")])
    if rc != 0:
        problem("some Python packages did not install (see above); run the installer again, or check your network")
    return py


def install_hyperframes(ctx: dict) -> None:
    step("HyperFrames (renders the edits)")
    v = (ENGINE_SRC / "HF_VERSION").read_text(encoding="utf-8").strip()
    if ctx["args"].no_deps:
        note("skipped (--no-deps)")
        return
    npx = which("npx")
    if not npx:
        problem("npx (Node.js) not found: HyperFrames is not ready")
        return
    env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1", DO_NOT_TRACK="1")
    if run([npx, "-y", f"hyperframes@{v}", "--version"], timeout=900, env=env) != 0:
        problem(f"HyperFrames {v} could not be fetched with npx")
    else:
        note(f"HyperFrames {v} cached")


def install_earshot(ctx: dict) -> None:
    step("earshot (listens to every draft before review)")
    if not ctx["args"].with_earshot:
        note("skipped (add --with-earshot to install it; about 3 GB with its models)")
        return
    base: Path = ctx["home"] / "tools" / "earshot"
    src, venv = base / "src", base / "venv"
    (base / "home").mkdir(parents=True, exist_ok=True)
    ref = next((x["ref"] for x in json.loads((REPO / "tool-skills.json").read_text(encoding="utf-8"))["sources"]
                if x["repo"] == EARSHOT_REPO), EARSHOT_REF)
    stamp = src / ".crewcut-ref"
    if not (stamp.exists() and stamp.read_text(encoding="utf-8").strip() == ref):
        try:
            archive = download_repo(EARSHOT_REPO, ref, ctx["state"] / "cache")
        except Exception as e:
            problem(f"earshot could not be downloaded ({e})")
            return
        shutil.rmtree(src, ignore_errors=True)
        extract_folder(archive, "", src)
        stamp.write_text(ref + "\n", encoding="utf-8")
    py = venv_python(venv)
    if not py.exists():
        run([sys.executable, "-m", "venv", str(venv)])
    note("installing earshot into its own Python (CPU torch, several minutes)...")
    rc = run([str(py), "-m", "pip", "install", "-q", "--disable-pip-version-check", f"{src}[listen,measure,images]"])
    ok = rc == 0 and run([str(py), "-I", "-c", "import earshot"], quiet=True) == 0
    if ok:
        note("earshot ready (its listening models, about 1.1 GB, download on the first listen)")
    else:
        problem("earshot did not install (see above); CrewCut works without it, the sound pass is then skipped")


def update_claude_md(ctx: dict) -> None:
    step("CLAUDE.md")
    path: Path = ctx["claude"] / "CLAUDE.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    pattern = re.compile(re.escape(MARK_START) + r".*?" + re.escape(MARK_END), re.S)
    if ctx["args"].no_claude_md:
        note("skipped (--no-claude-md); Claude still finds the skill by itself")
        return
    if pattern.search(text):
        new = pattern.sub(CLAUDE_MD_BLOCK, text)
    else:
        new = (text.rstrip() + "\n\n" if text.strip() else "") + CLAUDE_MD_BLOCK + "\n"
    if new != text:
        if path.exists():
            ctx["backup"].mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, ctx["backup"] / "CLAUDE.md")
            ctx["backed_up"].append(str(ctx["backup"] / "CLAUDE.md"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new, encoding="utf-8")
        note(f"added the CrewCut block to {path} (between {MARK_START} and {MARK_END})")
    else:
        note("already up to date")


def settings_wanted() -> dict:
    return {"HYPERFRAMES_STANDALONE_CLI_VERSION": (ENGINE_SRC / "HF_VERSION").read_text(encoding="utf-8").strip(),
            "HYPERFRAMES_NO_TELEMETRY": "1"}


def update_settings(ctx: dict) -> None:
    """Pin the HyperFrames CLI the tool skills use to the engine's version and turn its usage telemetry off.
    Only adds keys that are not set yet; your own values win. The keys it added are remembered for --uninstall."""
    step("Claude Code settings")
    path: Path = ctx["claude"] / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except json.JSONDecodeError:
        problem(f"{path} is not valid JSON: left as it is (add HYPERFRAMES_STANDALONE_CLI_VERSION yourself)")
        return
    env = data.setdefault("env", {})
    added = {k: v for k, v in settings_wanted().items() if k not in env}
    if not added:
        note("already set")
        return
    if path.exists():
        ctx["backup"].mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, ctx["backup"] / "settings.json")
    env.update(added)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    mine = ctx["state"] / "settings-added.json"
    before = json.loads(mine.read_text(encoding="utf-8")) if mine.exists() else []
    mine.write_text(json.dumps(sorted(set(before) | set(added))) + "\n", encoding="utf-8")
    note("set " + ", ".join(f"{k}={v}" for k, v in added.items()) + f" in {path}")


def crew(ctx: dict, py: Path, *args: str) -> int:
    env = dict(os.environ, CREWCUT_HOME=str(ctx["home"]), PYTHONUTF8="1")
    return run([str(py), str(ctx["skills"] / "crewcut" / "tools" / "crew.py"), *args], env=env)


def uninstall(ctx: dict) -> None:
    step("Uninstall")
    record = ctx["state"] / "installed.json"
    names: list[str] = []
    if record.exists():
        rec = json.loads(record.read_text(encoding="utf-8"))
        names = [s["name"] for s in rec.get("tool_skills", [])] + rec.get("bundled", [])
    names = sorted(set(names) | {"crewcut"})
    for name in names:
        t = ctx["skills"] / name
        if (t / SOURCE_MARKER).exists() and not t.is_symlink():
            backup(t, "skills", ctx)
    path = ctx["claude"] / "CLAUDE.md"
    if path.exists():
        text = path.read_text(encoding="utf-8")
        new = re.sub(r"\n*" + re.escape(MARK_START) + r".*?" + re.escape(MARK_END) + r"\n?", "\n", text, flags=re.S)
        if new != text:
            path.write_text(new.rstrip() + "\n", encoding="utf-8")
    mine = ctx["state"] / "settings-added.json"
    spath = ctx["claude"] / "settings.json"
    if mine.exists() and spath.exists():  # only the keys CrewCut added, and only while they still hold its values
        try:
            data = json.loads(spath.read_text(encoding="utf-8"))
            env, want = data.get("env", {}), settings_wanted()
            gone = [k for k in json.loads(mine.read_text(encoding="utf-8")) if k in env and env[k] == want.get(k)]
            if gone:
                backup_copy = ctx["backup"]
                backup_copy.mkdir(parents=True, exist_ok=True)
                shutil.copy2(spath, backup_copy / "settings.json")
                for k in gone:
                    env.pop(k)
                if not env:
                    data.pop("env", None)
                spath.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                note("removed " + ", ".join(gone) + f" from {spath}")
        except (json.JSONDecodeError, OSError) as e:
            problem(f"{spath} left as it is ({e})")
    shutil.rmtree(ctx["state"], ignore_errors=True)
    note(f"removed {len(names)} skills that CrewCut installed (moved to {ctx['backup']})")
    note(f"your work folder {ctx['home']} was left as it is; delete it yourself if you no longer want it")


# ------------------------------------------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skills", choices=["full", "core", "none"], default="full")
    ap.add_argument("--with-earshot", action="store_true")
    ap.add_argument("--no-claude-md", action="store_true")
    ap.add_argument("--no-deps", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--profile", help="install into this folder as if it were your home folder (testing)")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    profile = Path(args.profile).resolve() if args.profile else Path.home()
    claude = profile / ".claude"
    home = Path(os.environ["CREWCUT_HOME"]) if (os.environ.get("CREWCUT_HOME") and not args.profile) \
        else profile / "CrewCut"
    ctx = {"args": args, "profile": profile, "claude": claude, "skills": claude / "skills", "home": home,
           "state": claude / "crewcut", "backup": claude / "backups" / "crewcut" / time.strftime("%Y%m%d_%H%M%S"),
           "backed_up": []}
    ctx["state"].mkdir(parents=True, exist_ok=True)
    print(f"CrewCut installer  ({'Windows' if WIN else sys.platform})\n   home folder: {profile}\n   work folder: {home}")

    if args.uninstall:
        uninstall(ctx)
        return 0

    py = venv_python(home / ".venv")
    if not args.check:
        check_programs(ctx)
        bundled = install_bundled(ctx)
        home.mkdir(parents=True, exist_ok=True)
        py = install_python(ctx)
        install_hyperframes(ctx)
        step(f"Tool skills ({args.skills})")
        tools = install_tool_skills(ctx)
        install_earshot(ctx)
        update_claude_md(ctx)
        update_settings(ctx)
        step("Your CrewCut folder")
        if crew(ctx, py, "setup") != 0:
            problem("crew.py setup failed (see above)")
        engine_version = (ENGINE_SRC / "VERSION").read_text(encoding="utf-8").strip()
        (ctx["state"] / "installed.json").write_text(json.dumps({
            "version": engine_version, "installed": time.strftime("%Y-%m-%dT%H:%M:%S"), "repo": str(REPO),
            "home": str(home), "skills": args.skills, "bundled": bundled, "tool_skills": tools}, indent=2), encoding="utf-8")

    step("Check")
    if crew(ctx, py, "doctor") != 0:
        problem("the check found something to fix (see above)")

    print()
    if ctx["backed_up"]:
        print(f"Replaced files were backed up to {ctx['backup']}")
    if problems:
        print("Done, with these to look at:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("CrewCut is ready. Open Claude Code in any folder and say: \"open the studio\", or \"edit this\" with your footage.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
