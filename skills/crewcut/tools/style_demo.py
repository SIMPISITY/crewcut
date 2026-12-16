#!/usr/bin/env python3
"""style_demo.py: render a CrewCut style's demo on the shared demo backdrop.

Usage:
  python style_demo.py <style-id | style folder> [--quality looks|draft] [--frames 0.4,1.2,2.0]
                       [--work DIR] [--no-render] [--no-check] [--json]

What it does:
  1. Finds the style: a folder path, else HOME/library/styles/<id>, else ENGINE/starter-kit/styles/<id>
     (HOME is ~/CrewCut or CREWCUT_HOME).
  2. Builds a throwaway HyperFrames project (default <system temp>/crewcut-style-demo/<id>) from
     starter-kit/styles/_demo (hyperframes.json, compositions/backdrop.html, assets/) plus the style:
     block.html -> compositions/<id>.html, camera.js -> assets/camera/<id>.js, the style's assets/ merged in.
  3. Writes index.html from the "demo" object in style.json:
       mode     "overlay" (default): the backdrop footage pieces in a camera wrapper (#cam), the block on top
                "scene"   (default for kind camera): the block is the whole picture (it mounts the backdrop itself)
       duration seconds (3 to 6)
       footage  [{"start", "duration", "values"}]  backdrop pieces for overlay mode (cuts = several pieces)
       mount    {"start", "duration", "values"}    the block's host slot and variable values
       with     [{"style", "start", "duration", "values"}]  other styles mounted on top (e.g. a graphic landing)
       camera   [{"style", "call", "at", "opts"}]  camera.js moves applied to #cam (overlay mode)
       thumb_at seconds for thumb.jpg;  frames_at  seconds for review PNGs
     plus a small "your footage" label at the bottom.
  4. Runs lint and check --json, renders demo.mp4 into the style folder (1080x1920, 30 fps),
     verifies its ffprobe duration, writes thumb.jpg (540x960) and review PNGs (<work>/frames).

HyperFrames always runs pinned with telemetry off: npx -y hyperframes@<ENGINE/HF_VERSION> <command>, with --offline
when that version is already in the npx cache (and online again if npm cannot use the cache).
Exit code 0 when lint and check have no errors, the render exists and its duration matches.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
STARTER = ENGINE / "starter-kit" / "styles"
DEMO = STARTER / "_demo"
HOME_LIB = Path(os.environ.get("CREWCUT_HOME") or (Path.home() / "CrewCut")).expanduser() / "library" / "styles"
HF_VERSION = (ENGINE / "HF_VERSION").read_text(encoding="utf-8").strip() if (ENGINE / "HF_VERSION").exists() else "0.9.102"
NPM_FAILURE = re.compile(r"ENOTCACHED|only-if-cached|npm (ERR!|error)", re.I)
W, H, FPS = 1080, 1920, 30
MARKER = ".style-demo-build"


def find_style(ref: str) -> Path:
    p = Path(ref)
    if p.is_dir() and (p / "style.json").exists():
        return p.resolve()
    for base in (HOME_LIB, STARTER):
        cand = base / ref
        if (cand / "style.json").exists():
            return cand.resolve()
    raise SystemExit(f"style not found: {ref} (looked in {HOME_LIB} and {STARTER})")


def npx() -> str:
    exe = shutil.which("npx") or shutil.which("npx.cmd")
    if not exe:
        raise SystemExit("npx not found (Node.js is needed for HyperFrames)")
    return exe


def hf_env() -> dict:
    env = dict(os.environ)
    env["HYPERFRAMES_NO_TELEMETRY"] = "1"
    env["DO_NOT_TRACK"] = "1"
    return env


def hf_cached() -> bool:
    """True when the pinned HF_VERSION is already in the npx cache (then --offline works)."""
    bases = [os.environ.get("npm_config_cache") or os.environ.get("NPM_CONFIG_CACHE")]
    if os.name == "nt":
        bases.append(str(Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "npm-cache"))
    bases.append(str(Path.home() / ".npm"))
    for base in filter(None, bases):
        for pj in Path(base).glob("_npx/*/node_modules/hyperframes/package.json"):
            try:
                if json.loads(pj.read_text(encoding="utf-8")).get("version") == HF_VERSION:
                    return True
            except (OSError, ValueError):
                continue
    return False


def run_hf(args: list[str], cwd: Path, timeout: int = 900) -> subprocess.CompletedProcess:
    offline = hf_cached()

    def once(off: bool) -> subprocess.CompletedProcess:
        return subprocess.run(
            [npx(), *(["--offline"] if off else []), "-y", f"hyperframes@{HF_VERSION}", *args],
            cwd=str(cwd),
            env=hf_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )

    r = once(offline)
    if offline and r.returncode != 0 and NPM_FAILURE.search((r.stdout or "") + (r.stderr or "")):
        r = once(False)  # the cache could not serve it: go online once
    return r


def attr_json(obj) -> str:
    """JSON for a single-quoted HTML attribute."""
    return json.dumps(obj, ensure_ascii=False).replace("&", "&amp;").replace("'", "&#39;")


def num(x) -> str:
    return f"{float(x):.3f}".rstrip("0").rstrip(".") or "0"


def copy_style(style_dir: Path, sid: str, work: Path) -> None:
    shutil.copy2(style_dir / "block.html", work / "compositions" / f"{sid}.html")
    if (style_dir / "camera.js").exists():
        (work / "assets" / "camera").mkdir(parents=True, exist_ok=True)
        shutil.copy2(style_dir / "camera.js", work / "assets" / "camera" / f"{sid}.js")
    if (style_dir / "assets").is_dir():
        shutil.copytree(style_dir / "assets", work / "assets", dirs_exist_ok=True)


def host(el_id, comp_id, start, dur, track, z, values=None, kind="graphics") -> str:
    vv = f" data-variable-values='{attr_json(values)}'" if values else ""
    tk = f' data-track-kind="{kind}"' if kind else ""
    return (
        f'      <div id="{el_id}" data-composition-id="{comp_id}" data-composition-src="compositions/{comp_id}.html"'
        f' data-start="{num(start)}" data-duration="{num(dur)}" data-track-index="{track}"{tk}'
        f' data-width="{W}" data-height="{H}" style="z-index:{z}"{vv}></div>'
    )


def build_project(style_dir: Path, style: dict, work: Path) -> dict:
    sid = style["id"]
    demo = dict(style.get("demo") or {})
    dur = float(demo.get("duration", 4))
    kind = style.get("kind", "visual")
    mode = demo.get("mode") or ("scene" if kind == "camera" else "overlay")

    if work.exists() and any(work.iterdir()):
        if not (work / MARKER).exists():
            raise SystemExit(f"refusing to wipe {work}: not a style_demo build folder")
        shutil.rmtree(work, ignore_errors=True)
        if work.exists() and any(work.iterdir()):  # a preview or checker still holds files: build beside it
            work = work.with_name(f"{work.name}-{time.strftime('%H%M%S')}")
    (work / "compositions").mkdir(parents=True, exist_ok=True)
    (work / "assets").mkdir()
    (work / MARKER).write_text("built by crewcut tools/style_demo.py\n", encoding="utf-8")
    shutil.copy2(DEMO / "hyperframes.json", work / "hyperframes.json")
    shutil.copy2(DEMO / "compositions" / "backdrop.html", work / "compositions" / "backdrop.html")
    if (DEMO / "assets").is_dir():
        shutil.copytree(DEMO / "assets", work / "assets", dirs_exist_ok=True)
    (work / "meta.json").write_text(json.dumps({"id": f"style-demo-{sid}", "name": f"style demo {sid}"}), encoding="utf-8")
    copy_style(style_dir, sid, work)

    layers: list[str] = []
    z = 10
    track = 1
    mount = dict(demo.get("mount") or {})
    m_start = float(mount.get("start", 0))
    m_dur = float(mount.get("duration", dur - m_start))
    host_kind = "captions" if kind == "caption" else "graphics"

    footage_html = ""
    if mode == "overlay":
        pieces = demo.get("footage") or [{"start": 0, "duration": dur}]
        rows = []
        for i, p in enumerate(pieces, 1):
            rows.append(
                host(f"footage-{i}", "backdrop", p.get("start", 0), p.get("duration", dur), 0, 1,
                     p.get("values"), kind=None).replace("      <div", "        <div", 1)
            )
        footage_html = '      <div id="cam" class="demo-cam" data-layout-allow-overflow>\n' + "\n".join(rows) + "\n      </div>"
        layers.append(host(sid, sid, m_start, m_dur, track, z, mount.get("values"), host_kind))
    else:
        footage_html = host(sid, sid, m_start, m_dur, track, 1, mount.get("values"), host_kind)

    for w in demo.get("with") or []:
        wsid = w["style"]
        wdir = find_style(wsid)
        wstyle = json.loads((wdir / "style.json").read_text(encoding="utf-8"))
        copy_style(wdir, wsid, work)
        z += 1
        track += 1
        ws = float(w.get("start", 0))
        layers.append(host(f"with-{wsid}", wsid, ws, w.get("duration", dur - ws), track, z, w.get("values"),
                           "captions" if wstyle.get("kind") == "caption" else "graphics"))

    cam_scripts, cam_calls = [], []
    for c in demo.get("camera") or []:
        csid = c["style"]
        cdir = find_style(csid)
        copy_style(cdir, csid, work)
        cam_scripts.append(f'    <script src="assets/camera/{csid}.js"></script>')
        cam_calls.append(
            f'      window.CrewCam.{c["call"]}(tl, "#cam", {num(c.get("at", 0))}, {json.dumps(c.get("opts") or {})});'
        )

    index = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: #0b0c0e; }}
      #cam {{ position: absolute; inset: 0; z-index: 1; }}
      #demo-label {{ position: absolute; inset: 0; z-index: 100; pointer-events: none; }}
      #demo-label-row {{ position: absolute; left: 0; right: 0; bottom: 52px; display: flex; justify-content: center; }}
      #demo-label-text {{
        padding: 7px 20px 8px; border-radius: 999px; background: rgba(0, 0, 0, 0.5);
        font-family: "Inter", sans-serif; font-weight: 700; font-size: 30px; letter-spacing: 0.12em;
        color: rgba(255, 255, 255, 0.82);
      }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{num(dur)}" data-width="{W}" data-height="{H}" data-fps="{FPS}">
{footage_html}
{chr(10).join(layers)}
      <div id="demo-label" class="clip" data-start="0" data-duration="{num(dur)}" data-track-index="9"><span id="demo-label-row"><span id="demo-label-text">your footage</span></span></div>
    </div>
{chr(10).join(cam_scripts)}
    <script>
      const tl = gsap.timeline({{ paused: true }});
{chr(10).join(cam_calls)}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""
    (work / "index.html").write_text(index, encoding="utf-8")
    return {"work": work, "duration": dur, "mode": mode, "thumb_at": float(demo.get("thumb_at", dur / 2)),
            "frames_at": demo.get("frames_at") or [round(dur * k, 2) for k in (0.15, 0.4, 0.65, 0.9)]}


def summarise_check(text: str) -> dict:
    try:
        d = json.loads(text)
    except Exception:
        return {"ok": False, "parse_error": True, "errors": ["check --json output did not parse"], "warnings": []}
    errors, warnings = [], []

    def walk(section, v):
        items = []
        if isinstance(v, dict):
            for key in ("findings", "issues", "errors", "warnings"):
                if isinstance(v.get(key), list):
                    items += v[key]
        elif isinstance(v, list):
            items = v
        for f in items:
            if not isinstance(f, dict):
                continue
            sev = f.get("severity")
            line = f"{section}:{f.get('code')}: {str(f.get('message', ''))[:220]}"
            sel = f.get("selector") or f.get("element")
            if sel:
                line += f" [{sel}]"
            if sev == "error":
                errors.append(line)
            elif sev == "warning":
                warnings.append(line)

    for section in ("lint", "runtime", "layout", "motion", "contrast", "craft", "audio", "hdr"):
        if section in d:
            walk(section, d[section])
    return {"ok": bool(d.get("ok")) and not errors, "browserSkipped": d.get("browserSkipped"),
            "errors": sorted(set(errors)), "warnings": sorted(set(warnings))}


def ffprobe(path: Path) -> dict:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate,nb_frames:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    d = json.loads(r.stdout or "{}")
    s = (d.get("streams") or [{}])[0]
    return {"duration": float((d.get("format") or {}).get("duration", 0) or 0), "width": s.get("width"),
            "height": s.get("height"), "fps": s.get("r_frame_rate"), "frames": s.get("nb_frames")}


def grab(video: Path, t: float, out: Path, scale: str | None = None) -> bool:
    vf = ["-vf", f"scale={scale}:flags=lanczos"] if scale else []
    q = ["-q:v", "2"] if out.suffix.lower() in (".jpg", ".jpeg") else []
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-ss", f"{t:.3f}", "-frames:v", "1",
                        *vf, *q, str(out)], capture_output=True, text=True)
    return r.returncode == 0 and out.exists()


def sheet(frames: list[str], out: Path) -> bool:
    """Side-by-side strip of the review frames (each 360x640) for a quick look."""
    if not frames:
        return False
    args = ["ffmpeg", "-y", "-v", "error"]
    for f in frames:
        args += ["-i", f]
    chains = "".join(f"[{i}:v]scale=360:640:flags=lanczos[s{i}];" for i in range(len(frames)))
    if len(frames) == 1:
        filt = chains + "[s0]null[out]"
    else:
        filt = chains + "".join(f"[s{i}]" for i in range(len(frames))) + f"hstack=inputs={len(frames)}[out]"
    r = subprocess.run(args + ["-filter_complex", filt, "-map", "[out]", "-q:v", "3", str(out)],
                       capture_output=True, text=True)
    return r.returncode == 0 and out.exists()


def main() -> int:
    ap = argparse.ArgumentParser(description="Render a CrewCut style's demo on the demo backdrop.")
    ap.add_argument("style", help="style id (library or starter kit) or a style folder")
    ap.add_argument("--quality", default="looks", choices=["draft", "looks", "delivery"])
    ap.add_argument("--frames", default=None, help="comma-separated seconds for review PNGs (default: style.json demo.frames_at)")
    ap.add_argument("--work", default=None, help="build folder (default: <system temp>/crewcut-style-demo/<id>)")
    ap.add_argument("--no-render", action="store_true", help="build, lint and check only")
    ap.add_argument("--no-check", action="store_true", help="skip check --json (lint still runs)")
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    a = ap.parse_args()

    style_dir = find_style(a.style)
    style = json.loads((style_dir / "style.json").read_text(encoding="utf-8"))
    sid = style["id"]
    work = Path(a.work) if a.work else Path(tempfile.gettempdir()) / "crewcut-style-demo" / sid
    info = build_project(style_dir, style, work)
    work = info["work"]
    out = {"style": sid, "folder": str(style_dir), "work": str(work), "mode": info["mode"], "duration": info["duration"]}
    ok = True

    lint = run_hf(["lint", "--json"], work, timeout=300)
    try:
        ld = json.loads(lint.stdout)
        out["lint"] = {"errors": ld.get("errorCount", 0), "warnings": ld.get("warningCount", 0),
                       "findings": [f"{f.get('severity')}:{f.get('code')}: {f.get('message', '')[:200]}"
                                    for f in (ld.get("findings") or []) if f.get("severity") in ("error", "warning")]}
    except Exception:
        out["lint"] = {"errors": 0 if lint.returncode == 0 else 1, "raw": (lint.stdout + lint.stderr)[-1500:]}
    ok &= out["lint"]["errors"] == 0

    if not a.no_check:
        chk = run_hf(["check", "--json"], work, timeout=600)
        out["check"] = summarise_check(chk.stdout)
        ok &= out["check"]["ok"]

    if not a.no_render:
        demo_mp4 = style_dir / "demo.mp4"
        tmp_mp4 = work / "demo.mp4"
        t0 = time.time()
        r = run_hf(["render", "--quality", a.quality, "--fps", str(FPS), "--quiet", "-o", str(tmp_mp4)], work)
        out["render_s"] = round(time.time() - t0, 1)
        if r.returncode != 0 or not tmp_mp4.exists():
            out["render_error"] = (r.stdout + r.stderr)[-2000:]
            ok = False
        else:
            shutil.copy2(tmp_mp4, demo_mp4)
            probe = ffprobe(demo_mp4)
            probe["matches"] = abs(probe["duration"] - info["duration"]) <= 1.0 / FPS + 0.02 and \
                probe["width"] == W and probe["height"] == H
            out["video"] = {"file": str(demo_mp4), **probe}
            ok &= probe["matches"]
            thumb = style_dir / "thumb.jpg"
            out["thumb"] = str(thumb) if grab(demo_mp4, info["thumb_at"], thumb, "540:960") else None
            ok &= out["thumb"] is not None
            times = [float(x) for x in a.frames.split(",")] if a.frames else [float(x) for x in info["frames_at"]]
            fdir = work / "frames"
            fdir.mkdir(exist_ok=True)
            out["frames"] = [str(fdir / f"{sid}_{t:05.2f}.png") for t in times
                             if grab(demo_mp4, t, fdir / f"{sid}_{t:05.2f}.png")]
            strip = fdir / f"{sid}_sheet.jpg"
            out["sheet"] = str(strip) if sheet(out["frames"], strip) else None

    out["ok"] = bool(ok)
    if a.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"[{sid}] mode={out['mode']} duration={out['duration']}s ok={out['ok']}")
        print(f"  lint: {out['lint'].get('errors')} errors, {out['lint'].get('warnings')} warnings")
        for f in out["lint"].get("findings", []):
            print(f"    {f}")
        if "check" in out:
            c = out["check"]
            print(f"  check: ok={c['ok']} errors={len(c['errors'])} warnings={len(c['warnings'])}")
            for e in c["errors"] + c["warnings"]:
                print(f"    {e}")
        if "video" in out:
            v = out["video"]
            print(f"  demo.mp4: {v['duration']:.3f}s {v['width']}x{v['height']} {v['fps']} frames={v['frames']} "
                  f"matches={v['matches']} render {out['render_s']}s")
            print(f"  thumb: {out['thumb']}")
            for f in out.get("frames", []):
                print(f"  frame: {f}")
            print(f"  sheet: {out.get('sheet')}")
        if "render_error" in out:
            print("  render failed:\n" + out["render_error"])
        print(f"  build: {work}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
