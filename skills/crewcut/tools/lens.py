#!/usr/bin/env python3
"""CrewCut Style Lens: study a reference edit so Claude can rebuild its style.

Usage:
  python lens.py <url-or-file> [--slug S] [--at 0:03,0:17] [--all] [--home H] [--whisper-model small] [--json]

Writes HOME/research/<slug>/ (HOME defaults to ~/CrewCut, or the CREWCUT_HOME environment variable):
  source.mp4 + info.json    a URL is downloaded with yt-dlp (best mp4, short side <= 1080, merged with ffmpeg)
  source.<ext> + info.json  a file is copied (the input file is never changed)
  breakdown.json            every number: probe, cuts, shots, camera, colour, audio, text flags, sheets
  BREAKDOWN.md              readable summary + empty "Moves (Claude fills this)" and "Build spec" sections
  transcript.json           faster-whisper transcript with word timestamps
  sheets/shots.jpg          contact sheet, one row per shot: start+0.1 s, middle, end-0.1 s (shots_2.jpg... past 8 shots)
  sheets/cut_<nn>.jpg       every frame from -0.2 s to +0.2 s around each cut (the red frame is the first after the cut)
  sheets/at_<mm-ss>.jpg     every frame from -1 s to +1 s around each --at time (the yellow frame is the asked time)
  sheets/shot_<nn>.jpg      (--all) a frame every 0.5 s through each shot

What it measures:
  probe    size, fps (fractions kept, e.g. 30000/1001), duration, codec, colour transfer/primaries, log/HLG flag
  cuts     PySceneDetect ContentDetector + AdaptiveDetector, plus a punch-in detector (ORB features and
           cv2.estimateAffinePartial2D between consecutive frames: an isolated scale step over 4 % is a cut);
           a zoom that runs over several frames is an animated zoom (listed with its ease, not a cut) unless the
           frame warped by the transform no longer matches (a jump hidden under the zoom); kinds: hard, punch-in,
           punch-out, jump, reframe (same moment, crop moved), flash
           and a jump-cut detector (a one-frame drop in edge structure on a locked frame); a detection where the
           picture keeps its structure (grey and edge NCC stay high) is listed as an effect (colour pulse, flash,
           overlay change), not a cut; shot times are frame / fps
  camera   per shot from transforms at about 10 fps: zoom, pan, peak speed, shake, ease of the move
  colour   per shot and overall: luma, contrast, saturation, warm/cool, 5-colour k-means palette (hex)
  audio    ebur128 integrated loudness and true peak, faster-whisper words (GPU float16, else CPU int8),
           words per minute, spectral-flux onsets away from word starts (candidate SFX), music-under-voice guess
  text     a cheap per-shot flag for frames that probably carry on-screen text (read those closely)

Options:
  --slug S             folder name under research (default: from the title or file name)
  --at 0:03,0:17       extra dense strips around these times (m:ss, m:ss.s or seconds)
  --all                dense pass: every frame for motion, 4 samples/s for colour and text, a 0.5 s strip per shot
  --whisper-model M    faster-whisper model (default small; tiny | base | small | medium | large-v3)
  --json               print a JSON summary on stdout (progress goes to stderr)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

LOCAL_TZ = datetime.now().astimezone().tzinfo  # your computer's local zone
DEFAULT_HOME = Path(os.environ.get("CREWCUT_HOME") or (Path.home() / "CrewCut")).expanduser()
ANALYSIS_SHORT = 360      # analysis frames: short side in px
THUMB_SHORT = 140         # sheet thumbnails: short side in px
SHEET_MAX_W = 1960
SHOTS_PER_PAGE = 8
PUNCH_STEP = 0.04         # scale jump between two consecutive frames that counts as a punch cut
JUMP_EDGE = 0.35          # edge-structure drop (1 - edge NCC) for a jump cut on a locked frame
EFFECT_GNCC = 0.95        # a "cut" whose grey NCC stays above this ...
EFFECT_ENCC = 0.85        # ... and edge NCC above this kept the picture: it is a colour/overlay effect, not a cut
SAME_TIME_ANCC = 0.88     # edge NCC after warping the previous frame by the transform: above = no time jump
ZOOM_RUN_START = 0.006    # per-frame log-scale that starts an animated zoom (0.6 %)
ZOOM_RUN_MIN = 0.05       # total zoom for an animated zoom event (5 %)
SHAKE_PCT = 0.30          # RMS jitter (% of frame) above which a shot reads as hand-held
ZOOM_PCT = 3.0            # net zoom (%) for push-in / pull-out
PAN_PCT = 8.0             # net drift (% of frame) for a pan
WHIP_SPEED = 150.0        # peak drift speed (% of frame per second) for a whip

VERSION = 1


# ----------------------------------------------------------------------------- helpers

def setup_console() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def clean(text) -> str:
    return str(text).replace("\u2014", "-").replace("\u2013", "-")


class Log:
    def __init__(self, as_json: bool):
        self.as_json = as_json
        self.t0 = time.time()

    def say(self, msg: str) -> None:
        stream = sys.stderr if self.as_json else sys.stdout
        print(clean(f"[lens {time.time() - self.t0:6.1f}s] {msg}"), file=stream, flush=True)


def fmt_t(t: float, nd: int = 2) -> str:
    t = round(max(t, 0.0), nd)
    m = int(t // 60)
    s = t - 60 * m
    w = 3 + nd if nd else 2
    return f"{m}:{s:0{w}.{nd}f}"


def parse_time(s: str) -> float:
    s = s.strip()
    parts = s.split(":")
    try:
        if len(parts) == 1:
            return float(parts[0])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError:
        raise SystemExit(f"--at time '{s}' is not a time (use m:ss, m:ss.s or seconds).")


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s[:60].strip("-")


def r(x, n=3):
    if x is None:
        return None
    try:
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            return None
        return round(float(x), n)
    except Exception:
        return None


def frac(s) -> Fraction | None:
    try:
        f = Fraction(str(s))
        return f if f > 0 else None
    except Exception:
        return None


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def read_json(path: Path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def imwrite(path: Path, img, q: int = 88) -> None:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    if not ok:
        raise RuntimeError(f"could not encode {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


class QuietLog:
    def debug(self, m):
        pass

    def info(self, m):
        pass

    def warning(self, m):
        pass

    def error(self, m):
        pass


# ----------------------------------------------------------------------------- 1. source

def pick_dir(research: Path, slug: str, ident: str, explicit: bool) -> Path:
    if explicit:
        return research / slug
    for n in range(1, 50):
        d = research / (slug if n == 1 else f"{slug}-{n}")
        info = read_json(d / "info.json")
        if not d.exists() or not info or info.get("ident") == ident:
            return d
    return research / f"{slug}-{int(time.time())}"


def get_source(args, home: Path, log: Log) -> tuple[Path, Path, dict]:
    research = home / "research"
    stamp = datetime.now(LOCAL_TZ).strftime("%Y%m%d-%H%M")
    if re.match(r"https?://", args.input, re.I):
        import yt_dlp
        base = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": QuietLog(), "socket_timeout": 30}
        log.say("source: reading the link...")
        with yt_dlp.YoutubeDL(dict(base, extract_flat="in_playlist")) as y:
            meta = y.extract_info(args.input, download=False)
        if meta.get("_type") == "playlist":
            raise SystemExit("That link is a playlist or profile. Pass one video link.")
        url = meta.get("webpage_url") or args.input
        slug = args.slug or slugify(meta.get("title") or "") or slugify(f"{meta.get('extractor_key', 'ref')}-{meta.get('id', '')}") or f"reference-{stamp}"
        d = pick_dir(research, slug, url, bool(args.slug))
        d.mkdir(parents=True, exist_ok=True)
        dest = d / "source.mp4"
        prev = read_json(d / "info.json") or {}
        if dest.exists() and dest.stat().st_size > 0 and prev.get("ident") == url:
            log.say(f"source: already downloaded ({dest})")
            info = prev
        else:
            for old in d.glob("source.*"):
                old.unlink()
            opts = dict(base, format="bv*+ba/b", format_sort=["res:1080", "vcodec:h264", "acodec:aac", "ext:mp4:m4a"],
                        merge_output_format="mp4", outtmpl={"default": str(d / "source.%(ext)s")},
                        postprocessors=[{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}], overwrites=True)
            log.say("source: downloading (best mp4, short side up to 1080)...")
            with yt_dlp.YoutubeDL(opts) as y:
                full = y.extract_info(args.input, download=True)
            if not dest.exists():
                got = [p for p in d.glob("source.*") if p.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
                if not got:
                    raise SystemExit("The download finished but no video file was written.")
                dest = got[0]
            info = {"title": full.get("title"), "uploader": full.get("uploader") or full.get("channel"),
                    "url": url, "duration": full.get("duration"), "id": full.get("id"),
                    "platform": full.get("extractor_key"), "upload_date": full.get("upload_date"),
                    "views": full.get("view_count"), "likes": full.get("like_count"),
                    "comments": full.get("comment_count"), "ident": url,
                    "fetched": datetime.now(LOCAL_TZ).isoformat(timespec="seconds")}
            write_json(d / "info.json", info)
            log.say(f"source: saved {dest.name} ({dest.stat().st_size / 1e6:.1f} MB)")
        return d, dest, info

    p = Path(args.input).expanduser()
    if not p.is_file():
        raise SystemExit(f"No such file: {p}")
    p = p.resolve()
    st = p.stat()
    ident = f"{p}|{st.st_size}|{int(st.st_mtime)}"
    slug = args.slug or slugify(p.stem) or f"reference-{stamp}"
    d = pick_dir(research, slug, ident, bool(args.slug))
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"source{p.suffix.lower()}"
    prev = read_json(d / "info.json") or {}
    if dest.exists() and dest.stat().st_size == st.st_size and prev.get("ident") == ident:
        log.say(f"source: already copied ({dest})")
    elif dest.exists() and dest.samefile(p):
        log.say("source: the input already is the research copy")
    else:
        for old in d.glob("source.*"):
            old.unlink()
        shutil.copy2(p, dest)  # read-only on the input
        log.say(f"source: copied {p.name} ({st.st_size / 1e6:.1f} MB)")
    info = {"title": p.stem, "uploader": None, "url": None, "file": str(p), "duration": None, "ident": ident,
            "fetched": datetime.now(LOCAL_TZ).isoformat(timespec="seconds")}
    return d, dest, info


# ----------------------------------------------------------------------------- 2. probe

LOG_RE = re.compile(r"\b(s-?log\s?[23]?|v-?log|apple\s?log|c-?log\s?[23]?|n-?log|f-?log\s?2?|log-?c\s?[34]?|d-?log|hlg)\b", re.I)


def probe(path: Path) -> dict:
    p = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    if p.returncode != 0:
        raise SystemExit(f"ffprobe could not read {path.name}: {p.stderr.strip()[:300]}")
    j = json.loads(p.stdout or "{}")
    streams = j.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")), None)
    if not v:
        raise SystemExit("There is no video stream in that file.")
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rot = int(round(float(sd["rotation"])))
            except Exception:
                pass
    if not rot and (v.get("tags") or {}).get("rotate"):
        rot = int(v["tags"]["rotate"])
    w, h = int(v["width"]), int(v["height"])
    if abs(rot) % 180 == 90:
        w, h = h, w
    fr, fa = frac(v.get("r_frame_rate")), frac(v.get("avg_frame_rate"))
    use, vfr = fr or fa or Fraction(30), False
    if fr and fa and abs(float(fa) - float(fr)) / float(fr) > 0.02:
        vfr, use = True, fa.limit_denominator(1001)
    fmt = j.get("format") or {}
    dur = float(fmt.get("duration") or v.get("duration") or 0.0)
    transfer = v.get("color_transfer")
    tag_text = " ".join(str(x) for x in list((fmt.get("tags") or {}).values()) + list((v.get("tags") or {}).values()))
    log_kind, why = None, None
    if transfer == "arib-std-b67":
        log_kind, why = "HLG", "colour transfer arib-std-b67"
    else:
        m = LOG_RE.search(tag_text)
        if m:
            log_kind, why = m.group(1), f"metadata names {m.group(1)}"
    bits = v.get("bits_per_raw_sample")
    if not bits:
        m = re.search(r"p(\d\d)(le|be)$", v.get("pix_fmt") or "")
        bits = m.group(1) if m else "8"
    return {
        "width": w, "height": h, "coded_width": int(v["width"]), "coded_height": int(v["height"]), "rotation": rot,
        "fps": str(use).replace("/1", "") if use.denominator == 1 else f"{use.numerator}/{use.denominator}",
        "fps_float": r(float(use), 3), "r_frame_rate": v.get("r_frame_rate"), "avg_frame_rate": v.get("avg_frame_rate"),
        "vfr": vfr, "duration": r(dur, 3), "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else None,
        "codec": v.get("codec_name"), "profile": v.get("profile"), "pix_fmt": v.get("pix_fmt"), "bit_depth": int(bits),
        "color_transfer": transfer, "color_primaries": v.get("color_primaries"), "color_space": v.get("color_space"),
        "color_range": v.get("color_range"), "hdr_pq": transfer == "smpte2084",
        "log": {"flag": bool(log_kind), "kind": log_kind, "why": why},
        "bitrate_kbps": int(int(fmt["bit_rate"]) / 1000) if str(fmt.get("bit_rate", "")).isdigit() else None,
        "container": fmt.get("format_name"),
        "audio": ({"codec": a.get("codec_name"), "sample_rate": int(a.get("sample_rate") or 0),
                   "channels": a.get("channels")} if a else None),
        "_fps_frac": use,
    }


# ----------------------------------------------------------------------------- 3-8. one decode pass

K_GRAD = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))


def text_score(gray: np.ndarray) -> dict:
    """Cheap on-screen text flag: rows of small high-contrast strokes standing out from quieter surroundings."""
    H, W = gray.shape
    grad = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, K_GRAD)
    bw = (grad > 80).astype(np.uint8)
    kw = max(5, W // 40)
    closed = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (kw, 3)))
    n, _, st, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    boxes = []
    for j in range(1, n):
        x, y, w, h, _a = (int(v) for v in st[j])
        if h < 0.012 * H or h > 0.10 * H or w < 1.6 * h or w > 0.96 * W:
            continue
        roi = bw[y:y + h, x:x + w]
        dens = float(roi.mean())
        if dens < 0.18 or dens > 0.80:
            continue
        pad = max(3, h // 2)
        y0, y1, x0, x1 = max(0, y - pad), min(H, y + h + pad), max(0, x - pad), min(W, x + w + pad)
        ring = bw[y0:y1, x0:x1]
        ring_area = ring.size - roi.size
        ring_dens = (float(ring.sum()) - float(roi.sum())) / max(ring_area, 1)
        if ring_dens > 0.5 * dens:
            continue
        boxes.append((x, y, w, h))
    area = sum(w * h for _, _, w, h in boxes) / float(W * H)
    zones = sorted({("top" if (y + h / 2) / H < 0.33 else "middle" if (y + h / 2) / H < 0.66 else "bottom")
                    for _, y, _, h in boxes})
    return {"lines": len(boxes), "area": area, "zones": zones, "flag": len(boxes) >= 2 or area >= 0.004}


def colour_stats(bgr_small: np.ndarray) -> dict:
    f = bgr_small.astype(np.float32)
    b, g, rr = f[..., 0], f[..., 1], f[..., 2]
    y = 0.2126 * rr + 0.7152 * g + 0.0722 * b
    hsv = cv2.cvtColor(bgr_small, cv2.COLOR_BGR2HSV)
    return {"luma": float(y.mean()), "contrast": float(y.std()), "sat": float(hsv[..., 1].mean() / 255.0),
            "warmth": float((rr - b).mean())}


def decode_pass(src: Path, pr: dict, dense: bool, log: Log) -> dict:
    from scenedetect import AdaptiveDetector, ContentDetector, FrameTimecode

    w, h = pr["width"], pr["height"]
    fps_f: Fraction = pr["_fps_frac"]
    fps = float(fps_f)
    sc = min(1.0, ANALYSIS_SHORT / min(w, h))
    AW, AH = int(round(w * sc / 2) * 2), int(round(h * sc / 2) * 2)
    tsc = THUMB_SHORT / min(AW, AH)
    TW, TH = int(round(AW * tsc / 2) * 2), int(round(AH * tsc / 2) * 2)
    dur = pr["duration"] or 0
    step = 1 if (dense or (fps <= 31 and dur <= 120)) else 2          # ORB pairs for the punch detector
    cam_k = max(step, int(round(fps / 10.0 / step)) * step)          # camera chain at about 10 fps
    smp_k = max(1, int(round(fps / (4.0 if dense else 2.0))))        # colour + text samples
    min_len = max(3, int(round(0.2 * fps)))
    content = ContentDetector(min_scene_len=min_len)
    adaptive = AdaptiveDetector(min_scene_len=min_len)
    orb = cv2.ORB_create(nfeatures=700, scaleFactor=1.2, nlevels=6, edgeThreshold=15, patchSize=15, fastThreshold=12)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    cx, cy = AW / 2.0, AH / 2.0

    def feats(gray):
        kp, des = orb.detectAndCompute(gray, None)
        if des is None or len(kp) < 10:
            return None
        return np.float32([k.pt for k in kp]), des

    def transform(fa, fb):
        if fa is None or fb is None:
            return None
        m = bf.match(fa[1], fb[1])
        if len(m) < 12:
            return None
        s_pts = fa[0][[x.queryIdx for x in m]]
        d_pts = fb[0][[x.trainIdx for x in m]]
        M, inl = cv2.estimateAffinePartial2D(s_pts, d_pts, method=cv2.RANSAC, ransacReprojThreshold=2.0,
                                             maxIters=800, confidence=0.99)
        if M is None or inl is None:
            return None
        a, b = float(M[0, 0]), float(M[1, 0])
        s = math.hypot(a, b)
        dx = (M[0, 0] * cx + M[0, 1] * cy + M[0, 2] - cx) / AW
        dy = (M[1, 0] * cx + M[1, 1] * cy + M[1, 2] - cy) / AH
        return (s, float(dx), float(dy), math.degrees(math.atan2(b, a)), int(inl.sum()), len(m)), M

    def tr_only(fa, fb):
        res = transform(fa, fb)
        return res[0] if res else None

    def edge(g):
        g = g.astype(np.float32)
        return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))

    def aligned_ncc(a, b, M):
        """Edge NCC of frame b against frame a warped by M (half resolution): high = same moment, only moved."""
        Mh = M.copy()
        Mh[:, 2] *= 0.5
        hh, ww = a.shape
        wp = cv2.warpAffine(a, Mh, (ww, hh), flags=cv2.INTER_LINEAR)
        mask = cv2.warpAffine(np.ones_like(a), Mh, (ww, hh), flags=cv2.INTER_NEAREST)
        mask = cv2.erode(mask, np.ones((7, 7), np.uint8)) > 0
        if mask.sum() < 0.2 * mask.size:
            return None
        ea, eb = edge(wp)[mask], edge(b)[mask]
        return float((zn(ea) * zn(eb)).mean())

    vf = f"scale={AW}:{AH}:flags=area"
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(src), "-map", "0:v:0", "-an", "-sn", "-dn"]
    cmd += (["-fps_mode", "cfr", "-r", f"{fps_f.numerator}/{fps_f.denominator}"] if pr["vfr"] else ["-fps_mode", "passthrough"])
    cmd += ["-vf", vf, "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=AW * AH * 3 * 2)
    fsize = AW * AH * 3
    est = int(dur * fps) or 1
    pairs, cams, thumbs, samples = {}, [], [], []
    gncc, encc, luma, meanc = [], [], [], []
    ancc: dict[int, float] = {}
    prev_half = None

    def zn(a):
        a = a - a.mean()
        return a / (a.std() + 1e-6)
    cuts_c, cuts_a = [], []
    prev_feat = prev_cam = prev_small = None
    i = 0
    next_report = time.time() + 5
    while True:
        data = proc.stdout.read(fsize)
        if not data or len(data) < fsize:
            break
        frame = np.frombuffer(data, np.uint8).reshape(AH, AW, 3)
        tc = FrameTimecode(i, fps_f)
        cuts_c += [c.frame_num for c in content.process_frame(tc, frame)]
        cuts_a += [c.frame_num for c in adaptive.process_frame(tc, frame)]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (AW // 4, AH // 4), interpolation=cv2.INTER_AREA).astype(np.float32)
        luma.append(float(small.mean()))
        meanc.append(cv2.mean(frame)[:3])
        ed = cv2.magnitude(cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3))
        cur = (zn(small), zn(ed))
        if prev_small is not None:
            gncc.append(float((cur[0] * prev_small[0]).mean()))
            encc.append(float((cur[1] * prev_small[1]).mean()))
        else:
            gncc.append(1.0)
            encc.append(1.0)
        prev_small = cur
        need_feat = (i % step == 0) or (i % cam_k == 0)
        if need_feat:
            ft = feats(gray)
            if i % step == 0:
                half = cv2.resize(gray, (AW // 2, AH // 2), interpolation=cv2.INTER_AREA)
                if prev_feat is not None and prev_feat[0] == i - step:
                    res = transform(prev_feat[1], ft)
                    pairs[i] = res[0] if res else None
                    if res and pair_ok(res[0]) and (gncc[-1] < 0.97 or abs(res[0][0] - 1) > 0.015):
                        v = aligned_ncc(prev_half, half, res[1])
                        if v is not None:
                            ancc[i] = v
                prev_feat = (i, ft)
                prev_half = half
            if i % cam_k == 0:
                if prev_cam is not None:
                    tr = tr_only(prev_cam[1], ft)
                    cams.append((prev_cam[0], i) + (tr if tr else (1.0, 0.0, 0.0, 0.0, 0, 0)))
                prev_cam = (i, ft)
        th = cv2.resize(frame, (TW, TH), interpolation=cv2.INTER_AREA)
        thumbs.append(cv2.imencode(".jpg", th, [cv2.IMWRITE_JPEG_QUALITY, 86])[1].tobytes())
        if i % smp_k == 0:
            sm = cv2.resize(frame, (max(16, AW // 4), max(16, AH // 4)), interpolation=cv2.INTER_AREA)
            samples.append({"i": i, "px": sm, "c": colour_stats(sm), "text": text_score(gray)})
        i += 1
        if time.time() > next_report:
            log.say(f"frames: {i}/{est} ({100 * i / est:.0f} %)")
            next_report = time.time() + 5
    err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    proc.wait()
    if i == 0:
        raise SystemExit(f"ffmpeg decoded no frames: {err.strip()[:300]}")
    last = FrameTimecode(max(i - 1, 0), fps_f)
    cuts_c += [c.frame_num for c in content.post_process(last)]
    cuts_a += [c.frame_num for c in adaptive.post_process(last)]
    return {"n": i, "fps": fps, "fps_frac": fps_f, "AW": AW, "AH": AH, "TW": TW, "TH": TH, "step": step,
            "cam_k": cam_k, "smp_k": smp_k, "pairs": pairs, "cams": cams, "thumbs": thumbs, "samples": samples,
            "gncc": np.array(gncc), "encc": np.array(encc), "ancc": ancc, "luma": np.array(luma), "meanc": np.array(meanc),
            "cuts_content": sorted(set(cuts_c)), "cuts_adaptive": sorted(set(cuts_a))}


def pair_ok(p, strict=False) -> bool:
    if not p:
        return False
    s, _, _, _, ni, nm = p
    if not (0.6 < s < 1.7) or nm == 0:
        return False
    return (ni >= 30 and ni / nm >= 0.5) if strict else (ni >= 15 and ni / nm >= 0.3)


def zoom_events(vd: dict) -> list[dict]:
    """Animated zooms: runs of consecutive frame pairs zooming the same way, fast enough to read as a punch."""
    pairs, fps, step = vd["pairs"], vd["fps"], vd["step"]
    idx = sorted(pairs)
    ls = [math.log(pairs[k][0]) if pair_ok(pairs[k]) else 0.0 for k in idx]
    ev, j = [], 0
    while j < len(idx):
        v = ls[j]
        if abs(v) < ZOOM_RUN_START:
            j += 1
            continue
        k = j
        while (k + 1 < len(idx) and idx[k + 1] - idx[k] == step and ls[k + 1] != 0.0
               and (ls[k + 1] > 0) == (v > 0) and abs(ls[k + 1]) >= 0.002):
            k += 1
        total = sum(ls[j:k + 1])
        f0, f1 = idx[j] - step, idx[k]
        dur = (f1 - f0) / fps
        if k - j + 1 >= 3 and abs(total) >= math.log(1 + ZOOM_RUN_MIN) and dur <= 1.5:
            cum = np.cumsum([0.0] + ls[j:k + 1])
            tt = [0.0] + [(idx[q] - f0) / fps for q in range(j, k + 1)]
            e = ease_of(tt, list(cum / cum[-1]))
            first = ls[j] / total
            if not e["ease"].startswith(("slow", "fast")) and first > 0.3:
                e["ease"] = "fast start, slow settle (ease-out)"
            ev.append({"frame": f0 + step, "t": r((f0 + step) / fps, 3), "end_t": r(f1 / fps, 3), "dur_s": r(dur, 3),
                       "kind": "zoom-in" if total > 0 else "zoom-out", "scale": r(math.exp(total), 3),
                       "first_frame_share": r(first, 2), "ease": e["ease"],
                       "per_frame_pct": [r((math.exp(x) - 1) * 100, 2) for x in ls[j:k + 1]]})
        j = k + 1
    merged: list[dict] = []
    for e in ev:  # a slow tail that restarts within 3 frames is the same move
        last = merged[-1] if merged else None
        if last and last["kind"] == e["kind"] and e["frame"] - int(round(last["end_t"] * fps)) <= 3 * step:
            last["scale"] = r(last["scale"] * e["scale"], 3)
            last["end_t"] = e["end_t"]
            last["dur_s"] = r(e["end_t"] - last["t"] + step / fps, 3)
            last["per_frame_pct"] = last["per_frame_pct"] + e["per_frame_pct"]
            last["first_frame_share"] = r(math.log(1 + last["per_frame_pct"][0] / 100) / math.log(last["scale"]), 2)
            continue
        merged.append(e)
    return merged


def find_cuts(vd: dict) -> list[dict]:
    n, fps, pairs = vd["n"], vd["fps"], vd["pairs"]
    tol = max(2, int(round(0.1 * fps)))
    found: dict[int, set] = {}

    def add(f, who):
        if 0 < f < n - 1:
            found.setdefault(int(f), set()).add(who)

    for f in vd["cuts_content"]:
        add(f, "content")
    for f in vd["cuts_adaptive"]:
        add(f, "adaptive")
    zooms = zoom_events(vd)
    zoom_at = {}
    for z in zooms:
        for q in range(z["frame"] - tol, z["frame"] + tol + 1):
            zoom_at.setdefault(q, z)
    # punch-in / punch-out: an isolated scale step between two consecutive analysed frames
    idx = sorted(k for k in pairs)
    ls = {k: (math.log(pairs[k][0]) if pair_ok(pairs[k]) else None) for k in idx}
    lim = math.log(1 + PUNCH_STEP)
    for j, k in enumerate(idx):
        v = ls[k]
        if v is None or abs(v) <= lim or not pair_ok(pairs[k], strict=True):
            continue
        nb = [abs(ls[idx[q]]) for q in range(max(0, j - 2), min(len(idx), j + 3)) if q != j and ls[idx[q]] is not None]
        if nb and max(nb) >= 0.5 * abs(v):
            continue  # part of an animated zoom, handled as a zoom event
        add(k, "punch")
    # jump cut on a locked frame: a one-frame drop in edge structure while the frame itself does not move
    drop = 1.0 - vd["encc"]
    for f in range(2, n - 2):
        dv = drop[f]
        if dv < JUMP_EDGE or vd["gncc"][f] >= EFFECT_GNCC:
            continue
        around = [drop[q] for q in range(max(1, f - 8), min(n, f + 9)) if abs(q - f) > 1]
        if not around or dv < 4.0 * max(float(np.median(around)), 0.03) or dv < 2.0 * max(drop[f - 1], drop[f + 1]):
            continue
        p = pairs.get(f)
        if p and pair_ok(p) and abs(math.log(p[0])) < 0.03 and abs(p[1]) < 0.03 and abs(p[2]) < 0.03:
            add(f, "jump")
    # merge detections that point at the same cut, then decide what each one really is
    order = {"content": 0, "punch": 1, "jump": 2, "adaptive": 3}
    frames = sorted(found)
    groups: list[list[int]] = []
    for f in frames:
        if groups and f - groups[-1][-1] <= tol:
            groups[-1].append(f)
        else:
            groups.append([f])
    luma = vd["luma"]
    cuts, effects = [], []
    for g in groups:
        by = set().union(*(found[f] for f in g))
        best = min(g, key=lambda f: (min(order[w] for w in found[f]), f))
        p = pairs.get(best)
        ok = bool(p and pair_ok(p))
        sj = p[0] if (p and pair_ok(p, strict=True)) else None
        gn, en = float(vd["gncc"][best]), float(vd["encc"][best])
        an = vd["ancc"].get(best)
        rec = {"frame": best, "t": r(best / fps, 3), "by": sorted(by, key=lambda w: order[w]),
               "grey_ncc": r(gn, 3), "edge_ncc": r(en, 3), "aligned_edge_ncc": r(an, 3)}
        base_l = float(luma[best - 1])
        peak_l = float(np.max(luma[best:min(n, best + 5)]))
        if peak_l - base_l >= 40:
            # white flash: a cut if the picture after the flash is not the picture before it
            back = next((q for q in range(best + 1, min(n, best + int(fps) + 1)) if luma[q] <= base_l + 12), None)
            same = False
            if back is not None:
                a = cv2.cvtColor(_thumb(vd, best - 1), cv2.COLOR_BGR2GRAY).astype(np.float32)
                b = cv2.cvtColor(_thumb(vd, back), cv2.COLOR_BGR2GRAY).astype(np.float32)
                za, zb = a - a.mean(), b - b.mean()
                same = float((za * zb).mean() / (za.std() * zb.std() + 1e-6)) >= 0.85
            if same:
                effects.append(dict(rec, kind="white flash (no cut under it)", luma_shift=r(peak_l - base_l, 1),
                                    bgr_shift=None))
                continue
            rec.update(kind="flash", scale_jump=None)
            cuts.append(rec)
            continue
        if ok and abs(math.log(p[0])) >= math.log(1 + PUNCH_STEP) - 1e-9:
            z = zoom_at.get(best)
            if z is not None and (an is None or an >= SAME_TIME_ANCC):
                continue  # an animated zoom inside one shot: kept in the zoom list, not a cut
            kind = ("punch-in" if p[0] > 1 else "punch-out") + (" (animated, hides a jump)" if z is not None else "")
            rec.update(kind=kind, scale_jump=r(p[0], 3))
            cuts.append(rec)
            continue
        if (gn >= EFFECT_GNCC and en >= EFFECT_ENCC) or (ok and an is not None and an >= 0.92 and gn >= 0.9):
            dm = vd["meanc"][best] - vd["meanc"][best - 1]
            dl = float(luma[best] - luma[best - 1])
            ek = ("brightness change" if abs(dl) >= 20 else
                  "colour tint change" if (float(np.max(np.abs(dm)) - np.min(np.abs(dm))) >= 4 or float(np.max(np.abs(dm))) >= 10) else
                  "overlay or graphic change")
            effects.append(dict(rec, kind=ek, luma_shift=r(dl, 1), bgr_shift=[r(x, 1) for x in dm]))
            continue
        if ok and an is not None and an >= SAME_TIME_ANCC and (abs(p[1]) >= 0.05 or abs(p[2]) >= 0.05):
            kind = "reframe"  # same moment of the same take, the crop jumps to another spot
        elif ok and abs(p[1]) < 0.05 and abs(p[2]) < 0.05 and en >= 0.2:
            kind = "jump"
        else:
            kind = "hard"
        rec.update(kind=kind, scale_jump=r(sj, 3) if (sj and abs(sj - 1) > 0.02) else None)
        cuts.append(rec)
    vd["effects"] = effects
    vd["zooms"] = zooms
    for k, c in enumerate(cuts, 1):
        c["n"] = k
    return cuts


# ----------------------------------------------------------------------------- camera

def _cross(t, p, q):
    for a, b in zip(t, p):
        if b >= q:
            return a
    return t[-1]


def ease_of(t: list[float], prog: list[float]) -> dict:
    """prog: 0 -> 1 progress of the move over time t (seconds from shot start)."""
    if len(t) < 4:
        return {"ease": "too short to read", "window": None, "speed_thirds": None}
    t0, t1 = _cross(t, prog, 0.03), _cross(t, prog, 0.97)
    if t1 - t0 < 0.15:
        return {"ease": "a near-instant step", "window": [r(t0, 2), r(t1, 2)], "speed_thirds": None}
    tt = np.array(t)
    pp = np.array(prog)
    edges = [t0 + (t1 - t0) * k / 3 for k in range(4)]
    v = []
    for k in range(3):
        a, b = np.interp(edges[k], tt, pp), np.interp(edges[k + 1], tt, pp)
        v.append(max(0.0, (b - a) / ((t1 - t0) / 3)))
    vf, vm, vl = v
    if vm > 1.4 * max(vf, vl, 1e-6):
        e = "slow-fast-slow (ease-in-out)"
    elif vf > 1.6 * max(vl, 1e-6):
        e = "fast start, slow settle (ease-out)"
    elif vl > 1.6 * max(vf, 1e-6):
        e = "slow start, fast finish (ease-in)"
    else:
        e = "linear (steady speed)"
    return {"ease": e, "window": [r(t0, 2), r(t1, 2)], "speed_thirds": [r(x, 2) for x in v]}


def _compose(pairs: dict, i0: int, i1: int, step: int):
    """Compose the per-frame transforms from i0 to i1 (used when the 10 fps sample itself failed)."""
    ls = dx = dy = rot = 0.0
    for k in range(i0 + step, i1 + 1, step):
        p = pairs.get(k)
        if not pair_ok(p):
            return None
        ls += math.log(p[0])
        dx += p[1]
        dy += p[2]
        rot += p[3]
    return math.exp(ls), dx, dy, rot


def camera_for_shot(vd: dict, sf: int, ef: int, punch: dict | None) -> dict:
    fps, pairs, step = vd["fps"], vd["pairs"], vd["step"]
    T = (ef - sf) / fps
    S = [c for c in vd["cams"] if sf <= c[0] and c[1] < ef]
    zev = [z for z in vd.get("zooms", []) if sf <= z["frame"] < ef]
    out = {"move": None, "words": None, "zoom_pct": None, "slow_zoom_pct": None, "zoom_anchor": None,
           "pan_x_pct": None, "pan_y_pct": None, "rotation_deg": None, "peak_speed_pct_s": None,
           "peak_zoom_pct_s": None, "jitter_pct": None, "ease": None, "ease_window": None, "speed_thirds": None,
           "animated_zooms": len(zev), "unreliable": False, "curve": [],
           "punch_from_prev": (punch or {}).get("scale_jump")}
    pre = ""
    if punch:
        sj = punch.get("scale_jump")
        pre = (f"{punch['kind']} ({(sj - 1) * 100:+.0f} %)" if sj else punch["kind"]) + ", then "
    if len(S) < 2:
        out["move"] = pre + ("too short to measure" if T < 0.5 else "unclear (few features)")
        out["words"] = out["move"]
        return out
    smp, fails = [], 0
    for c in S:
        i0, i1, sc, dx, dy, rot, ni, nm = c
        ok = ni >= 12 and nm and ni / nm >= 0.3 and 0.6 < sc < 1.7
        if not ok:
            comp = _compose(pairs, i0, i1, step)
            if comp:
                (sc, dx, dy, rot), ok = comp, True
        if not ok:
            fails += 1
            sc, dx, dy, rot = 1.0, 0.0, 0.0, 0.0
        smp.append((i0, i1, sc, dx * 100, dy * 100, rot))
    a = np.array([x[2] - 1 for x in smp])
    dxs = np.array([x[3] for x in smp])
    dys = np.array([x[4] for x in smp])
    # a zoom about an off-centre point moves the frame centre: fit that anchor so it does not read as a pan
    anchor = None
    ux = uy = 0.0
    if float(np.abs(a).sum()) >= 0.03:
        den = float((a * a).sum()) + 1e-12
        px = min(max(0.5 - float((a * dxs).sum()) / den / 100, -0.25), 1.25)
        py = min(max(0.5 - float((a * dys).sum()) / den / 100, -0.25), 1.25)
        ux, uy = (0.5 - px) * 100, (0.5 - py) * 100
        anchor = [r(px, 2), r(py, 2)]
    rx_steps, ry_steps = dxs - a * ux, dys - a * uy
    t, L, X, Y, R = [(S[0][0] - sf) / fps], [0.0], [0.0], [0.0], [0.0]
    peak_v = peak_z = 0.0
    for k, (i0, i1, sc, _dx, _dy, rot) in enumerate(smp):
        dt = max((i1 - i0) / fps, 1e-6)
        L.append(L[-1] + math.log(sc))
        X.append(X[-1] + rx_steps[k])
        Y.append(Y[-1] + ry_steps[k])
        R.append(R[-1] + rot)
        t.append((i1 - sf) / fps)
        peak_v = max(peak_v, math.hypot(rx_steps[k], ry_steps[k]) / dt)
        peak_z = max(peak_z, abs(sc - 1) * 100 / dt)
    zoom = (math.exp(L[-1]) - 1) * 100
    # slow zoom = what the samples outside the animated zooms add up to (fast zooms smear the 10 fps chain)
    busy = [(z["frame"] - step, int(round(z["end_t"] * fps))) for z in zev]
    slow_l = sum(math.log(x[2]) for x in smp if not any(x[0] < e1 and x[1] > e0 for e0, e1 in busy))
    slow = (math.exp(slow_l) - 1) * 100
    px_, py_ = X[-1], Y[-1]
    pan = math.hypot(px_, py_)
    Xa, Ya = np.array(X), np.array(Y)
    if len(Xa) >= 5:
        kern = np.ones(5) / 5
        rx = Xa - np.convolve(np.pad(Xa, 2, mode="edge"), kern, mode="valid")
        ry = Ya - np.convolve(np.pad(Ya, 2, mode="edge"), kern, mode="valid")
        jit = float(1.4826 * np.median(np.hypot(rx, ry)))  # robust: one fast zoom or pan does not read as shake
    else:
        jit = float(np.std(np.diff(Xa)) + np.std(np.diff(Ya)))
    out.update({"zoom_pct": r(zoom, 2), "slow_zoom_pct": r(slow, 2), "zoom_anchor": anchor, "pan_x_pct": r(px_, 2),
                "pan_y_pct": r(py_, 2), "rotation_deg": r(R[-1], 2), "peak_speed_pct_s": r(peak_v, 1),
                "peak_zoom_pct_s": r(peak_z, 1), "jitter_pct": r(jit, 3), "unreliable": fails > 0.5 * len(S)})
    stride = max(1, len(t) // 60)
    out["curve"] = [[r(t[k], 2), r(math.exp(L[k]), 4), r(X[k], 2), r(Y[k], 2)] for k in range(0, len(t), stride)]
    moves, words = [], []
    ease = None
    for z in zev:
        moves.append(f"{z['kind']} (animated)")
        words.append(f"animated {z['kind']} x{z['scale']:.2f} at +{(z['frame'] - sf) / fps:.1f} s in {z['dur_s']:.2f} s, "
                     f"{z['ease']}")
    if abs(slow) >= ZOOM_PCT:
        kind = "push-in" if slow > 0 else "pull-out"
        moves.append(kind)
        if zev:
            words.append(f"plus a slow {kind} of {abs(slow):.0f} % across the shot")
        else:
            prog = [(x / L[-1]) if L[-1] else 0 for x in L]
            ease = ease_of(t, prog)
            w0, w1 = ease["window"] or [0, T]
            span = f" in {w1 - w0:.1f} s from +{w0:.1f} s" if (w1 - w0) < 0.8 * T else f" over {T:.1f} s"
            words.append(f"{kind} {abs(slow):.0f} %{span}, {ease['ease']}")
    if anchor and (zev or abs(slow) >= ZOOM_PCT):
        words.append(f"zoom anchored at x {anchor[0]:.2f}, y {anchor[1]:.2f} of the frame")
    if pan >= PAN_PCT or peak_v >= WHIP_SPEED:
        cam_x, cam_y = -px_, -py_  # content moves one way, so the camera (or the reframe) moves the other way
        dirn = ("right" if cam_x > 0 else "left") if abs(cam_x) >= abs(cam_y) else ("down" if cam_y > 0 else "up")
        whip = peak_v >= WHIP_SPEED and T < 1.5
        kind = f"whip {dirn}" if whip else f"pan {dirn}"
        u = np.array([px_, py_]) / max(pan, 1e-6)
        proj = [float(np.dot([x, y], u)) for x, y in zip(X, Y)]
        pe = ease_of(t, [q / proj[-1] if proj[-1] else 0 for q in proj])
        ease = ease or pe
        moves.append(kind)
        words.append(f"{kind} {pan:.0f} % of the frame, peak {peak_v:.0f} %/s, {pe['ease']}")
    if jit >= SHAKE_PCT:
        moves.append("handheld shake")
        words.append(f"hand-held shake (jitter {jit:.2f} % of the frame)")
    if not moves:
        moves.append("static")
        words.append("static frame" + (f" (tiny drift {pan:.1f} %, zoom {zoom:+.1f} %)" if (pan > 1 or abs(zoom) > 1) else ""))
    if out["unreliable"]:
        words.append("few trackable features, so treat these numbers loosely")
    if ease:
        out.update({"ease": ease["ease"], "ease_window": ease["window"], "speed_thirds": ease["speed_thirds"]})
    out["move"] = pre + " + ".join(moves)
    out["words"] = pre + "; ".join(words)
    return out


# ----------------------------------------------------------------------------- colour

def palette(px_list: list[np.ndarray], k: int = 5, max_px: int = 8000, seed: int = 0) -> list[dict]:
    if not px_list:
        return []
    data = np.concatenate([p.reshape(-1, 3) for p in px_list]).astype(np.float32)
    if len(data) > max_px:
        data = data[np.random.default_rng(seed).choice(len(data), max_px, replace=False)]
    k = min(k, len(data))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 1.0)
    _, labels, centers = cv2.kmeans(data, k, None, crit, 2, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=k)
    res = []
    for j in np.argsort(-counts):
        b, g, rr = (int(round(v)) for v in centers[j])
        res.append({"hex": f"#{rr:02x}{g:02x}{b:02x}", "share": r(counts[j] / counts.sum(), 3)})
    return res


def colour_words(c: dict) -> str:
    if not c:
        return ""
    lum = "dark" if c["luma"] < 70 else "bright" if c["luma"] > 160 else "mid-tone"
    con = "flat" if c["contrast"] < 40 else "punchy" if c["contrast"] > 65 else "normal contrast"
    sat = "muted" if c["sat"] < 0.2 else "saturated" if c["sat"] > 0.45 else "natural saturation"
    warm = "warm" if c["warmth"] > 12 else "cool" if c["warmth"] < -8 else "neutral"
    return f"{lum}, {con}, {sat}, {warm}"


def colour_block(samples: list[dict], seed: int = 0) -> dict:
    if not samples:
        return {}
    keys = ("luma", "contrast", "sat", "warmth")
    c = {k: float(np.mean([s["c"][k] for s in samples])) for k in keys}
    out = {"luma": r(c["luma"], 1), "contrast": r(c["contrast"], 1), "saturation": r(c["sat"], 3),
           "warmth": r(c["warmth"], 1), "palette": palette([s["px"] for s in samples], seed=seed)}
    out["words"] = colour_words(c)
    return out


# ----------------------------------------------------------------------------- 7. audio

def ffmpeg_pcm(src: Path, sr: int) -> np.ndarray:
    p = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "1",
                        "-ar", str(sr), "-f", "f32le", "pipe:1"], capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip()[:300])
    return np.frombuffer(p.stdout, np.float32).copy()


def loudness(src: Path) -> dict:
    p = run(["ffmpeg", "-nostats", "-hide_banner", "-nostdin", "-i", str(src), "-map", "0:a:0", "-vn",
             "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = p.stderr or ""
    tail = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt

    def grab(pat):
        m = re.search(pat, tail)
        if not m:
            return None
        return None if "inf" in m.group(1) else float(m.group(1))

    return {"integrated_lufs": grab(r"I:\s+(-?[\d.]+|-?inf) LUFS"), "lra_lu": grab(r"LRA:\s+(-?[\d.]+|-?inf) LU"),
            "true_peak_dbfs": grab(r"Peak:\s+(-?[\d.]+|-?inf) dBFS")}


def transcribe(src: Path, model_name: str, log: Log) -> dict:
    from faster_whisper import WhisperModel
    audio = ffmpeg_pcm(src, 16000)
    tries = [("cuda", "float16"), ("cpu", "int8")]
    last = None
    for device, ctype in tries:
        try:
            try:
                model = WhisperModel(model_name, device=device, compute_type=ctype, local_files_only=True)
            except Exception:
                model = WhisperModel(model_name, device=device, compute_type=ctype)
            segs, info = model.transcribe(audio, language=None, word_timestamps=True, vad_filter=True,
                                          condition_on_previous_text=False, beam_size=5)
            out = []
            for s in segs:
                words = [{"start": r(w.start, 3), "end": r(w.end, 3), "word": w.word.strip(), "p": r(w.probability, 3)}
                         for w in (s.words or [])]
                out.append({"start": r(s.start, 3), "end": r(s.end, 3), "text": s.text.strip(), "words": words})
            del model
            return {"model": model_name, "device": device, "compute_type": ctype, "language": info.language,
                    "language_probability": r(info.language_probability, 3), "segments": out}
        except Exception as e:
            last = e
            log.say(f"audio: whisper on {device} failed ({str(e)[:120]}), trying the next option")
    raise RuntimeError(f"faster-whisper failed: {last}")


def audio_features(y: np.ndarray, sr: int, words: list[dict], cuts_t: list[float]) -> dict:
    n_fft, hop = 1024, 256
    if len(y) < n_fft * 4:
        return {"onsets": [], "sfx_candidates": [], "music_guess": "audio too short to read"}
    win = np.hanning(n_fft).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(y, n_fft)[::hop]
    T = len(frames)
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    band = (freqs >= 100) & (freqs <= 8000)
    logS = np.empty((T, n_fft // 2 + 1), np.float32)
    mag_c = np.empty(T, np.float32)
    rms_db = np.empty(T, np.float32)
    flat = np.empty(T, np.float32)
    for a in range(0, T, 2048):
        fr = frames[a:a + 2048]
        X = np.abs(np.fft.rfft(fr * win, axis=1)).astype(np.float32)
        logS[a:a + len(fr)] = np.log1p(100.0 * X)
        P = X[:, band] ** 2 + 1e-12
        flat[a:a + len(fr)] = np.exp(np.mean(np.log(P), axis=1)) / np.mean(P, axis=1)
        mag_c[a:a + len(fr)] = (X * freqs).sum(axis=1) / (X.sum(axis=1) + 1e-9)
        rms_db[a:a + len(fr)] = 20 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-9)
    flux = np.concatenate([[0.0], np.maximum(0.0, np.diff(logS, axis=0)).sum(axis=1)])
    tt = (np.arange(T) * hop + n_fft / 2) / sr
    W = int(0.5 * sr / hop)
    padded = np.pad(flux, W, mode="edge")
    local = np.median(np.lib.stride_tricks.sliding_window_view(padded, 2 * W + 1), axis=1)
    med = float(np.median(flux))
    mad = float(np.median(np.abs(flux - med))) * 1.4826 + 1e-9
    z = (flux - local) / mad
    min_gap = int(0.06 * sr / hop)
    peaks, last = [], -10 ** 9
    for k in np.argsort(-z):
        if z[k] < 8.0:
            break
        lo, hi = max(0, k - 3), min(T, k + 4)
        if flux[k] < flux[lo:hi].max():
            continue
        peaks.append(int(k))
    peaks.sort()
    kept = []
    for k in peaks:
        if kept and k - kept[-1] < min_gap:
            if z[k] > z[kept[-1]]:
                kept[-1] = k
            continue
        kept.append(k)
    starts = np.array([w["start"] for w in words if w.get("start") is not None]) if words else np.array([])
    spans = [(w["start"], w["end"]) for w in words if w.get("start") is not None and w.get("end") is not None]
    onsets, sfx = [], []
    for k in kept:
        t = float(tt[k])
        near_word = bool(len(starts) and np.min(np.abs(starts - t)) <= 0.08)
        inside = any(a - 0.02 <= t <= b + 0.02 for a, b in spans)
        on_cut = any(abs(t - c) <= 0.1 for c in cuts_t)
        cen = float(np.mean(mag_c[k:min(T, k + 4)]))
        rec = {"t": r(t, 3), "strength": r(z[k], 1), "centroid_hz": int(cen),
               "band": "low" if cen < 800 else "mid" if cen < 3500 else "high", "near_word_start": near_word,
               "inside_word": inside, "on_cut": on_cut, "level_dbfs": r(float(np.max(rms_db[k:min(T, k + 8)])), 1)}
        onsets.append(rec)
        if not near_word:
            sfx.append(rec)
    if len(sfx) > 60:
        sfx = sorted(sorted(sfx, key=lambda x: -x["strength"])[:60], key=lambda x: x["t"])
    # music under the voice: level and tonality between words
    guess = {"guess": None, "gap_dbfs": None, "voice_dbfs": None, "gap_flatness": None, "gap_s": 0.0}
    if spans:
        in_word = np.zeros(T, bool)
        for a, b in spans:
            in_word[(tt >= a) & (tt <= b)] = True
        gap = np.zeros(T, bool)
        allw = sorted(spans)
        for (a0, b0), (a1, _b1) in zip(allw, allw[1:]):
            if a1 - b0 >= 0.25:
                gap[(tt >= b0 + 0.06) & (tt <= a1 - 0.06)] = True
        first, lastw = allw[0][0], allw[-1][1]
        if first >= 0.4:
            gap[(tt >= 0.05) & (tt <= first - 0.06)] = True
        if tt[-1] - lastw >= 0.4:
            gap[(tt >= lastw + 0.06) & (tt <= tt[-1] - 0.05)] = True
        voice_db = float(np.median(rms_db[in_word])) if in_word.any() else None
        gap_s = float(gap.sum() * hop / sr)
        if gap_s >= 0.25:
            gap_db = float(np.median(rms_db[gap]))
            gfl = float(np.median(flat[gap]))
        else:
            span = (tt >= first) & (tt <= lastw)
            gap_db = float(np.percentile(rms_db[span], 10)) if span.any() else None
            gfl = float(np.median(flat[span])) if span.any() else None
        diffdb = (voice_db - gap_db) if (voice_db is not None and gap_db is not None) else None
        if gap_db is None:
            g = "unknown"
        elif gap_db < -55:
            g = "no music: near silence between words"
        elif gap_db > -45 and (gfl is not None and gfl < 0.2):
            g = f"music likely under the voice (bed about {diffdb:.0f} dB below the voice)" if diffdb is not None else "music likely under the voice"
        elif gap_db > -40:
            g = "a loud bed under the voice (music or noise)"
        else:
            g = f"quiet bed or room tone ({gap_db:.0f} dBFS between words)"
        if gap_s < 0.25:
            g += "; few gaps between words (tight cut), read from the quietest moments"
        guess = {"guess": g, "gap_dbfs": r(gap_db, 1), "voice_dbfs": r(voice_db, 1), "gap_flatness": r(gfl, 3),
                 "gap_s": r(gap_s, 2)}
    else:
        lvl = float(np.median(rms_db))
        guess = {"guess": f"no speech found; the sound is music or effects only (median {lvl:.0f} dBFS)"
                          if lvl > -50 else "no speech and near silence", "gap_dbfs": None, "voice_dbfs": None,
                 "gap_flatness": r(float(np.median(flat)), 3), "gap_s": None}
    return {"onsets_total": len(onsets), "sfx_candidates": sfx, "music": guess}


# ----------------------------------------------------------------------------- 4. sheets

def _thumb(vd, i):
    i = int(min(max(i, 0), vd["n"] - 1))
    return cv2.imdecode(np.frombuffer(vd["thumbs"][i], np.uint8), cv2.IMREAD_COLOR)


def _label(img, text, colour=(255, 255, 255), scale=0.42):
    cv2.putText(img, text, (4, img.shape[0] - 6), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, (4, img.shape[0] - 6), cv2.FONT_HERSHEY_SIMPLEX, scale, colour, 1, cv2.LINE_AA)


def _cell(vd, i, text, border=None):
    th = _thumb(vd, i)
    cell = np.full((th.shape[0] + 20, th.shape[1], 3), 24, np.uint8)
    cell[:th.shape[0]] = th
    _label(cell, text)
    if border is not None:
        cv2.rectangle(cell, (0, 0), (cell.shape[1] - 1, th.shape[0] - 1), border, 3)
    return cell


def strip(vd, frames: list[int], marks: dict[int, tuple], title: str) -> np.ndarray:
    fps = vd["fps"]
    cells = [_cell(vd, f, f"{fmt_t(f / fps, 2)} f{f}", marks.get(f)) for f in frames]
    cw, ch = cells[0].shape[1], cells[0].shape[0]
    gap = 4
    max_cols = max(1, min(len(cells), (SHEET_MAX_W - gap) // (cw + gap)))
    rows = math.ceil(len(cells) / max_cols)
    cols = math.ceil(len(cells) / rows)  # balanced rows
    W = cols * (cw + gap) + gap
    H = 30 + rows * (ch + gap) + gap
    sheet = np.full((H, W, 3), 16, np.uint8)
    cv2.putText(sheet, title, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 235, 235), 1, cv2.LINE_AA)
    for k, c in enumerate(cells):
        y = 30 + (k // cols) * (ch + gap)
        x = gap + (k % cols) * (cw + gap)
        sheet[y:y + ch, x:x + cw] = c
    return sheet


def shots_pages(vd, shots: list[dict]) -> list[np.ndarray]:
    fps = vd["fps"]
    off = int(round(0.1 * fps))
    pages = []
    for p0 in range(0, len(shots), SHOTS_PER_PAGE):
        rows = []
        for s in shots[p0:p0 + SHOTS_PER_PAGE]:
            sf, ef = s["start_frame"], s["end_frame"]
            picks = [min(sf + off, ef - 1), (sf + ef - 1) // 2, max(ef - 1 - off, sf)]
            names = ["start", "mid", "end"]
            cells = [_cell(vd, f, f"#{s['n']} {names[k]} {fmt_t(f / fps)}") for k, f in enumerate(picks)]
            ch = cells[0].shape[0]
            lab = np.full((ch, 190, 3), 30, np.uint8)
            lines = [f"SHOT {s['n']}", f"{fmt_t(s['start'])} > {fmt_t(s['end'])}", f"{s['dur']:.2f} s"]
            words = (s["camera"]["move"] or "").split(" ")
            line = ""
            for w in words:
                if len(line) + len(w) > 22:
                    lines.append(line.strip())
                    line = ""
                line += w + " "
            if line.strip():
                lines.append(line.strip())
            if s["text"]["flag"]:
                lines.append("TEXT ON SCREEN")
            for k, tx in enumerate(lines[:9]):
                cv2.putText(lab, tx, (8, 24 + 22 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.5 if k else 0.62,
                            (255, 255, 255) if k else (90, 200, 255), 1, cv2.LINE_AA)
            rows.append(np.hstack([lab] + [np.hstack([np.full((ch, 4, 3), 16, np.uint8), c]) for c in cells]))
        W = max(rw.shape[1] for rw in rows)
        sheet = np.vstack([np.hstack([rw, np.full((rw.shape[0], W - rw.shape[1], 3), 16, np.uint8)])
                           for rw in sum(([rw, np.full((4, rw.shape[1], 3), 16, np.uint8)] for rw in rows), [])])
        pages.append(sheet)
    return pages


# ----------------------------------------------------------------------------- 9. outputs

def write_md(d: Path, B: dict) -> Path:
    pr, st, au = B["probe"], B["stats"], B["audio"]
    lo = au.get("loudness") or {}
    tr = au.get("transcript") or {}
    L = []
    title = B["source"].get("title") or d.name
    L.append(f"# Style Lens: {title}")
    L.append("")
    src = B["source"].get("url") or B["source"].get("file") or ""
    L.append(f"- Source: {src}" + (f" ({B['source'].get('uploader')})" if B["source"].get("uploader") else ""))
    L.append(f"- Size: {pr['width']}x{pr['height']}, {pr['fps']} fps ({pr['fps_float']}){', variable frame rate' if pr['vfr'] else ''}, "
             f"{pr['codec']} {pr['bit_depth']}-bit, {pr['duration']:.2f} s")
    L.append(f"- Shots: {st['shots']}, average shot {st['avg_shot_s']:.2f} s, {st['cuts_per_10s']:.1f} cuts per 10 s "
             f"({st['cuts_by_kind_words']}); {st.get('zoom_events', 0)} animated zoom(s); "
             f"{st.get('effects', 0)} colour/overlay effect(s)")
    L.append(f"- Loudness: {lo.get('integrated_lufs')} LUFS integrated, true peak {lo.get('true_peak_dbfs')} dBFS, "
             f"LRA {lo.get('lra_lu')} LU" if lo else "- Loudness: no audio")
    L.append(f"- Speech: {au.get('words', 0)} words, {au.get('wpm') or 0:.0f} wpm, language {tr.get('language')}"
             if tr else f"- Speech: {au.get('transcript_error') or 'none'}")
    L.append(f"- Music: {(au.get('music') or {}).get('guess') or 'n/a'}")
    lg = pr["log"]
    L.append(f"- Log / HLG: {'YES, ' + lg['kind'] + ' (' + lg['why'] + ')' if lg['flag'] else 'no'}"
             f" (transfer {pr['color_transfer'] or 'unset'}, primaries {pr['color_primaries'] or 'unset'})")
    L.append(f"- Colour overall: {B['colour'].get('words', '')}; palette "
             + " ".join(p["hex"] for p in B["colour"].get("palette", [])))
    L.append(f"- Camera: {B['camera_summary']}")
    L.append(f"- Made by lens.py in {B['timing']['total_s']:.0f} s ({B['analysis']['mode']} pass)")
    L.append("")
    L.append("## Shots")
    L.append("")
    L.append("| # | start | dur | cut in | camera move | palette | text |")
    L.append("|---|---|---|---|---|---|---|")
    for s in B["shots"]:
        cut = s.get("cut_in") or "start"
        txt = ("yes " + "/".join(s["text"]["zones"]) + f" (read {fmt_t(s['text']['best_t'])})") if s["text"]["flag"] else ""
        pal = " ".join(p["hex"] for p in s["colour"].get("palette", []))
        L.append(f"| {s['n']} | {fmt_t(s['start'])} | {s['dur']:.2f} | {cut} | {s['camera']['words']} | {pal} | {txt} |")
    L.append("")
    zl = B.get("zooms") or []
    L.append("## Animated zooms (inside a shot, not cuts)")
    L.append("")
    if zl:
        for z in zl:
            L.append(f"- {fmt_t(z['t'])} {z['kind']} x{z['scale']} in {z['dur_s']:.2f} s, {z['ease']} "
                     f"(first frame {z['first_frame_share'] * 100:.0f} % of the move; per frame {z['per_frame_pct']} %)")
    else:
        L.append("(none found)")
    L.append("")
    eff = B.get("effects") or []
    L.append("## Effects (the picture stayed, colour or overlay changed)")
    L.append("")
    if eff:
        for e in eff:
            L.append(f"- {fmt_t(e['t'])} {e['kind']} (luma {e['luma_shift']:+.0f}"
                     + (f", BGR shift {e['bgr_shift']})" if e.get("bgr_shift") else ")"))
    else:
        L.append("(none found)")
    L.append("")
    L.append("## Sheets")
    L.append("")
    for k, v in B["sheets"].items():
        if isinstance(v, list):
            for x in v:
                L.append(f"- `{x['file']}`: {x['what']}")
    L.append("")
    L.append("## Transcript")
    L.append("")
    if tr and tr.get("segments"):
        for s in tr["segments"]:
            L.append(f"- {fmt_t(s['start'])} to {fmt_t(s['end'])}  {s['text']}")
    else:
        L.append("(no speech)")
    L.append("")
    L.append("## Candidate SFX hits (strong onsets away from word starts)")
    L.append("")
    sfx = au.get("sfx_candidates") or []
    if sfx:
        L.append("| time | strength | band | on a cut | note |")
        L.append("|---|---|---|---|---|")
        for o in sfx:
            note = "inside a word, may be speech" if o["inside_word"] else ""
            L.append(f"| {fmt_t(o['t'])} | {o['strength']} | {o['band']} ({o['centroid_hz']} Hz) | "
                     f"{'yes' if o['on_cut'] else ''} | {note} |")
    else:
        L.append("(none)")
    L.append("")
    L.append("## Moves (Claude fills this)")
    L.append("")
    L.append("Format: `0:00.8 | what happens | how, measured`")
    L.append("")
    L.append("## Build spec")
    L.append("")
    p = d / "BREAKDOWN.md"
    p.write_text(clean("\n".join(L)) + "\n", encoding="utf-8", newline="\n")
    return p


def main(argv=None) -> int:
    setup_console()
    ap = argparse.ArgumentParser(description="CrewCut Style Lens", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="See the docstring at the top of lens.py for the outputs.")
    ap.add_argument("input", help="video URL or file")
    ap.add_argument("--slug")
    ap.add_argument("--at", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--home", default=str(DEFAULT_HOME))
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    log = Log(args.json)
    home = Path(args.home)
    if args.slug:
        args.slug = slugify(args.slug) or args.slug
    timing = {}
    tq = time.time()

    def lap(name):
        nonlocal tq
        timing[name] = r(time.time() - tq, 2)
        tq = time.time()

    try:
        d, src, info = get_source(args, home, log)
        lap("source_s")
        pr = probe(src)
        if info.get("duration") is None:
            info["duration"] = pr["duration"]
        write_json(d / "info.json", info)
        log.say(f"probe: {pr['width']}x{pr['height']} {pr['fps']} fps {pr['duration']:.2f} s {pr['codec']} "
                f"{pr['bit_depth']}-bit, transfer {pr['color_transfer'] or 'unset'}"
                + (f", LOG/HLG: {pr['log']['kind']}" if pr["log"]["flag"] else ""))
        lap("probe_s")
        log.say("frames: one decode pass (scene detectors, ORB transforms, thumbnails, colour and text samples)...")
        vd = decode_pass(src, pr, args.all, log)
        fps = vd["fps"]
        lap("decode_s")
        cuts = find_cuts(vd)
        bounds = [0] + [c["frame"] for c in cuts] + [vd["n"]]
        cut_by_frame = {c["frame"]: c for c in cuts}
        shots = []
        for k in range(len(bounds) - 1):
            sf, ef = bounds[k], bounds[k + 1]
            c_in = cut_by_frame.get(sf)
            punch = c_in if (c_in and c_in["kind"].startswith(("punch", "reframe"))) else None
            cam = camera_for_shot(vd, sf, ef, punch)
            smp = [s for s in vd["samples"] if sf <= s["i"] < ef]
            if not smp:  # very short shot: sample its middle frame from the thumbnails
                mid = (sf + ef - 1) // 2
                th = _thumb(vd, mid)
                sm = cv2.resize(th, (max(16, vd["AW"] // 4), max(16, vd["AH"] // 4)), interpolation=cv2.INTER_AREA)
                smp = [{"i": mid, "px": sm, "c": colour_stats(sm), "text": {"lines": 0, "area": 0.0, "zones": [], "flag": False}}]
            best = max(smp, key=lambda s: s["text"]["area"])
            flash = (ef - sf) <= max(2, round(0.12 * fps)) and float(np.mean(vd["luma"][sf:ef])) > 200
            shots.append({
                "n": k + 1, "start_frame": sf, "end_frame": ef, "start": r(sf / fps, 3), "end": r(ef / fps, 3),
                "dur": r((ef - sf) / fps, 3), "cut_in": (c_in["kind"] if c_in else None), "flash_frame": bool(flash),
                "camera": cam, "colour": colour_block(smp, seed=k),
                "effects": [e["t"] for e in vd["effects"] if sf <= e["frame"] < ef],
                "zooms": [z["t"] for z in vd["zooms"] if sf <= z["frame"] < ef],
                "text": {"flag": any(s["text"]["flag"] for s in smp), "best_t": r(best["i"] / fps, 2),
                         "zones": sorted({z for s in smp if s["text"]["flag"] for z in s["text"]["zones"]}),
                         "max_lines": max(s["text"]["lines"] for s in smp), "max_area": r(best["text"]["area"], 4)},
            })
        dur = vd["n"] / fps
        kinds = {}
        for c in cuts:
            kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        moves = {}
        for s in shots:
            base_move = s["camera"]["move"].split(", then ")[-1]
            moves[base_move] = moves.get(base_move, 0) + 1
        stats = {"shots": len(shots), "cuts": len(cuts), "avg_shot_s": r(dur / max(len(shots), 1), 3),
                 "cuts_per_10s": r(len(cuts) / dur * 10 if dur else 0, 2), "cuts_by_kind": kinds,
                 "cuts_by_kind_words": ", ".join(f"{v} {k}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])) or "no cuts"}
        stats["effects"] = len(vd["effects"])
        stats["zoom_events"] = len(vd["zooms"])
        log.say(f"cuts: {len(cuts)} ({stats['cuts_by_kind_words']}); {len(vd['zooms'])} animated zoom(s); "
                f"{len(vd['effects'])} effect(s) that kept the picture; "
                f"scene detectors {len(vd['cuts_content'])} content, {len(vd['cuts_adaptive'])} adaptive; "
                f"{len(shots)} shots, average {stats['avg_shot_s']:.2f} s")
        lap("cuts_camera_colour_s")

        # sheets
        sh = d / "sheets"
        if sh.exists():
            for old in sh.glob("*.jpg"):
                old.unlink()
        sheets = {"shots": [], "cuts": [], "at": [], "shot_strips": []}
        for k, pg in enumerate(shots_pages(vd, shots)):
            name = "shots.jpg" if k == 0 else f"shots_{k + 1}.jpg"
            imwrite(sh / name, pg)
            a = k * SHOTS_PER_PAGE + 1
            sheets["shots"].append({"file": f"sheets/{name}", "what": f"shots {a} to {min(a + SHOTS_PER_PAGE - 1, len(shots))}: start+0.1 s, middle, end-0.1 s"})
        w2 = int(round(0.2 * fps))
        nd = 3 if len(cuts) > 99 else 2
        for c in cuts:
            f = c["frame"]
            frames = list(range(max(0, f - w2), min(vd["n"], f + w2 + 1)))
            name = f"cut_{c['n']:0{nd}d}.jpg"
            title = f"CUT {c['n']} at {fmt_t(c['t'], 3)} (frame {f}): {c['kind']} by {'+'.join(c['by'])}" + \
                    (f", scale x{c['scale_jump']}" if c["scale_jump"] else "")
            imwrite(sh / name, strip(vd, frames, {f: (40, 40, 230)}, title))
            sheets["cuts"].append({"file": f"sheets/{name}", "what": f"cut {c['n']} at {fmt_t(c['t'], 3)}, {c['kind']}, every frame -0.2 to +0.2 s"})
        ats = [parse_time(x) for x in args.at.split(",") if x.strip()]
        w1 = int(round(1.0 * fps))
        for t in ats:
            if t > dur:
                log.say(f"sheets: --at {fmt_t(t)} is past the end ({fmt_t(dur)}), skipped")
                continue
            f = int(round(t * fps))
            frames = list(range(max(0, f - w1), min(vd["n"], f + w1 + 1)))
            m, s = int(t // 60), t - 60 * int(t // 60)
            tag = f"{m:02d}-{int(s):02d}" + (f".{int(round((s - int(s)) * 10))}" if abs(s - round(s)) > 0.05 else "")
            name = f"at_{tag}.jpg"
            imwrite(sh / name, strip(vd, frames, {f: (0, 220, 255)}, f"AT {fmt_t(t)} (frame {f}): every frame -1 to +1 s"))
            sheets["at"].append({"file": f"sheets/{name}", "what": f"every frame from {fmt_t(max(0, t - 1))} to {fmt_t(t + 1)}"})
        if args.all:
            half = max(1, int(round(0.5 * fps)))
            off = int(round(0.1 * fps))
            for s in shots:
                sf, ef = s["start_frame"], s["end_frame"]
                frames = sorted(set([min(sf + off, ef - 1)] + list(range(sf + half, ef - off, half)) + [max(ef - 1 - off, sf)]))
                name = f"shot_{s['n']:0{nd}d}.jpg"
                imwrite(sh / name, strip(vd, frames, {}, f"SHOT {s['n']} {fmt_t(s['start'])} to {fmt_t(s['end'])}: a frame every 0.5 s, {s['camera']['move']}"))
                sheets["shot_strips"].append({"file": f"sheets/{name}", "what": f"shot {s['n']}, a frame every 0.5 s"})
        log.say(f"sheets: {sum(len(v) for v in sheets.values())} written to {sh}")
        lap("sheets_s")

        # audio
        audio = {"has_audio": bool(pr["audio"])}
        words = []
        if pr["audio"]:
            audio["loudness"] = loudness(src)
            log.say(f"audio: {audio['loudness'].get('integrated_lufs')} LUFS, true peak {audio['loudness'].get('true_peak_dbfs')} dBFS")
            lap("loudness_s")
            try:
                log.say(f"audio: transcribing with faster-whisper {args.whisper_model}...")
                trn = transcribe(src, args.whisper_model, log)
                trn["duration"] = r(dur, 3)
                write_json(d / "transcript.json", trn)
                words = [w for s in trn["segments"] for w in s["words"]]
                span = (words[-1]["end"] - words[0]["start"]) if words else 0
                audio["transcript"] = {"file": "transcript.json", "language": trn["language"],
                                       "language_probability": trn["language_probability"], "device": trn["device"],
                                       "model": trn["model"], "segments": [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in trn["segments"]]}
                audio["words"] = len(words)
                audio["speech_span_s"] = r(span, 2)
                audio["wpm"] = r(len(words) / (span / 60), 1) if span > 0 else 0
                audio["wpm_whole_video"] = r(len(words) / (dur / 60), 1) if dur else 0
                log.say(f"audio: {len(words)} words, {audio['wpm']} wpm, language {trn['language']} on {trn['device']}")
            except Exception as e:
                audio["transcript_error"] = clean(str(e))[:300]
                log.say(f"audio: transcript failed: {audio['transcript_error']}")
            lap("whisper_s")
            y = ffmpeg_pcm(src, 22050)
            feat = audio_features(y, 22050, words, [c["t"] for c in cuts])
            audio.update(feat)
            log.say(f"audio: {feat.get('onsets_total', 0)} strong onsets, {len(feat['sfx_candidates'])} away from word starts; "
                    f"{feat['music']['guess']}")
            lap("onsets_s")
        else:
            audio["music"] = {"guess": "no audio stream"}
            audio["sfx_candidates"] = []

        # overall colour, text frames, camera summary
        overall = colour_block(vd["samples"], seed=99)
        text_frames = sorted(({"t": r(s["i"] / fps, 2), "lines": s["text"]["lines"], "area": r(s["text"]["area"], 4),
                               "zones": s["text"]["zones"]} for s in vd["samples"] if s["text"]["flag"]),
                             key=lambda x: -x["area"])[:40]
        cam_summary = ", ".join(f"{v} {k}" for k, v in sorted(moves.items(), key=lambda x: -x[1]))
        pr_out = {k: v for k, v in pr.items() if not k.startswith("_")}
        timing["total_s"] = r(time.time() - log.t0, 1)
        B = {
            "version": VERSION, "made_at": datetime.now(LOCAL_TZ).isoformat(timespec="seconds"), "tool": "lens.py",
            "slug": d.name, "source": {k: v for k, v in info.items() if k != "ident"} | {"file_in_research": src.name},
            "probe": pr_out,
            "analysis": {"mode": "dense" if args.all else "light", "analysis_size": [vd["AW"], vd["AH"]],
                         "thumb_size": [vd["TW"], vd["TH"]], "frames": vd["n"], "orb_step_frames": vd["step"],
                         "camera_step_frames": vd["cam_k"], "sample_step_frames": vd["smp_k"],
                         "punch_step": PUNCH_STEP, "scene_cuts_content": vd["cuts_content"],
                         "scene_cuts_adaptive": vd["cuts_adaptive"]},
            "stats": stats, "cuts": cuts, "zooms": vd["zooms"], "effects": vd["effects"], "shots": shots, "colour": overall, "camera_summary": cam_summary,
            "audio": audio, "text_frames": text_frames, "sheets": sheets, "timing": timing,
        }
        write_json(d / "breakdown.json", B)
        md = write_md(d, B)
        log.say(f"done in {timing['total_s']} s: {d}")
        if args.json:
            print(json.dumps({"ok": True, "dir": str(d), "breakdown": str(d / "breakdown.json"), "md": str(md),
                              "stats": stats, "loudness": audio.get("loudness"), "wpm": audio.get("wpm"),
                              "log": pr_out["log"], "sheets": sheets, "timing": timing}, ensure_ascii=False, indent=2))
        else:
            print(clean(f"\nShots {stats['shots']}, cuts {stats['cuts']} ({stats['cuts_by_kind_words']}), average shot "
                        f"{stats['avg_shot_s']:.2f} s. Camera: {cam_summary}."))
            print(f"Read: {md}")
            print(f"Sheets: {sh}")
        return 0
    except SystemExit as e:
        if isinstance(e.code, str):
            log.say(e.code)
            if args.json:
                print(json.dumps({"ok": False, "error": clean(e.code)}, ensure_ascii=False))
            return 1
        raise
    except KeyboardInterrupt:
        log.say("stopped")
        return 130


if __name__ == "__main__":
    sys.exit(main())
