"""CrewCut command line: projects, the review loop, notes, inbox, the Overnight Queue, change log, setup and doctor.

Usage (HOME defaults to ~/CrewCut; override with --home or the CREWCUT_HOME environment variable):
  python crew.py setup                         create HOME and seed it from the starter kit (never overwrites)
  python crew.py doctor [--json]               check Python, Node, ffmpeg, HyperFrames, optional tools, studio
  python crew.py status [--json]               projects, pending inbox events, studio up or not
  python crew.py open [--port N]               start CrewCut Studio in the background if needed and print its URL
  python crew.py new "<Title>" [--format reel] [--look core] [--route live|external]
                    [--raw FILE ...] [--fps 30] [--size 1080x1920]
  python crew.py review <project> [--video PATH] [--message TEXT]   put the edit in review
  python crew.py inbox [--json]                list pending studio events
  python crew.py done <event-file|all>         mark inbox events handled
  python crew.py wait [--hours 12]             block until the studio drops an event (run in the background)
  python crew.py notes <project> [--all] [--no-composite] [--json]  print submitted notes, write composites
  python crew.py reply <project> <noteId> "<what changed>"          note -> updated (blue) with your reply
  python crew.py say <project> "<text>"        Claude line in the review room
  python crew.py batch-done <project>          move handled note batches to inbox/done
  python crew.py log <kind> --summary "..." [--project ID] [--items JSON-or-file]
  python crew.py hooks <project> add <ID> "<label>"                 hook variation from the approved edit
  python crew.py queue add "<title>" --raw FILE ... [--format reel] [--look core] [--script P] [--notes T]
  python crew.py queue add-folder <folder> [--look core] [--format reel]
  python crew.py queue list | next | set <id> <status> [--project P] [--error T]
  python crew.py queue schedule --at HH:MM | --remove | --status

Studio port: config.json "studio_port" (default 4777), overridden by CREWCUT_PORT, overridden by --port.
Routes: "live" (default: the edit is HyperFrames code, plays live in the studio, renders once) or "external" (you edit
in any editor, export a draft and review it in the studio with frame-accurate notes).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ENGINE = Path(__file__).resolve().parent.parent
DEFAULT_HOME = Path(os.environ.get("CREWCUT_HOME") or (Path.home() / "CrewCut")).expanduser()
HF_VERSION = (ENGINE / "HF_VERSION").read_text(encoding="utf-8").strip() if (ENGINE / "HF_VERSION").exists() else "0.9.102"
ROUTES = ("live", "external")
DEFAULT_PORT = 4777
MEDIA_EXT = {".mp4", ".mov", ".mxf", ".mkv", ".m4v", ".avi", ".wav", ".mp3", ".m4a", ".aac", ".flac",
             ".jpg", ".jpeg", ".png", ".heic", ".webp"}
IS_WIN = os.name == "nt"
QUEUE_TASK = "CrewCut Overnight Queue"
QUEUE_CRON_TAG = "# crewcut:overnight-queue"

DEFAULT_CONFIG = {
    "engine_version": "1.0.0",
    "projects_root": None,  # filled from HOME
    "studio_port": DEFAULT_PORT,
    "route": "live",
    "render_quality": "2k",
    "fps": 30,
    "update_check": "daily-ask",
    "last_update_check": None,
}


# ---------------------------------------------------------------- helpers
def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def slugify(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", s.lower()).strip("-")
    return s or "untitled"


def safe_folder(title: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "", title).strip().rstrip(".") or "Untitled"


def read_json(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        raise SystemExit(f"Broken JSON in {p}: {e}")


def write_json(p: Path, data) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def append_jsonl(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def tc(t: float, fps: float = 30) -> str:
    """m:ss.ss in seconds (the frame number is printed next to it)."""
    m, s = divmod(max(t, 0.0), 60)
    return f"{int(m)}:{s:05.2f}"


def default_route(cfg: dict) -> str:
    """config.json "route": "live" | "external". An older object form ({"own": ...}) reads as its "own" value."""
    r = cfg.get("route")
    if isinstance(r, dict):
        r = r.get("own") or r.get("default")
    return r if r in ROUTES else "live"


class Home:
    def __init__(self, path: Path, port: int | None = None):
        self.path = Path(path)
        self._port = port

    @property
    def config(self) -> dict:
        cfg = read_json(self.path / "config.json", None)
        if cfg is None:
            raise SystemExit(f"CrewCut HOME is not set up at {self.path}. Run: python crew.py setup")
        return cfg

    @property
    def port(self) -> int:
        """--port, else CREWCUT_PORT, else config.json studio_port, else 4777."""
        if self._port:
            return int(self._port)
        if os.environ.get("CREWCUT_PORT", "").strip().isdigit():
            return int(os.environ["CREWCUT_PORT"])
        cfg = read_json(self.path / "config.json", None) or {}
        try:
            return int(cfg.get("studio_port") or DEFAULT_PORT)
        except (TypeError, ValueError):
            return DEFAULT_PORT

    @property
    def projects_root(self) -> Path:
        return Path(self.config.get("projects_root") or self.path / "AI Edited Content")

    def projects(self) -> list[tuple[Path, dict]]:
        out = []
        root = self.projects_root
        if root.exists():
            for d in sorted(root.iterdir()):
                pj = d / "project.json"
                if pj.exists():
                    out.append((d, read_json(pj, {})))
        return out

    def project(self, key: str) -> tuple[Path, dict]:
        key_l = key.lower()
        for d, p in self.projects():
            if key_l in (p.get("id", "").lower(), d.name.lower()):
                return d, p
        matches = [(d, p) for d, p in self.projects()
                   if key_l in p.get("id", "").lower() or key_l in d.name.lower() or key_l in p.get("title", "").lower()]
        if len(matches) == 1:
            return matches[0]
        if not matches:
            raise SystemExit(f"No project matches '{key}'. Run: python crew.py status")
        raise SystemExit(f"'{key}' matches several projects: " + ", ".join(p.get("id", d.name) for d, p in matches))

    def look_dirs(self) -> list[Path]:
        """Where looks live: HOME/looks first, then the starter kit (ids are never hard-coded)."""
        return [self.path / "looks", ENGINE / "starter-kit" / "looks"]

    def looks(self) -> list[str]:
        ids = []
        for base in self.look_dirs():
            if base.is_dir():
                for d in sorted(base.iterdir()):
                    if (d / "look.json").exists() and d.name not in ids:
                        ids.append(d.name)
        return ids


def save_project(d: Path, p: dict) -> None:
    p["updated"] = now()
    write_json(d / "project.json", p)


def studio_url(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def studio_up(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def studio_answers(port: int, timeout: float = 2.0) -> bool:
    """True when /api/state answers 200 (a CrewCut Studio, not just any program on the port)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{studio_url(port)}/api/state", timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def say(d: Path, text: str, who: str = "claude") -> None:
    append_jsonl(d / "working" / "review" / "messages.jsonl", {"at": now(), "from": who, "text": text})


def _run(cmd: list[str], timeout=60, cwd=None, env=None) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd, env=env,
                           encoding="utf-8", errors="replace")
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


# ---------------------------------------------------------------- HyperFrames (pinned, offline when cached)
def npm_cache_dirs() -> list[Path]:
    out = []
    env = os.environ.get("npm_config_cache") or os.environ.get("NPM_CONFIG_CACHE")
    if env:
        out.append(Path(env))
    if IS_WIN:
        la = os.environ.get("LOCALAPPDATA")
        out.append((Path(la) if la else Path.home() / "AppData" / "Local") / "npm-cache")
    out.append(Path.home() / ".npm")
    return out


_NPM_CACHE: list = []


def npm_configured_cache() -> Path | None:
    """The cache folder npm itself reports (a custom .npmrc cache, CI runners). Asked once per run."""
    if not _NPM_CACHE:
        found = None
        npm = shutil.which("npm")
        if npm:
            rc, out = _run([npm, "config", "get", "cache"], timeout=30)
            lines = [x.strip() for x in out.splitlines() if x.strip()] if rc == 0 else []
            if lines and not lines[-1].lower().startswith(("npm ", "undefined", "null")):
                found = Path(lines[-1])
        _NPM_CACHE.append(found)
    return _NPM_CACHE[0]


def hf_cached() -> Path | None:
    """The hyperframes package folder for the pinned HF_VERSION in the npx cache, or None."""
    return _hf_in(npm_cache_dirs()) or _hf_in([c for c in [npm_configured_cache()] if c and c not in npm_cache_dirs()])


def _hf_in(bases: list[Path]) -> Path | None:
    for base in bases:
        npx_dir = base / "_npx"
        if not npx_dir.is_dir():
            continue
        try:
            entries = list(npx_dir.iterdir())
        except OSError:
            continue
        for d in entries:
            pkg = d / "node_modules" / "hyperframes"
            try:
                if json.loads((pkg / "package.json").read_text(encoding="utf-8")).get("version") == HF_VERSION:
                    return pkg
            except (OSError, ValueError):
                continue
    return None


NPM_FAILURE = re.compile(r"ENOTCACHED|only-if-cached|npm (ERR!|error)", re.I)


def hf_cmd(args: list[str], offline: bool) -> list[str]:
    npx = shutil.which("npx") or "npx"
    return [npx] + (["--offline"] if offline else []) + ["-y", f"hyperframes@{HF_VERSION}"] + args


def run_hf(args: list[str], timeout: int = 300, cwd=None) -> tuple[int, str]:
    """npx -y hyperframes@<HF_VERSION> ...: --offline first when the pin is cached, online when npm cannot use the cache."""
    env = dict(os.environ, HYPERFRAMES_TELEMETRY="0", DO_NOT_TRACK="1", NO_COLOR="1")
    offline = hf_cached() is not None
    rc, out = _run(hf_cmd(args, offline), timeout=timeout, cwd=cwd, env=env)
    if offline and rc != 0 and NPM_FAILURE.search(out):
        rc, out = _run(hf_cmd(args, False), timeout=timeout, cwd=cwd, env=env)
    return rc, out


# ---------------------------------------------------------------- scheduling helpers (crontab on macOS and Linux)
def crontab_lines() -> list[str]:
    if not shutil.which("crontab"):
        raise SystemExit("crontab is not available on this system, so nothing can be scheduled.")
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return r.stdout.splitlines() if r.returncode == 0 else []  # no crontab yet: empty


def crontab_write(lines: list[str]) -> None:
    text = ("\n".join(lines).rstrip("\n") + "\n") if lines else ""
    r = subprocess.run(["crontab", "-"], input=text, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"crontab could not be written: {(r.stderr or r.stdout).strip()}")


# ---------------------------------------------------------------- setup / doctor / status
def cmd_setup(home: Home, args) -> None:
    h = home.path
    for sub in ["inbox/done", "library/styles", "looks", "scripts", "research", "radar/runs", "queue",
                "AI Edited Content"]:
        (h / sub).mkdir(parents=True, exist_ok=True)
    made = []
    cfg_p = h / "config.json"
    if not cfg_p.exists():
        cfg = dict(DEFAULT_CONFIG)
        cfg["projects_root"] = str(h / "AI Edited Content")
        cfg["engine_version"] = (ENGINE / "VERSION").read_text(encoding="utf-8").strip() if (ENGINE / "VERSION").exists() else "1.0.0"
        write_json(cfg_p, cfg)
        made.append("config.json")
    seeds = ENGINE / "starter-kit" / "home"
    if seeds.exists():
        for f in seeds.iterdir():
            dst = h / f.name
            if f.is_file() and not dst.exists():
                shutil.copy2(f, dst)
                made.append(f.name)
    looks = ENGINE / "starter-kit" / "looks"
    if looks.is_dir():
        for s in sorted(looks.iterdir()):
            dst = h / "looks" / s.name
            if s.is_dir() and (s / "look.json").exists() and not dst.exists():
                shutil.copytree(s, dst)
                made.append(f"looks/{s.name}")
    else:
        print(f"note: no starter looks found at {looks}; HOME/looks stays empty for now")
    radar_cfg = h / "radar" / "config.json"
    if not radar_cfg.exists():
        write_json(radar_cfg, {
            "niche": "", "handles": {"tiktok": [], "youtube": [], "instagram": []},
            "mine": {"tiktok": None, "youtube": None, "instagram": None},
            "min_outlier": 3.0, "lookback_days": 7, "per_handle": 30, "every_hours": 12,
            "cookies_file": None, "notify": {"toast": True, "discord_webhook": None}})
        made.append("radar/config.json")
    for name, default in [("radar/backlog.json", {"items": []}), ("radar/calendar.json", {"plan": []})]:
        if not (h / name).exists():
            write_json(h / name, default)
            made.append(name)
    if not (h / "changelog.jsonl").exists():
        append_jsonl(h / "changelog.jsonl", {"at": now(), "kind": "engine-update", "project": None,
                                             "summary": "CrewCut set up on your computer", "items": []})
        made.append("changelog.jsonl")
    print(f"HOME {h}")
    print("created: " + (", ".join(made) if made else "nothing (already set up)"))


def _version_tuple(text: str) -> tuple[int, ...]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(x) for x in m.groups() if x is not None) if m else ()


def earshot_python(home: Home) -> Path:
    ear = home.path / "tools" / "earshot" / "venv"
    return ear / "Scripts" / "python.exe" if IS_WIN else ear / "bin" / "python"


def cmd_doctor(home: Home, args) -> None:
    checks = []

    def add(name, ok, detail, optional=False):
        checks.append({"check": name, "ok": bool(ok), "optional": optional, "detail": detail})

    v = sys.version_info
    add("python 3.10+", v >= (3, 10), f"{v.major}.{v.minor}.{v.micro} at {sys.executable}")
    rc, out = _run(["node", "--version"])
    nv = _version_tuple(out) if rc == 0 else ()
    add("node 22+", rc == 0 and nv >= (22,), (out.splitlines()[0] + ("" if nv >= (22,) else ": too old, HyperFrames needs Node.js 22 or newer")) if (rc == 0 and out) else "missing: install Node.js 22 or newer")
    npx = shutil.which("npx")
    add("npx", bool(npx), npx or "missing: it comes with Node.js")
    for tool in ("ffmpeg", "ffprobe"):
        rc, out = _run([tool, "-version"])
        add(tool, rc == 0, out.splitlines()[0][:70] if (rc == 0 and out) else "missing: install ffmpeg and put it on PATH")
    pkg = hf_cached()
    add(f"hyperframes {HF_VERSION} cached", bool(pkg),
        str(pkg) if pkg else f"not cached yet: the first preview or render downloads it (or run: npx -y hyperframes@{HF_VERSION} --version)",
        True)
    for mod, why, optional in [("PIL", "Pillow: note composites", False),
                               ("yt_dlp", "yt-dlp: Trend Radar and Style Lens links", True),
                               ("faster_whisper", "faster-whisper: transcripts", True),
                               ("cv2", "opencv-python: Style Lens", True),
                               ("numpy", "numpy: Style Lens", True),
                               ("scenedetect", "scenedetect: Style Lens cuts", True)]:
        rc, out = _run([sys.executable, "-c", f"import {mod}; print(getattr({mod}, '__version__', 'ok'))"], timeout=120)
        last = out.splitlines()[-1] if out else ""
        add(f"python {mod}", rc == 0, f"{last} ({why})" if rc == 0 else f"missing ({why}): pip install -r requirements.txt", optional)
    rc, out = _run([sys.executable, "-c", "import ctranslate2; print(ctranslate2.get_cuda_device_count())"], timeout=120)
    last = out.strip().splitlines()[-1] if out.strip() else ""
    add("GPU for whisper", rc == 0 and last not in ("0", ""), f"cuda devices: {last}" if rc == 0 else "none: transcripts run on the CPU", True)
    ear = home.path / "tools" / "earshot"
    models = list((ear / "home").rglob("model.safetensors")) if (ear / "home").exists() else []
    add("earshot (soundpass)", earshot_python(home).exists() and len(models) >= 2,
        f"{ear}, {len(models)} of 2 models" if ear.exists() else f"not installed at {ear}", True)
    claude = shutil.which("claude")
    add("claude CLI (Overnight Queue)", bool(claude), claude or "not on PATH", True)
    try:
        home.config
        add("HOME", True, str(home.path))
        root = home.projects_root
        free = shutil.disk_usage(root if root.exists() else home.path).free
        add("free disk (projects)", free > 30e9, f"{free / 1e9:.0f} GB free for {root}", True)
    except SystemExit as e:
        add("HOME", False, str(e))
    port = home.port
    add("studio", studio_answers(port), f"{studio_url(port)}" + ("" if studio_answers(port) else " (not running: python crew.py open)"), True)
    failed = [c for c in checks if not c["ok"] and not c["optional"]]
    if args.json:
        print(json.dumps(checks, indent=2))
    else:
        for c in checks:
            mark = "OK " if c["ok"] else ("-- " if c["optional"] else "NO ")
            name = c["check"] + (" (optional)" if c["optional"] else "")
            print(f"{mark} {name:<38} {c['detail']}")
        print("All required checks pass." if not failed else f"{len(failed)} required check(s) failed.")
    if failed:
        sys.exit(1)


def pending_events(home: Home) -> list[Path]:
    ib = home.path / "inbox"
    return sorted(p for p in ib.glob("*.json")) if ib.exists() else []


def cmd_status(home: Home, args) -> None:
    home.config
    port = home.port
    projs = home.projects()
    ev = pending_events(home)
    q = sorted((home.path / "queue").glob("q_*.json"))
    queued = [read_json(p, {}) for p in q]
    data = {
        "home": str(home.path), "engine": (ENGINE / "VERSION").read_text(encoding="utf-8").strip() if (ENGINE / "VERSION").exists() else "?",
        "studio": {"up": studio_up(port), "url": studio_url(port)},
        "inbox": [e.name for e in ev],
        "projects": [{"id": p.get("id"), "title": p.get("title"), "status": p.get("status"), "route": p.get("route"),
                      "format": p.get("format"), "look": p.get("look"), "round": p.get("round"),
                      "updated": p.get("updated"), "demo": p.get("demo", False)} for _, p in projs],
        "queue": [{"id": j.get("id"), "title": j.get("title"), "status": j.get("status")} for j in queued],
    }
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    print(f"CrewCut {data['engine']}  HOME {data['home']}")
    print(f"Studio: {'running' if data['studio']['up'] else 'not running'} {data['studio']['url']}")
    print(f"Inbox: {len(ev)} pending" + ("".join(f"\n  {e.name}" for e in ev)))
    print(f"Projects ({len(projs)}):")
    for p in data["projects"]:
        print(f"  {p['id']:<32} {p['status'] or '':<10} {p['route'] or '':<9} {p['format'] or '':<9} "
              f"{p['look'] or '':<10} r{p['round'] or 1}{'  (demo)' if p['demo'] else ''}")
    if queued:
        print(f"Queue ({len(queued)}):")
        for j in data["queue"]:
            print(f"  {j['id']:<18} {j['status']:<10} {j['title']}")


def start_studio(home: Home, port: int, wait_s: float = 30.0) -> tuple[bool, int | None, Path]:
    """Start `node studio/server.mjs` detached from this shell, wait until it answers, return (up, pid, log)."""
    logs = home.path / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"studio-{port}.log"
    if studio_answers(port):
        return True, None, log
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js is not on PATH. Install Node 22 or newer, then run: python crew.py open")
    server = ENGINE / "studio" / "server.mjs"
    env = dict(os.environ, CREWCUT_HOME=str(home.path), CREWCUT_PORT=str(port), CREWCUT_PYTHON=sys.executable)
    kw: dict = {"cwd": str(server.parent), "env": env, "stdin": subprocess.DEVNULL, "close_fds": True}
    if IS_WIN:
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    with open(log, "a", encoding="utf-8") as lf:
        lf.write(f"\n[{now()}] starting {node} {server} on port {port}\n")
        lf.flush()
        proc = subprocess.Popen([node, str(server), "--port", str(port)], stdout=lf, stderr=subprocess.STDOUT, **kw)
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if studio_answers(port, timeout=1.0):
            return True, proc.pid, log
        if proc.poll() is not None:
            break
        time.sleep(0.4)
    return studio_answers(port), proc.pid, log


def cmd_open(home: Home, args) -> None:
    home.config
    port = home.port
    if studio_up(port) and not studio_answers(port):
        raise SystemExit(f"Port {port} is in use by another program. Pick another with --port or CREWCUT_PORT.")
    up, pid, log = start_studio(home, port)
    if not up:
        tail = ""
        try:
            tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
        except OSError:
            pass
        raise SystemExit(f"CrewCut Studio did not answer on {studio_url(port)}/. Log: {log}\n{tail}")
    print(f"CrewCut Studio: {studio_url(port)}/" + (f"  (started, PID {pid}, log {log})" if pid else "  (already running)"))


# ---------------------------------------------------------------- projects
def cmd_new(home: Home, args) -> None:
    cfg = home.config
    folder = home.projects_root / safe_folder(args.title)
    if (folder / "project.json").exists():
        raise SystemExit(f"Project already exists: {folder}")
    known = home.looks()
    if args.look and args.look not in known:
        print(f"note: look '{args.look}' is not in HOME/looks or the starter kit"
              + (f" (looks: {', '.join(known)})" if known else " (no looks yet)") + "; the project keeps the name")
    for sub in ["raw", "final", "working/edit", "working/review/snaps", "working/review/inbox/done",
                "working/renders", "working/sound", "working/thumbnail"]:
        (folder / sub).mkdir(parents=True, exist_ok=True)
    route = args.route or default_route(cfg)
    try:
        w, h = (int(x) for x in (args.size or "1080x1920").lower().split("x"))
    except ValueError:
        raise SystemExit(f"--size must look like 1080x1920, not {args.size}")
    copied = []
    for f in args.raw or []:
        src = Path(f)
        if not src.exists():
            raise SystemExit(f"Raw file not found: {src}")
        dst = folder / "raw" / src.name
        shutil.copy2(src, dst)  # copy, never move: the source is original material
        copied.append(src.name)
    p = {
        "id": slugify(args.title), "title": args.title, "format": args.format,
        "route": route, "look": args.look, "status": "draft", "round": 1,
        "width": w, "height": h, "fps": args.fps or cfg.get("fps", 30), "duration": None,
        "edit": {"kind": "hyperframes", "dir": "working/edit"} if route == "live" else {"kind": "video", "file": None},
        "hooks": [], "finals": [], "created": now(), "updated": now(),
    }
    write_json(folder / "project.json", p)
    write_json(folder / "working" / "review" / "notes.json", {"project": p["id"], "notes": []})
    print(f"Project {p['id']} ({route} route, look {args.look}) at {folder}")
    if copied:
        print("raw copied: " + ", ".join(copied))


def cmd_review(home: Home, args) -> None:
    d, p = home.project(args.project)
    if args.video:
        v = Path(args.video)
        if not v.is_absolute():
            v = d / v
        if not v.exists():
            raise SystemExit(f"Video not found: {v}")
        try:
            rel = v.relative_to(d).as_posix()
        except ValueError:
            dst = d / "working" / "review" / v.name
            if not dst.exists():
                try:
                    os.link(v, dst)  # same drive: a hard link, no second copy on disk
                except OSError:
                    shutil.copy2(v, dst)
            rel = dst.relative_to(d).as_posix()
        p["edit"] = {"kind": "video", "file": rel}
        r, out = _run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,r_frame_rate:format=duration",
                       "-of", "json", str(d / rel)])
        if r == 0:
            info = json.loads(out)
            vs = [s for s in info.get("streams", []) if s.get("width")]
            if vs:
                p["width"], p["height"] = vs[0]["width"], vs[0]["height"]
                num, den = (int(x) for x in vs[0]["r_frame_rate"].split("/"))
                p["fps"] = round(num / den, 3) if den else p.get("fps")
            p["duration"] = float(info.get("format", {}).get("duration", 0)) or p.get("duration")
    else:
        if p.get("edit", {}).get("kind") == "hyperframes":
            idx = d / p["edit"]["dir"] / "index.html"
            if not idx.exists():
                raise SystemExit(f"No HyperFrames edit at {idx}")
            m = re.search(r'data-duration="([\d.]+)"', idx.read_text(encoding="utf-8", errors="replace"))
            if m:
                p["duration"] = float(m.group(1))
    if p.get("status") == "final":
        p["round"] = int(p.get("round", 1)) + 1
    p["status"] = "in_review"
    save_project(d, p)
    say(d, args.message or "Your edit is ready in the preview. Leave your notes and press Submit all.")
    port = home.port
    print(f"In review: {studio_url(port)}/#/review/{p['id']}"
          + ("" if studio_up(port) else "  (studio not running: python crew.py open)"))


# ---------------------------------------------------------------- inbox / notes
def cmd_inbox(home: Home, args) -> None:
    evs = []
    for e in pending_events(home):
        j = read_json(e, {}) or {}
        j["_file"] = e.name
        evs.append(j)
    if args.json:
        print(json.dumps(evs, indent=2, ensure_ascii=False))
        return
    if not evs:
        print("Inbox empty.")
    for j in evs:
        extra = j.get("text") or (f"{j.get('count')} notes, round {j.get('round')}" if j.get("kind") == "notes" else "")
        print(f"{j['_file']}: {j.get('kind')} on {j.get('project')} {extra}")


def cmd_wait(home: Home, args) -> None:
    """Block until the studio drops an event in HOME/inbox (run it in the background: one wake-up)."""
    deadline = time.time() + args.hours * 3600
    while time.time() < deadline:
        ev = pending_events(home)
        if ev:
            time.sleep(1.0)  # let a Submit all finish writing every file
            cmd_inbox(home, argparse.Namespace(json=False))
            return
        time.sleep(2.0)
    print(f"No studio event in {args.hours} h. Re-arm with: python crew.py wait")


def cmd_done(home: Home, args) -> None:
    ib = home.path / "inbox"
    (ib / "done").mkdir(parents=True, exist_ok=True)
    targets = pending_events(home) if args.event == "all" else [ib / args.event]
    for t in targets:
        if t.exists():
            os.replace(t, ib / "done" / t.name)
            print(f"done: {t.name}")


def _load_notes(d: Path) -> dict:
    return read_json(d / "working" / "review" / "notes.json", {"notes": []}) or {"notes": []}


def _describe_shape(s: dict) -> str:
    pts = s.get("points", [])
    if s.get("type") in ("circle", "box") and len(pts) >= 2:
        (x0, y0), (x1, y1) = pts[0], pts[1]
        return f"{s['type']} x {min(x0, x1):.2f}-{max(x0, x1):.2f}, y {min(y0, y1):.2f}-{max(y0, y1):.2f}"
    if s.get("type") == "arrow" and len(pts) >= 2:
        return f"arrow from ({pts[0][0]:.2f},{pts[0][1]:.2f}) pointing at ({pts[-1][0]:.2f},{pts[-1][1]:.2f})"
    if s.get("type") == "pen" and pts:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return f"pen stroke over x {min(xs):.2f}-{max(xs):.2f}, y {min(ys):.2f}-{max(ys):.2f}"
    return s.get("type", "?")


def _composite(d: Path, p: dict, notes: list[dict]) -> list[str]:
    """Composite each note's overlay onto its frame. Video edit: ffmpeg frame grab. Live route: HyperFrames snapshot."""
    from PIL import Image  # noqa: WPS433

    snaps = d / "working" / "review" / "snaps"
    snaps.mkdir(parents=True, exist_ok=True)
    made, need = [], []
    for n in notes:
        out = snaps / f"{n['id']}.png"
        if out.exists() and n.get("snapshot"):
            made.append(str(out))
            continue
        need.append(n)
    if not need:
        return made
    frames: dict[str, Path] = {}
    edit = p.get("edit", {})
    if edit.get("kind") == "video" and edit.get("file"):
        for n in need:
            fp = snaps / f"{n['id']}-frame.png"
            _run(["ffmpeg", "-y", "-v", "error", "-ss", f"{n['t']:.3f}", "-i", str(d / edit["file"]), "-frames:v", "1", str(fp)])
            if fp.exists():
                frames[n["id"]] = fp
    elif edit.get("kind") == "hyperframes":
        hook_dirs = {h["id"]: h["dir"] for h in p.get("hooks", [])}
        by_dir: dict[str, list[dict]] = {}
        for n in need:
            by_dir.setdefault(hook_dirs.get(n.get("hook"), edit.get("dir", "working/edit")), []).append(n)
        for edir, ns in by_dir.items():
            outdir = snaps / "_hf"
            outdir.mkdir(exist_ok=True)
            times = ",".join(f"{n['t']:.3f}" for n in ns)
            rc, out = run_hf(["snapshot", str(d / edir), "--at", times, "--no-end", "--keep", "-o", str(outdir)],
                             timeout=300, cwd=str(d / edir))
            for n in ns:
                cands = sorted(outdir.glob("at-*.png"), key=lambda q: abs(float(q.stem[3:-1] or 0) - n["t"]))
                if cands and abs(float(cands[0].stem[3:-1]) - n["t"]) < 0.002:
                    frames[n["id"]] = cands[0]
            if rc != 0:
                print(f"  snapshot failed for {edir}: {out[-300:]}")
    for n in need:
        fr = frames.get(n["id"])
        if not fr:
            continue
        base = Image.open(fr).convert("RGBA")
        ov_p = snaps / f"{n['id']}-overlay.png"
        if ov_p.exists():
            ov = Image.open(ov_p).convert("RGBA").resize(base.size)
            base = Image.alpha_composite(base, ov)
        else:
            from PIL import ImageDraw  # noqa: WPS433
            dr = ImageDraw.Draw(base)
            W, H = base.size
            for s in n.get("shapes", []):
                pts = [(x * W, y * H) for x, y in s.get("points", [])]
                col = s.get("color", "#ff5a36")
                if s["type"] == "box" and len(pts) >= 2:
                    dr.rectangle([min(pts[0][0], pts[1][0]), min(pts[0][1], pts[1][1]), max(pts[0][0], pts[1][0]), max(pts[0][1], pts[1][1])], outline=col, width=6)
                elif s["type"] == "circle" and len(pts) >= 2:
                    dr.ellipse([min(pts[0][0], pts[1][0]), min(pts[0][1], pts[1][1]), max(pts[0][0], pts[1][0]), max(pts[0][1], pts[1][1])], outline=col, width=6)
                elif len(pts) >= 2:
                    dr.line(pts, fill=col, width=6)
        out = snaps / f"{n['id']}.png"
        base.convert("RGB").save(out)
        n["snapshot"] = out.relative_to(d).as_posix()
        made.append(str(out))
    return made


def cmd_notes(home: Home, args) -> None:
    d, p = home.project(args.project)
    data = _load_notes(d)
    notes = data.get("notes", [])
    sel = notes if args.all else [n for n in notes if n.get("status") == "submitted"]
    sel.sort(key=lambda n: (n.get("hook") or "A", n.get("t", 0)))
    paths = []
    if sel and not args.no_composite:
        paths = _composite(d, p, sel)
        write_json(d / "working" / "review" / "notes.json", data)
    fps = p.get("fps") or 30
    if args.json:
        print(json.dumps({"project": p["id"], "notes": sel, "composites": paths}, indent=2, ensure_ascii=False))
        return
    if not sel:
        print("No submitted notes." + ("" if args.all else " (use --all for every note)"))
        return
    print(f"{p['title']}  round {p.get('round', 1)}  {len(sel)} note(s)")
    for n in sel:
        where = "whole frame" if n.get("tag") or not n.get("shapes") else "; ".join(_describe_shape(s) for s in n["shapes"])
        hook = f" [hook {n['hook']}]" if n.get("hook") and n.get("hook") != "A" else ""
        print(f"- {n['id']}  {tc(n.get('t', 0), fps)} (frame {n.get('frame')}){hook}  [{n.get('status')}]")
        print(f"    note: {n.get('text', '').strip()}")
        print(f"    where: {where}")
        if n.get("snapshot"):
            print(f"    image: {d / n['snapshot']}")
        if n.get("reply"):
            print(f"    reply: {n['reply']}")


def cmd_reply(home: Home, args) -> None:
    d, p = home.project(args.project)
    data = _load_notes(d)
    for n in data["notes"]:
        if n["id"] == args.note:
            n["status"] = "updated"
            n["reply"] = args.text
            n["updatedAt"] = now()
            write_json(d / "working" / "review" / "notes.json", data)
            print(f"{n['id']} -> updated")
            return
    raise SystemExit(f"No note {args.note} in {p['id']}")


def cmd_say(home: Home, args) -> None:
    d, _ = home.project(args.project)
    say(d, args.text)
    print("said")


def cmd_batch_done(home: Home, args) -> None:
    d, _ = home.project(args.project)
    ib = d / "working" / "review" / "inbox"
    (ib / "done").mkdir(parents=True, exist_ok=True)
    for b in ib.glob("*.json"):
        os.replace(b, ib / "done" / b.name)
        print(f"batch done: {b.name}")


# ---------------------------------------------------------------- change log
def cmd_log(home: Home, args) -> None:
    items = []
    if args.items:
        src = Path(args.items)
        items = read_json(src, []) if src.exists() else json.loads(args.items)
    entry = {"at": now(), "kind": args.kind, "project": args.project, "summary": args.summary, "items": items}
    append_jsonl(home.path / "changelog.jsonl", entry)
    print(f"logged {args.kind}: {args.summary}")


# ---------------------------------------------------------------- hooks
def _copy_tree_linking_media(src: Path, dst: Path) -> None:
    for root, dirs, files in os.walk(src):
        rel = Path(root).relative_to(src)
        if rel.parts and rel.parts[0] == ".hyperframes":
            dirs[:] = []
            continue
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for f in files:
            s, t = Path(root) / f, dst / rel / f
            if s.suffix.lower() in MEDIA_EXT:
                try:
                    os.link(s, t)  # hard link: no second copy of the footage on disk
                    continue
                except OSError:
                    pass
            shutil.copy2(s, t)


def cmd_hooks(home: Home, args) -> None:
    d, p = home.project(args.project)
    if args.action != "add":
        raise SystemExit("Only 'hooks <project> add <ID> <label>' is supported")
    if p.get("edit", {}).get("kind") != "hyperframes":
        raise SystemExit("Hook variations with crew.py need the live route. On the external route, make each hook "
                         "in your editor and export it as its own draft for review.")
    hid = args.id.upper()
    hooks = p.get("hooks") or [{"id": "A", "label": "original", "dir": p["edit"]["dir"], "status": "approved"}]
    if any(h["id"] == hid for h in hooks):
        raise SystemExit(f"Hook {hid} already exists")
    dst = d / "working" / "hooks" / hid
    _copy_tree_linking_media(d / p["edit"]["dir"], dst)
    hooks.append({"id": hid, "label": args.label, "dir": dst.relative_to(d).as_posix(), "status": "draft"})
    p["hooks"] = hooks
    save_project(d, p)
    print(f"Hook {hid} at {dst}. Change only the intro; the body must stay frame-identical.")


# ---------------------------------------------------------------- queue (the Overnight Queue)
def _queue_dir(home: Home) -> Path:
    q = home.path / "queue"
    q.mkdir(parents=True, exist_ok=True)
    return q


def _queue_new(home: Home, title: str, raw: list[str], fmt: str, look: str, script=None, notes=None) -> dict:
    qd = _queue_dir(home)
    n = len(list(qd.glob(f"q_{dt.date.today():%Y%m%d}_*.json"))) + 1
    job = {"id": f"q_{dt.date.today():%Y%m%d}_{n:02d}", "title": title, "raw": [str(Path(r).resolve()) for r in raw],
           "format": fmt, "look": look, "script": script, "notes": notes, "status": "queued", "project": None,
           "added": now(), "error": None}
    write_json(qd / f"{job['id']}.json", job)
    return job


def _queue_schedule(home: Home, args) -> None:
    prompt = "Use the crewcut skill: run the Overnight Queue, then write the morning report."
    log = home.path / "queue" / "overnight-queue.log"
    if args.at and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", args.at):
        raise SystemExit("--at must be a 24-hour time such as 02:30")
    if IS_WIN:
        if args.status or not (args.at or args.remove):
            rc, out = _run(["schtasks", "/Query", "/TN", QUEUE_TASK, "/FO", "LIST"])
            print(out if rc == 0 else "Not scheduled.")
        elif args.remove:
            rc, out = _run(["schtasks", "/Delete", "/TN", QUEUE_TASK, "/F"])
            print(out if rc == 0 else "Not scheduled, nothing to remove.")
        else:
            cmd = (f'cmd /c cd /d "{home.path}" && claude -p "{prompt}" --permission-mode acceptEdits '
                   f'>> "{log}" 2>&1')
            rc, out = _run(["schtasks", "/Create", "/TN", QUEUE_TASK, "/SC", "DAILY", "/ST", args.at, "/TR", cmd, "/F"])
            print(out)
            if rc == 0:
                print(f'Scheduled "{QUEUE_TASK}" daily at {args.at} (Windows Task Scheduler). Log: {log}')
        return
    # macOS and Linux: one tagged line in the user's crontab
    lines = crontab_lines()
    mine = [ln for ln in lines if QUEUE_CRON_TAG in ln]
    if args.status or not (args.at or args.remove):
        print("\n".join(["Scheduled (crontab):"] + mine) if mine else "Not scheduled.")
        return
    rest = [ln for ln in lines if QUEUE_CRON_TAG not in ln]
    if args.remove:
        crontab_write(rest)
        print(f"Removed {len(mine)} crontab line(s)." if mine else "Not scheduled, nothing to remove.")
        return
    hh, mm = (int(x) for x in args.at.split(":"))
    claude = shutil.which("claude") or "claude"
    cmd = (f"cd {shlex.quote(str(home.path))} && PATH={shlex.quote(os.environ.get('PATH', ''))} "
           f"{shlex.quote(claude)} -p {shlex.quote(prompt)} --permission-mode acceptEdits "
           f">> {shlex.quote(str(log))} 2>&1").replace("%", "\\%")
    line = f"{mm} {hh} * * * {cmd} {QUEUE_CRON_TAG}"
    crontab_write(rest + [line])
    print(f"Scheduled the Overnight Queue daily at {args.at} with this crontab line:\n{line}\nLog: {log}")
    if not shutil.which("claude"):
        print("note: the claude CLI is not on PATH right now, so the scheduled run will fail until it is.")


def cmd_queue(home: Home, args) -> None:
    qd = _queue_dir(home)
    jobs = sorted(qd.glob("q_*.json"))
    if args.qcmd == "add":
        for r in args.raw:
            if not Path(r).exists():
                raise SystemExit(f"Raw file not found: {r}")
        j = _queue_new(home, args.title, args.raw, args.format, args.look, args.script, args.notes)
        print(f"queued {j['id']}: {j['title']}")
    elif args.qcmd == "add-folder":
        folder = Path(args.folder)
        if not folder.is_dir():
            raise SystemExit(f"Not a folder: {folder}")
        subs = [s for s in sorted(folder.iterdir()) if s.is_dir()]
        if subs:
            for s in subs:
                media = [str(f) for f in sorted(s.iterdir()) if f.suffix.lower() in MEDIA_EXT]
                if media:
                    j = _queue_new(home, s.name, media, args.format, args.look)
                    print(f"queued {j['id']}: {j['title']} ({len(media)} files)")
        else:
            for f in sorted(folder.iterdir()):
                if f.suffix.lower() in MEDIA_EXT:
                    j = _queue_new(home, f.stem, [str(f)], args.format, args.look)
                    print(f"queued {j['id']}: {j['title']}")
    elif args.qcmd == "list":
        for jp in jobs:
            j = read_json(jp, {})
            print(f"{j['id']:<16} {j['status']:<10} {j['title']}" + (f"  error: {j['error']}" if j.get("error") else ""))
        if not jobs:
            print("Queue empty.")
    elif args.qcmd == "next":
        for jp in jobs:
            j = read_json(jp, {})
            if j.get("status") == "queued":
                j["status"] = "editing"
                write_json(jp, j)
                print(json.dumps(j, indent=2, ensure_ascii=False))
                return
        print("Nothing queued.")
    elif args.qcmd == "set":
        jp = qd / f"{args.id}.json"
        j = read_json(jp, None)
        if j is None:
            raise SystemExit(f"No queue job {args.id}")
        j["status"] = args.status
        if args.project:
            j["project"] = args.project
        if args.error:
            j["error"] = args.error
        write_json(jp, j)
        print(f"{args.id} -> {args.status}")
    elif args.qcmd == "schedule":
        _queue_schedule(home, args)


# ---------------------------------------------------------------- main
def main() -> None:
    # --home and --port work before or after the subcommand
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=argparse.SUPPRESS, help="CrewCut HOME (default ~/CrewCut or CREWCUT_HOME)")
    common.add_argument("--port", type=int, default=argparse.SUPPRESS, help="studio port (default config, or CREWCUT_PORT)")
    ap = argparse.ArgumentParser(prog="crew.py", description="CrewCut command line", parents=[common],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="See the docstring at the top of crew.py for every command.")
    sp = ap.add_subparsers(dest="cmd", required=True)

    def sub(name):
        return sp.add_parser(name, parents=[common])

    sub("setup")
    x = sub("doctor"); x.add_argument("--json", action="store_true")
    x = sub("status"); x.add_argument("--json", action="store_true")
    sub("open")
    x = sub("new"); x.add_argument("title"); x.add_argument("--format", default="reel")
    x.add_argument("--look", default="core")
    x.add_argument("--route", choices=list(ROUTES))
    x.add_argument("--raw", nargs="*"); x.add_argument("--fps", type=float); x.add_argument("--size")
    x = sub("review"); x.add_argument("project"); x.add_argument("--video"); x.add_argument("--message")
    x = sub("inbox"); x.add_argument("--json", action="store_true")
    x = sub("done"); x.add_argument("event")
    x = sub("wait"); x.add_argument("--hours", type=float, default=12.0)
    x = sub("notes"); x.add_argument("project"); x.add_argument("--all", action="store_true")
    x.add_argument("--no-composite", action="store_true"); x.add_argument("--json", action="store_true")
    x = sub("reply"); x.add_argument("project"); x.add_argument("note"); x.add_argument("text")
    x = sub("say"); x.add_argument("project"); x.add_argument("text")
    x = sub("batch-done"); x.add_argument("project")
    x = sub("log"); x.add_argument("kind"); x.add_argument("--summary", required=True)
    x.add_argument("--project"); x.add_argument("--items")
    x = sub("hooks"); x.add_argument("project"); x.add_argument("action"); x.add_argument("id"); x.add_argument("label")
    x = sub("queue"); qs = x.add_subparsers(dest="qcmd", required=True)
    y = qs.add_parser("add"); y.add_argument("title"); y.add_argument("--raw", nargs="+", required=True)
    y.add_argument("--format", default="reel"); y.add_argument("--look", default="core")
    y.add_argument("--script"); y.add_argument("--notes")
    y = qs.add_parser("add-folder"); y.add_argument("folder"); y.add_argument("--format", default="reel"); y.add_argument("--look", default="core")
    qs.add_parser("list"); qs.add_parser("next")
    y = qs.add_parser("set"); y.add_argument("id"); y.add_argument("status"); y.add_argument("--project"); y.add_argument("--error")
    y = qs.add_parser("schedule"); y.add_argument("--at"); y.add_argument("--remove", action="store_true"); y.add_argument("--status", action="store_true")
    args = ap.parse_args()
    home = Home(Path(getattr(args, "home", None) or DEFAULT_HOME).expanduser(), getattr(args, "port", None))
    fn = {"setup": cmd_setup, "doctor": cmd_doctor, "status": cmd_status, "open": cmd_open, "new": cmd_new,
          "review": cmd_review, "inbox": cmd_inbox, "done": cmd_done, "wait": cmd_wait, "notes": cmd_notes, "reply": cmd_reply,
          "say": cmd_say, "batch-done": cmd_batch_done, "log": cmd_log, "hooks": cmd_hooks, "queue": cmd_queue}[args.cmd]
    fn(home, args)


if __name__ == "__main__":
    main()
