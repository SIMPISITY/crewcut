#!/usr/bin/env python3
"""CrewCut Trend Radar: find videos breaking out in your niche.

Usage:
  python radar.py run      [--home H] [--json]
  python radar.py why <url> [--home H] [--json]
  python radar.py mine     [--home H] [--json]
  python radar.py schedule --install|--remove|--status [--every-hours N] [--home H] [--json]
  python radar.py add    <platform> <handle> [--home H] [--json]
  python radar.py remove <platform> <handle> [--home H] [--json]

HOME defaults to ~/CrewCut (or the CREWCUT_HOME environment variable). Files it reads and writes (shapes in
reference/formats.md, "Radar"):
  radar/config.json             tracked handles and settings (created with empty handle lists when missing)
  radar/latest.json             the newest run: run_at, took_s, errors, items
  radar/runs/<yyyymmddThhmmss>.json   every run, same shape
  radar/backlog.json            every outlier ever seen, once per id, with its status (new|planned|remaking|remade|skipped)
  radar/mine.json               your own posts with views, your median and remake flags

How a run works: for every tracked handle the radar lists its newest `per_handle` videos through the yt-dlp
Python API (flat listing, nothing is downloaded), takes the median views as that handle's baseline, keeps videos
with views >= min_outlier x median that are no older than lookback_days, reads single-video metadata only for
those candidates when the listing lacks a date or comment count, and sorts them by views per hour.

Platforms and handles:
  tiktok    @handle   https://www.tiktok.com/@handle
  youtube   @handle   https://www.youtube.com/@handle/shorts (config "youtube_tabs": ["shorts", "videos"] adds tabs)
  instagram handle    https://www.instagram.com/handle/reels/ (usually needs config "cookies_file")

Notifications: when a run finds new outliers and config notify.toast is on, a desktop notification is shown
(Windows toast, macOS Notification Centre through osascript, Linux notify-send when it is installed, otherwise
skipped); notify.discord_webhook (null by default) receives a short summary.
Schedule: the radar runs on your own computer. Windows: a hidden Scheduled Task "CrewCut Trend Radar" for the
current user runs `run` every N hours. macOS and Linux: one tagged line in your crontab does the same.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOCAL_TZ = datetime.now().astimezone().tzinfo  # your computer's local zone
DEFAULT_HOME = Path(os.environ.get("CREWCUT_HOME") or (Path.home() / "CrewCut")).expanduser()
PLATFORMS = ("tiktok", "youtube", "instagram")
TASK_NAME = "CrewCut Trend Radar"
CRON_TAG = "# crewcut:trend-radar"
APP_ID = "CrewCut"
IS_WIN = os.name == "nt"
SLEEP_HANDLE = 3.0      # seconds between handles
SLEEP_VIDEO = 1.5       # seconds between single-video reads
MAX_SINGLE_READS = 40   # per command, so a run never hammers a site

DEFAULT_CONFIG = {
    "niche": "",
    "handles": {"tiktok": [], "youtube": [], "instagram": []},
    "mine": {"tiktok": None, "youtube": None, "instagram": None},
    "min_outlier": 3.0,
    "lookback_days": 7,
    "per_handle": 30,
    "every_hours": 12,
    "cookies_file": None,
    "notify": {"toast": True, "discord_webhook": None},
}


# ----------------------------------------------------------------------------- console and files

def setup_console() -> None:
    if sys.stdout is None:  # pythonw (scheduled task): no console at all
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def clean(text) -> str:
    """Text for people: no em or en dashes."""
    return str(text).replace("\u2014", "-").replace("\u2013", "-")


class Out:
    def __init__(self, as_json: bool):
        self.as_json = as_json

    def say(self, msg: str = "") -> None:
        stream = sys.stderr if self.as_json else sys.stdout
        print(clean(msg), file=stream, flush=True)

    def result(self, obj: dict) -> None:
        if self.as_json:
            print(json.dumps(obj, ensure_ascii=False, indent=2), flush=True)


def now_local() -> datetime:
    return datetime.now(LOCAL_TZ).replace(microsecond=0)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(LOCAL_TZ).isoformat(timespec="seconds") if dt else None


def read_json(path: Path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} is not valid JSON ({e}). Fix or remove it and try again.")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def radar_dir(home: Path) -> Path:
    return home / "radar"


def load_config(home: Path, create: bool = True) -> tuple[dict, bool]:
    path = radar_dir(home) / "config.json"
    cfg = read_json(path, None)
    created = False
    if cfg is None:
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        if create:
            write_json(path, cfg)
            created = True
    for k, v in DEFAULT_CONFIG.items():  # fill gaps in memory only, never rewrite the user's file here
        if k not in cfg:
            cfg[k] = json.loads(json.dumps(v))
        elif isinstance(v, dict) and isinstance(cfg[k], dict):
            for k2, v2 in v.items():
                cfg[k].setdefault(k2, v2)
    return cfg, created


def fmt_n(n) -> str:
    if n is None:
        return "?"
    try:
        return f"{int(round(n)):,}"
    except Exception:
        return str(n)


# ----------------------------------------------------------------------------- handles and urls

def norm_handle(platform: str, h: str) -> str:
    h = h.strip()
    pats = {
        "tiktok": r"tiktok\.com/@([^/?#]+)",
        "youtube": r"youtube\.com/@([^/?#]+)",
        "instagram": r"instagram\.com/([^/?#]+)",
    }
    m = re.search(pats[platform], h, re.I)
    if m:
        h = m.group(1)
    h = h.strip("/").lstrip("@")
    return h if platform == "instagram" else "@" + h


def hkey(h: str | None) -> str:
    return (h or "").strip().lstrip("@").lower()


def profile_urls(platform: str, handle: str, cfg: dict) -> list[str]:
    if platform == "tiktok":
        return [f"https://www.tiktok.com/{handle}"]
    if platform == "youtube":
        tabs = cfg.get("youtube_tabs") or ["shorts"]
        return [f"https://www.youtube.com/{handle}/{tab.strip('/')}" for tab in tabs]
    return [f"https://www.instagram.com/{handle}/reels/"]


def platform_of(url: str) -> str | None:
    u = url.lower()
    if "tiktok.com" in u:
        return "tiktok"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if "instagram.com" in u:
        return "instagram"
    return None


def video_id_of(platform: str, url: str) -> str | None:
    pats = {
        "tiktok": [r"/video/(\d+)", r"/photo/(\d+)"],
        "youtube": [r"/shorts/([\w-]{6,})", r"[?&]v=([\w-]{6,})", r"youtu\.be/([\w-]{6,})", r"/live/([\w-]{6,})"],
        "instagram": [r"/(?:reel|reels|p|tv)/([\w-]+)"],
    }
    for p in pats.get(platform, []):
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


# ----------------------------------------------------------------------------- yt-dlp access

class _QuietLog:
    def __init__(self):
        self.msgs: list[str] = []

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        self.msgs.append(str(msg))

    def error(self, msg):
        self.msgs.append(str(msg))


TRANSIENT = re.compile(r"timed? ?out|temporar|\b429\b|too many requests|HTTP Error 5\d\d|connection|reset by peer|"
                       r"remote end closed|getaddrinfo|incompleteread|ssl", re.I)


def clean_err(e) -> str:
    s = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).strip()
    s = re.sub(r"^ERROR:\s*", "", s)
    s = clean(s)
    return s[:400]


def ydl_opts(cfg: dict, flat_n: int | None = None) -> dict:
    o = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noprogress": True,
        "logger": _QuietLog(),
        "socket_timeout": 20,
        "extractor_retries": 1,
        "sleep_interval_requests": 0.5,
    }
    if flat_n:
        o["extract_flat"] = "in_playlist"
        o["playlistend"] = int(flat_n)
    if cfg.get("cookies_file"):
        o["cookiefile"] = cfg["cookies_file"]
    return o


def ydl_info(url: str, opts: dict) -> tuple[dict | None, str | None]:
    """extract_info without downloading; retries once on a transient error."""
    import yt_dlp
    last = None
    for attempt in range(2):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            return info, None
        except Exception as e:  # yt-dlp raises DownloadError / ExtractorError subclasses
            last = clean_err(e)
            if attempt == 0 and TRANSIENT.search(last):
                time.sleep(6)
                continue
            break
    return None, last


def _ts_of(e: dict) -> float | None:
    for k in ("timestamp", "release_timestamp"):
        v = e.get(k)
        if isinstance(v, (int, float)) and v > 0:
            return float(v)
    d = e.get("upload_date") or e.get("release_date")
    if isinstance(d, str) and re.fullmatch(r"\d{8}", d):
        return datetime(int(d[:4]), int(d[4:6]), int(d[6:]), 12, tzinfo=timezone.utc).timestamp()
    return None


def _thumb_of(e: dict) -> str | None:
    if e.get("thumbnail"):
        return e["thumbnail"]
    th = e.get("thumbnails") or []
    for t in reversed(th):
        if isinstance(t, dict) and t.get("url"):
            return t["url"]
    return None


def _num(v):
    return int(v) if isinstance(v, (int, float)) else None


def norm_entry(platform: str, handle: str, e: dict) -> dict | None:
    vid = e.get("id")
    if not vid:
        return None
    url = e.get("webpage_url") or e.get("url") or ""
    if not str(url).startswith("http"):
        if platform == "youtube":
            url = f"https://www.youtube.com/shorts/{vid}"
        elif platform == "tiktok":
            url = f"https://www.tiktok.com/{handle}/video/{vid}"
        else:
            url = f"https://www.instagram.com/reel/{vid}/"
    title = e.get("title") or e.get("description") or ""
    desc = e.get("description") or ""
    if str(title).endswith("...") and len(desc) > len(title) - 3:
        title = desc  # TikTok shortens titles; the description holds the full caption
    return {
        "vid": str(vid), "url": url, "title": str(title).strip()[:300], "thumb": _thumb_of(e), "ts": _ts_of(e),
        "views": _num(e.get("view_count")), "comments": _num(e.get("comment_count")), "likes": _num(e.get("like_count")),
    }


def refresh_from_full(entry: dict, full: dict) -> None:
    for k_in, k_out in (("view_count", "views"), ("comment_count", "comments"), ("like_count", "likes")):
        v = _num(full.get(k_in))
        if v is not None:
            entry[k_out] = v
    ts = _ts_of(full)
    if ts:
        entry["ts"] = ts
    if full.get("title") and not entry.get("title"):
        entry["title"] = str(full["title"]).strip()[:300]
    if _thumb_of(full):
        entry["thumb"] = entry.get("thumb") or _thumb_of(full)


def list_handle(platform: str, handle: str, cfg: dict, n: int) -> tuple[list[dict], str | None]:
    entries: dict[str, dict] = {}
    errs = []
    for i, url in enumerate(profile_urls(platform, handle, cfg)):
        if i:
            time.sleep(SLEEP_VIDEO)
        info, err = ydl_info(url, ydl_opts(cfg, flat_n=n))
        if err:
            errs.append(err)
            continue
        raw = (info or {}).get("entries") or []
        for pos, e in enumerate(list(raw)[:n]):
            if not isinstance(e, dict):
                continue
            ne = norm_entry(platform, handle, e)
            if ne and ne["vid"] not in entries:
                ne["tab"], ne["pos"] = i, pos
                entries[ne["vid"]] = ne
    err = None
    if errs and not entries:
        err = errs[0]
    elif not entries:
        err = "the listing came back empty (private account, no posts, or the site blocked the request)"
    if err and platform == "instagram":
        err = ("instagram needs a cookies file (Setup)" if not cfg.get("cookies_file")
               else f"instagram listing failed even with the cookies file: {err}")
    return list(entries.values()), err


# ----------------------------------------------------------------------------- notify

TOAST_PS = r"""
$ErrorActionPreference = 'Stop'
$id = $env:CC_APP_ID
$k = 'HKCU:\Software\Classes\AppUserModelId\' + $id
if (-not (Test-Path $k)) {
  New-Item -Path $k -Force | Out-Null
  New-ItemProperty -Path $k -Name DisplayName -Value $id -PropertyType String -Force | Out-Null
}
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$t = [System.Security.SecurityElement]::Escape($env:CC_TOAST_TITLE)
$b = [System.Security.SecurityElement]::Escape($env:CC_TOAST_BODY)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$t</text><text>$b</text></binding></visual></toast>")
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show($toast)
"""


def run_ps(script: str, env_extra: dict | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update({k: str(v) for k, v in (env_extra or {}).items()})
    enc = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=env, creationflags=flags)


def _applescript_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def notify_desktop(title: str, body: str) -> tuple[bool, str | None]:
    """Desktop notification on any system. Returns (shown, error); (False, None) means skipped (no notifier)."""
    title, body = clean(title)[:120], clean(body)[:240]
    try:
        if IS_WIN:
            r = run_ps(TOAST_PS, {"CC_APP_ID": APP_ID, "CC_TOAST_TITLE": title, "CC_TOAST_BODY": body}, timeout=30)
        elif sys.platform == "darwin":
            if not shutil.which("osascript"):
                return False, None
            script = f"display notification {_applescript_str(body)} with title {_applescript_str(title)}"
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=30)
        else:
            ns = shutil.which("notify-send")
            if not ns:
                return False, None  # no notifier on this Linux desktop: skip silently
            r = subprocess.run([ns, f"--app-name={APP_ID}", title, body], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return False, clean_err(r.stderr or r.stdout or f"exit {r.returncode}")
        return True, None
    except Exception as e:
        return False, clean_err(e)


def discord(webhook: str, text: str) -> str | None:
    try:
        data = json.dumps({"content": clean(text)[:1900]}).encode("utf-8")
        req = urllib.request.Request(webhook, data=data, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "CrewCut-Radar/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()
        return None
    except Exception as e:
        return clean_err(e)


# ----------------------------------------------------------------------------- run

def cmd_run(args, out: Out) -> int:
    home = Path(args.home)
    rdir = radar_dir(home)
    cfg, created = load_config(home)
    if created:
        out.say(f"No radar config found, so I created a default one at {rdir / 'config.json'} (no handles yet).")
    tracked = [(p, h) for p in PLATFORMS for h in (cfg["handles"].get(p) or [])]
    if not tracked:
        out.say("No handles are tracked yet. Add one with: python radar.py add tiktok @someone")
        out.result({"ok": True, "config_created": created, "tracked": 0, "run": None})
        return 0

    t0 = time.time()
    run_at = now_local()
    min_out = float(cfg.get("min_outlier") or 3.0)
    lookback_h = float(cfg.get("lookback_days") or 7) * 24
    per = int(cfg.get("per_handle") or 30)
    items, errors, stats = [], [], []
    single_reads = 0

    out.say(f"Trend Radar: {len(tracked)} handle(s), newest {per} videos each, outlier at {min_out:g}x the median, "
            f"last {cfg.get('lookback_days')} days.")
    for n_h, (platform, handle) in enumerate(tracked):
        if n_h:
            time.sleep(SLEEP_HANDLE)
        out.say(f"  {platform} {handle}: listing...")
        entries, err = list_handle(platform, handle, cfg, per)
        st = {"platform": platform, "handle": handle, "listed": len(entries), "median_views": None,
              "candidates": 0, "kept": 0, "error": err}
        stats.append(st)
        if err:
            errors.append({"platform": platform, "handle": handle, "error": err})
            out.say(f"  {platform} {handle}: error: {err}")
            continue
        views = [e["views"] for e in entries if e["views"] is not None]
        if len(views) < 3:
            msg = f"only {len(views)} listed videos have view counts, too few for a baseline"
            st["error"] = msg
            errors.append({"platform": platform, "handle": handle, "error": msg})
            out.say(f"  {platform} {handle}: {msg}")
            continue
        med = float(statistics.median(views))
        base = max(med, 1.0)
        st["median_views"] = int(round(med))
        cands = [e for e in entries if e["views"] is not None and e["views"] >= min_out * base]
        st["candidates"] = len(cands)
        now_ts = time.time()
        old_tabs = set()  # YouTube tabs list newest first (no pinned posts): past one old video, the rest are older
        for c in cands:
            if platform == "youtube" and c.get("tab") in old_tabs:
                continue
            if c["ts"] and (now_ts - c["ts"]) / 3600 > lookback_h:
                if platform == "youtube":
                    old_tabs.add(c.get("tab"))
                continue  # already known to be too old: no extra request
            if (c["ts"] is None or c["comments"] is None) and single_reads < MAX_SINGLE_READS:
                time.sleep(SLEEP_VIDEO)
                single_reads += 1
                full, ferr = ydl_info(c["url"], ydl_opts(cfg))
                if full:
                    refresh_from_full(c, full)
                elif c["ts"] is None:
                    errors.append({"platform": platform, "handle": handle,
                                   "error": f"could not read the date of {c['url']}: {ferr}"})
            if c["ts"] is None:
                continue
            age_h = max((now_ts - c["ts"]) / 3600, 0.0)
            if age_h > lookback_h:
                if platform == "youtube":
                    old_tabs.add(c.get("tab"))
                continue
            outlier = c["views"] / base
            if outlier < min_out:
                continue
            items.append({
                "id": f"{platform}:{c['vid']}",
                "platform": platform, "handle": handle, "url": c["url"], "title": c["title"],
                "thumb": c["thumb"], "posted_at": iso(datetime.fromtimestamp(c["ts"], LOCAL_TZ)), "age_h": round(age_h, 1),
                "views": c["views"], "comments": c["comments"], "likes": c["likes"],
                "views_per_h": int(round(c["views"] / max(age_h, 1.0))),
                "comments_per_h": (int(round(c["comments"] / max(age_h, 1.0))) if c["comments"] is not None else None),
                "median_views": int(round(med)), "outlier": round(outlier, 1),
            })
            st["kept"] += 1
        out.say(f"  {platform} {handle}: {len(entries)} listed, median {fmt_n(med)} views, "
                f"{st['candidates']} at {min_out:g}x or more, {st['kept']} recent enough")

    items.sort(key=lambda x: x["views_per_h"], reverse=True)
    doc = {"run_at": iso(run_at), "took_s": round(time.time() - t0, 1), "errors": errors, "items": items}
    stamp = run_at.strftime("%Y%m%dT%H%M%S")
    run_file = rdir / "runs" / f"{stamp}.json"
    write_json(run_file, doc)
    write_json(rdir / "latest.json", doc)

    # backlog: every outlier once by id; status never changed, numbers refreshed
    bl_path = rdir / "backlog.json"
    bl = read_json(bl_path, {"items": []})
    bl.setdefault("items", [])
    by_id = {it.get("id"): it for it in bl["items"]}
    new_ids = []
    refresh_keys = ("url", "title", "thumb", "posted_at", "age_h", "views", "comments", "likes",
                    "views_per_h", "comments_per_h", "median_views", "outlier")
    for it in items:
        old = by_id.get(it["id"])
        if old is not None:
            for k in refresh_keys:
                old[k] = it[k]
        else:
            rec = dict(it)
            rec.update({"status": "new", "planned_for": None, "remake_project": None, "added": iso(run_at)})
            bl["items"].append(rec)
            new_ids.append(it["id"])
    write_json(bl_path, bl)

    notes = []
    if new_ids:
        top = next(i for i in items if i["id"] in new_ids)
        summary = (f"{len(new_ids)} new outlier(s). Top: {top['handle']} {top['outlier']:g}x median, "
                   f"{fmt_n(top['views_per_h'])} views/h: {top['title'][:80]}")
        notify = cfg.get("notify") or {}
        if notify.get("toast"):
            shown, terr = notify_desktop("Trend Radar", summary)
            if shown or terr:
                notes.append("notification shown" if shown else f"notification failed: {terr}")
        if notify.get("discord_webhook"):
            derr = discord(notify["discord_webhook"], f"CrewCut Trend Radar: {summary}\n{top['url']}")
            notes.append("discord sent" if not derr else f"discord failed: {derr}")

    out.say("")
    out.say(f"Run {doc['run_at']} took {doc['took_s']} s: {len(items)} outlier(s), {len(new_ids)} new, "
            f"{len(errors)} error(s).")
    for n, it in enumerate(items[:10], 1):
        out.say(f"  {n}. {it['platform']} {it['handle']}  {it['outlier']:g}x median ({fmt_n(it['views'])} views, "
                f"{it['age_h']:g} h old, {fmt_n(it['views_per_h'])}/h)  {it['title'][:70]}")
        out.say(f"     {it['url']}")
    for n in notes:
        out.say(f"  {n}")
    out.say(f"Saved {rdir / 'latest.json'}, {run_file.name} in runs, backlog.json ({len(bl['items'])} item(s)).")
    out.result({"ok": True, "config_created": created, "run": doc, "new_ids": new_ids, "handles": stats,
                "notify": notes, "files": {"latest": str(rdir / "latest.json"), "run": str(run_file),
                                           "backlog": str(bl_path)}})
    return 0


# ----------------------------------------------------------------------------- why

def cmd_why(args, out: Out) -> int:
    home = Path(args.home)
    rdir = radar_dir(home)
    cfg, _ = load_config(home, create=False)
    url = args.url.strip()
    platform = platform_of(url)
    reasons: list[str] = []
    res = {"url": url, "platform": platform, "verdict": None, "reasons": reasons, "numbers": {}}

    def done(verdict):
        res["verdict"] = verdict
        for r in reasons:
            out.say(r)
        out.result(res)
        return 0

    if not platform:
        reasons.append("The radar only watches TikTok, YouTube and Instagram, and this link is none of those.")
        return done("unsupported")
    vid = video_id_of(platform, url)
    latest = read_json(rdir / "latest.json", {"items": [], "errors": []})
    for rank, it in enumerate(latest.get("items") or [], 1):
        if (vid and it.get("id") == f"{platform}:{vid}") or it.get("url") == url:
            res["numbers"] = {k: it.get(k) for k in ("views", "median_views", "outlier", "age_h", "views_per_h",
                                                       "comments", "comments_per_h")}
            reasons.append(f"It is in the radar: rank {rank} of {len(latest['items'])} in the run of {latest.get('run_at')}.")
            reasons.append(f"{it['handle']} on {platform}: {fmt_n(it['views'])} views against a median of "
                           f"{fmt_n(it['median_views'])}, so {it['outlier']:g}x (the bar is {cfg['min_outlier']:g}x); "
                           f"{it['age_h']:g} h old, {fmt_n(it['views_per_h'])} views per hour"
                           + (f", {fmt_n(it['comments_per_h'])} comments per hour." if it.get('comments_per_h') is not None else "."))
            return done("in")

    out.say("Not in the latest run. Reading the video and its handle (no download)...")
    info, err = ydl_info(url, ydl_opts(cfg))
    cand_handles = []
    m = re.search(r"tiktok\.com/(@[^/?#]+)", url)
    if m:
        cand_handles.append(m.group(1))
    if info:
        for k in ("uploader_id", "uploader", "channel", "channel_handle", "creator"):
            if info.get(k):
                cand_handles.append(str(info[k]))
        m = re.search(r"youtube\.com/(@[^/?#]+)", str(info.get("uploader_url") or info.get("channel_url") or ""))
        if m:
            cand_handles.append(m.group(1))
        vid = vid or info.get("id")
    tracked = {hkey(h): h for h in (cfg["handles"].get(platform) or [])}
    handle = next((tracked[hkey(c)] for c in cand_handles if hkey(c) in tracked), None)
    if not info and not handle:
        reasons.append(f"I could not read that video: {err}")
        return done("fetch_error")
    if not handle:
        who = cand_handles[0] if cand_handles else "its account"
        reasons.append(f"Its account ({who}) is not tracked on {platform}, so the radar never looks at it.")
        reasons.append(f"Track it with: python radar.py add {platform} {norm_handle(platform, who)}")
        return done("not_tracked")
    for e in latest.get("errors") or []:
        if e.get("platform") == platform and hkey(e.get("handle")) == hkey(handle):
            reasons.append(f"The last run ({latest.get('run_at')}) could not list {handle}: {e.get('error')}")

    per = int(cfg.get("per_handle") or 30)
    entries, lerr = list_handle(platform, handle, cfg, per)
    if lerr:
        reasons.append(f"Listing {handle} fails right now: {lerr}. Without the listing there is no baseline.")
        return done("fetch_error")
    views = [e["views"] for e in entries if e["views"] is not None]
    if len(views) < 3:
        reasons.append(f"Only {len(views)} of {handle}'s listed videos have view counts, too few for a baseline.")
        return done("fetch_error")
    med = float(statistics.median(views))
    base = max(med, 1.0)
    mine_e = next((e for e in entries if e["vid"] == str(vid)), None)
    v_views = _num((info or {}).get("view_count"))
    if v_views is None and mine_e:
        v_views = mine_e["views"]
    ts = _ts_of(info or {}) or (mine_e or {}).get("ts")
    min_out = float(cfg.get("min_outlier") or 3.0)
    lookback_h = float(cfg.get("lookback_days") or 7) * 24
    age_h = (time.time() - ts) / 3600 if ts else None
    need = min_out * base
    res["numbers"] = {"views": v_views, "median_views": int(round(med)), "outlier": round((v_views or 0) / base, 2),
                      "needed_views": int(round(need)), "min_outlier": min_out,
                      "age_h": round(age_h, 1) if age_h is not None else None, "lookback_h": lookback_h,
                      "listed": len(entries), "in_listing": bool(mine_e)}
    reasons.append(f"{handle} is tracked on {platform}. Its newest {len(entries)} videos have a median of "
                   f"{fmt_n(med)} views.")
    verdict = None
    if v_views is not None:
        x = v_views / base
        if v_views < need:
            reasons.append(f"This video has {fmt_n(v_views)} views, {x:.1f}x the median. It needs {min_out:g}x, "
                           f"which is {fmt_n(need)} views, so it is not an outlier (yet).")
            verdict = "below_outlier"
        else:
            reasons.append(f"This video has {fmt_n(v_views)} views, {x:.1f}x the median, above the {min_out:g}x bar.")
    else:
        reasons.append("Its view count is hidden, so it cannot be compared with the median.")
        verdict = verdict or "fetch_error"
    if age_h is not None and age_h > lookback_h:
        reasons.append(f"It was posted {age_h / 24:.1f} days ago; the radar only keeps the last "
                       f"{cfg.get('lookback_days')} days.")
        verdict = verdict or "too_old"
    elif age_h is None:
        reasons.append("Its posting date could not be read, so its age is unknown.")
        verdict = verdict or "fetch_error"
    if not mine_e:
        reasons.append(f"It is not among {handle}'s newest {per} videos, and the radar only reads those "
                       f"(raise per_handle in the config to look further back).")
        verdict = verdict or "not_listed"
    if verdict is None:
        reasons.append(f"It qualifies now but was not in the last run ({latest.get('run_at') or 'no run yet'}), "
                       f"so it broke out since then. The next run will list it.")
        verdict = "qualifies_next_run"
    return done(verdict)


# ----------------------------------------------------------------------------- mine

def _norm_title(t: str) -> str:
    t = re.sub(r"#\w+", " ", (t or "").lower())
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _titles_match(a: str, b: str) -> bool:
    a, b = _norm_title(a), _norm_title(b)
    if not a or not b:
        return False
    if a == b or (min(len(a), len(b)) >= 12 and (a in b or b in a)):
        return True
    wa, wb = set(a.split()), set(b.split())
    return len(wa) >= 3 and len(wb) >= 3 and len(wa & wb) / len(wa | wb) >= 0.6


def cmd_mine(args, out: Out) -> int:
    home = Path(args.home)
    rdir = radar_dir(home)
    cfg, created = load_config(home)
    if created:
        out.say(f"No radar config found, so I created a default one at {rdir / 'config.json'}.")
    mine_cfg = cfg.get("mine") or {}
    wanted = []
    for p in PLATFORMS:
        v = mine_cfg.get(p)
        for h in ([v] if isinstance(v, str) else (v or [])):
            if h:
                wanted.append((p, norm_handle(p, h)))
    if not wanted:
        out.say('No own handles set. Put them in radar/config.json under "mine", e.g. "youtube": "@yourchannel".')
        out.result({"ok": True, "posts": 0, "file": None})
        return 0
    prev = read_json(rdir / "mine.json", {"posts": []})
    prev_by_id = {p.get("id"): p for p in prev.get("posts") or []}
    remade = [it for it in read_json(rdir / "backlog.json", {"items": []}).get("items") or []
              if it.get("status") == "remade"]
    per = int(cfg.get("per_handle") or 30)
    posts, errors, medians = [], [], {}
    reads = 0
    for n_h, (p, h) in enumerate(wanted):
        if n_h:
            time.sleep(SLEEP_HANDLE)
        out.say(f"  {p} {h}: listing...")
        entries, err = list_handle(p, h, cfg, per)
        if err:
            errors.append({"platform": p, "handle": h, "error": err})
            out.say(f"  {p} {h}: error: {err}")
            continue
        views = [e["views"] for e in entries if e["views"] is not None]
        med = float(statistics.median(views)) if views else 0.0
        medians[f"{p}:{h}"] = int(round(med))
        for e in entries:
            pid = f"{p}:{e['vid']}"
            old = prev_by_id.get(pid) or {}
            if e["ts"] is None and old.get("posted_at"):
                e["ts"] = datetime.fromisoformat(old["posted_at"]).timestamp()
            flat_has_comments = e["comments"] is not None
            if not flat_has_comments and old.get("comments") is not None:
                e["comments"] = old["comments"]
            young = e["ts"] is None or (time.time() - e["ts"]) < 14 * 86400
            # read single-video metadata only when the listing lacks it; young posts are re-read for fresh comments
            need = e["ts"] is None or (not flat_has_comments and (not old or young))
            if need and reads < MAX_SINGLE_READS:
                time.sleep(SLEEP_VIDEO)
                reads += 1
                full, _ = ydl_info(e["url"], ydl_opts(cfg))
                if full:
                    refresh_from_full(e, full)
            remake = any(e["url"] == it.get("url") or e["url"] == it.get("remake_url")
                         or _titles_match(e["title"], it.get("title", "")) for it in remade)
            posts.append({"id": pid, "platform": p, "handle": h, "url": e["url"], "title": e["title"],
                          "posted_at": iso(datetime.fromtimestamp(e["ts"], LOCAL_TZ)) if e["ts"] else None,
                          "views": e["views"], "comments": e["comments"],
                          "x": round(e["views"] / med, 2) if (e["views"] is not None and med > 0) else None,
                          "remake": bool(remake)})
        out.say(f"  {p} {h}: {len(entries)} posts, median {fmt_n(med)} views")
    posts.sort(key=lambda x: x["posted_at"] or "", reverse=True)
    doc = {"updated": iso(now_local()), "handles": {p: h for p, h in wanted}, "median_views": medians,
           "errors": errors, "posts": posts}
    write_json(rdir / "mine.json", doc)
    best = sorted([x for x in posts if x["x"] is not None], key=lambda x: x["x"], reverse=True)[:3]
    for b in best:
        out.say(f"  best: {b['x']:g}x your median, {fmt_n(b['views'])} views{' (remake)' if b['remake'] else ''}: "
                f"{b['title'][:70]}")
    out.say(f"Saved {rdir / 'mine.json'}: {len(posts)} post(s), {sum(1 for x in posts if x['remake'])} remake(s), "
            f"{len(errors)} error(s).")
    out.result({"ok": True, "file": str(rdir / "mine.json"), "mine": doc})
    return 0


# ----------------------------------------------------------------------------- schedule

PS_INSTALL = r"""
$ErrorActionPreference = 'Stop'
$a = New-ScheduledTaskAction -Execute $env:CC_EXE -Argument $env:CC_ARGS -WorkingDirectory $env:CC_WD
$t = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(2)) -RepetitionInterval (New-TimeSpan -Hours ([int]$env:CC_EVERY))
$s = New-ScheduledTaskSettingsSet -Hidden -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
$p = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $env:CC_TASK -Action $a -Trigger $t -Settings $s -Principal $p -Description 'CrewCut Trend Radar: lists the tracked handles and writes radar/latest.json. Nothing is downloaded.' -Force | Out-Null
'installed'
"""

PS_REMOVE = r"""
$ErrorActionPreference = 'Stop'
$t = Get-ScheduledTask -TaskName $env:CC_TASK -ErrorAction SilentlyContinue
if (-not $t) { 'absent'; exit 0 }
Unregister-ScheduledTask -TaskName $env:CC_TASK -Confirm:$false
'removed'
"""

PS_STATUS = r"""
$ErrorActionPreference = 'Stop'
$t = Get-ScheduledTask -TaskName $env:CC_TASK -ErrorAction SilentlyContinue
if (-not $t) { '{"installed": false}'; exit 0 }
$i = Get-ScheduledTaskInfo -TaskName $env:CC_TASK
function D($d) { if ($d -and $d.Year -gt 2000) { $d.ToString('yyyy-MM-ddTHH:mm:ssK') } else { $null } }
$trg = $t.Triggers | Select-Object -First 1
[pscustomobject]@{
  installed = $true
  state = [string]$t.State
  last_run = D $i.LastRunTime
  next_run = D $i.NextRunTime
  last_result = $i.LastTaskResult
  execute = $t.Actions[0].Execute
  arguments = $t.Actions[0].Arguments
  interval = [string]$trg.Repetition.Interval
  hidden = [bool]$t.Settings.Hidden
} | ConvertTo-Json -Compress
"""


def _iso_hours(interval: str | None) -> float | None:
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", interval or "")
    if not m or not interval:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 24 + h + mi / 60 + s / 3600


def _crontab_lines() -> list[str]:
    if not shutil.which("crontab"):
        raise SystemExit("crontab is not available on this system, so the radar cannot be scheduled here.")
    r = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return r.stdout.splitlines() if r.returncode == 0 else []  # no crontab yet: empty


def _crontab_write(lines: list[str]) -> None:
    text = ("\n".join(lines).rstrip("\n") + "\n") if lines else ""
    r = subprocess.run(["crontab", "-"], input=text, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"crontab could not be written: {(r.stderr or r.stdout).strip()}")


def cron_when(every: int) -> str:
    """Every N hours as a cron schedule (N under 24: on the hour; 24 or more: daily at 06:00 every N/24 days)."""
    if every < 24:
        return f"0 */{every} * * *"
    days = max(1, round(every / 24))
    return "0 6 * * *" if days == 1 else f"0 6 */{days} * *"


def cmd_schedule_cron(args, out: Out, home: Path) -> int:
    lines = _crontab_lines()
    mine = [ln for ln in lines if CRON_TAG in ln]
    rest = [ln for ln in lines if CRON_TAG not in ln]
    if args.status:
        if mine:
            out.say(f'"{TASK_NAME}" is installed in your crontab:')
            for ln in mine:
                out.say(f"  {ln}")
        else:
            out.say(f'"{TASK_NAME}" is not installed. Install it with: python radar.py schedule --install')
        out.result({"ok": True, "task": TASK_NAME, "status": {"installed": bool(mine), "lines": mine}})
        return 0
    if args.remove:
        _crontab_write(rest)
        out.say(f'Removed "{TASK_NAME}" ({len(mine)} crontab line(s)).' if mine else f'"{TASK_NAME}" was not installed.')
        out.result({"ok": True, "task": TASK_NAME, "result": "removed" if mine else "absent"})
        return 0
    cfg, _ = load_config(home)
    every = int(args.every_hours or cfg.get("every_hours") or 12)
    if every < 1:
        raise SystemExit("--every-hours must be 1 or more.")
    script = Path(__file__).resolve()
    log = radar_dir(home) / "radar.log"
    cmd = (f"PATH={shlex.quote(os.environ.get('PATH', ''))} {shlex.quote(sys.executable)} {shlex.quote(str(script))} "
           f"run --home {shlex.quote(str(home))} >> {shlex.quote(str(log))} 2>&1").replace("%", "\\%")
    line = f"{cron_when(every)} {cmd} {CRON_TAG}"
    _crontab_write(rest + [line])
    out.say(f'Installed "{TASK_NAME}" in your crontab: every {every} h, for this user only. Log: {log}')
    out.say(f"  {line}")
    out.result({"ok": True, "task": TASK_NAME, "every_hours": every, "crontab_line": line})
    return 0


def cmd_schedule(args, out: Out) -> int:
    home = Path(args.home)
    if not IS_WIN:
        return cmd_schedule_cron(args, out, home)
    env = {"CC_TASK": TASK_NAME}
    if args.status:
        r = run_ps(PS_STATUS, env)
        if r.returncode != 0:
            out.say(f"Could not read the task: {clean_err(r.stderr)}")
            out.result({"ok": False, "error": clean_err(r.stderr)})
            return 1
        st = json.loads((r.stdout or "").strip().splitlines()[-1])
        if not st.get("installed"):
            out.say(f'The scheduled task "{TASK_NAME}" is not installed. Install it with: '
                    f"python radar.py schedule --install --home \"{home}\"")
        else:
            hrs = _iso_hours(st.get("interval"))
            st["every_hours"] = hrs
            out.say(f'"{TASK_NAME}" is installed ({st.get("state")}), every {hrs:g} h, hidden: {st.get("hidden")}.'
                    if hrs else f'"{TASK_NAME}" is installed ({st.get("state")}).')
            out.say(f"  last run {st.get('last_run') or 'never'} (result {st.get('last_result')}), "
                    f"next run {st.get('next_run') or 'not planned'}")
            out.say(f"  runs: {st.get('execute')} {st.get('arguments')}")
        out.result({"ok": True, "task": TASK_NAME, "status": st})
        return 0
    if args.remove:
        r = run_ps(PS_REMOVE, env)
        if r.returncode != 0:
            out.say(f"Could not remove the task: {clean_err(r.stderr)}")
            out.result({"ok": False, "error": clean_err(r.stderr)})
            return 1
        state = (r.stdout or "").strip().splitlines()[-1] if r.stdout.strip() else "?"
        out.say(f'Removed "{TASK_NAME}".' if state == "removed" else f'"{TASK_NAME}" was not installed.')
        out.result({"ok": True, "task": TASK_NAME, "result": state})
        return 0
    # install
    cfg, _ = load_config(home)
    every = int(args.every_hours or cfg.get("every_hours") or 12)
    if every < 1:
        raise SystemExit("--every-hours must be 1 or more.")
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    exe = pyw if pyw.exists() else exe
    script = Path(__file__).resolve()
    env.update({"CC_EXE": str(exe), "CC_ARGS": f'"{script}" run --home "{home}"', "CC_WD": str(script.parent),
                "CC_EVERY": every})
    r = run_ps(PS_INSTALL, env)
    if r.returncode != 0:
        out.say(f"Could not install the task: {clean_err(r.stderr)}")
        out.result({"ok": False, "error": clean_err(r.stderr)})
        return 1
    out.say(f'Installed "{TASK_NAME}": every {every} h, first run in about 2 minutes, hidden, for this user only.')
    out.say(f"  runs: {exe} {env['CC_ARGS']}")
    out.result({"ok": True, "task": TASK_NAME, "every_hours": every, "execute": str(exe), "arguments": env["CC_ARGS"]})
    return 0


# ----------------------------------------------------------------------------- add / remove

def cmd_edit(args, out: Out, add: bool) -> int:
    home = Path(args.home)
    platform = args.platform.lower().strip()
    if platform not in PLATFORMS:
        raise SystemExit(f"Platform must be one of: {', '.join(PLATFORMS)}.")
    cfg, created = load_config(home)
    path = radar_dir(home) / "config.json"
    raw = read_json(path, cfg)  # edit the file as it is (no default keys added)
    raw.setdefault("handles", {}).setdefault(platform, [])
    lst = raw["handles"][platform] or []
    h = norm_handle(platform, args.handle)
    keys = [hkey(x) for x in lst]
    if add:
        if hkey(h) in keys:
            msg = f"{h} is already tracked on {platform}."
            changed = False
        else:
            lst.append(h)
            msg = f"Now tracking {h} on {platform} ({len(lst)} {platform} handle(s))."
            changed = True
    else:
        if hkey(h) in keys:
            lst.pop(keys.index(hkey(h)))
            msg = f"Stopped tracking {h} on {platform}."
            changed = True
        else:
            msg = f"{h} was not tracked on {platform}."
            changed = False
    raw["handles"][platform] = lst
    if changed or created:
        write_json(path, raw)
    if created:
        out.say(f"Created {path}.")
    out.say(msg)
    out.result({"ok": True, "changed": changed, "platform": platform, "handle": h, "handles": raw["handles"]})
    return 0


# ----------------------------------------------------------------------------- main

def main(argv=None) -> int:
    setup_console()
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=str(DEFAULT_HOME), help="CrewCut HOME folder (default ~/CrewCut)")
    common.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    ap = argparse.ArgumentParser(description="CrewCut Trend Radar", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("Usage:")[1].split("HOME defaults")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", parents=[common], help="list tracked handles and write radar/latest.json")
    w = sub.add_parser("why", parents=[common], help="explain why a video is or is not in the radar")
    w.add_argument("url")
    sub.add_parser("mine", parents=[common], help="refresh radar/mine.json from config.mine")
    s = sub.add_parser("schedule", parents=[common], help="run the radar every N hours (Task Scheduler or crontab)")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--install", action="store_true")
    g.add_argument("--remove", action="store_true")
    g.add_argument("--status", action="store_true")
    s.add_argument("--every-hours", type=int, default=None)
    for name in ("add", "remove"):
        e = sub.add_parser(name, parents=[common], help=f"{name} a tracked handle")
        e.add_argument("platform", help="tiktok | youtube | instagram")
        e.add_argument("handle")
    args = ap.parse_args(argv)
    out = Out(args.json)
    try:
        if args.cmd == "run":
            return cmd_run(args, out)
        if args.cmd == "why":
            return cmd_why(args, out)
        if args.cmd == "mine":
            return cmd_mine(args, out)
        if args.cmd == "schedule":
            return cmd_schedule(args, out)
        if args.cmd in ("add", "remove"):
            return cmd_edit(args, out, add=(args.cmd == "add"))
    except SystemExit:
        raise
    except KeyboardInterrupt:
        out.say("Stopped.")
        return 130
    except Exception as e:
        out.say(f"Error: {clean_err(e)}")
        out.result({"ok": False, "error": clean_err(e)})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
