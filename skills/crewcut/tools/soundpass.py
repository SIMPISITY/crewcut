"""CrewCut sound pass: the ears for a draft (optional; uses earshot, github.com/Leonxlnx/earshot).

  python soundpass.py FILE.mp4 [FILE2.mp4 ...] [--sheets DIR] [--json OUT.json]
         [--lufs -23 -19] [--tp -1] [--hole 0.7] [--sharp -2.5] [--sync]

For every file: integrated loudness, true peak, clipping, stereo width, holes in the sound, the sharpest single sounds
(peak level and time), (with --sync) hits 2 or more frames off a cut, and where to listen. It measures and points; it never
says a mix sounds good, and it changes nothing. Default targets suit voice-led social edits (whole mix -23 to -19 LUFS,
true peak at or below -1 dBTP), not earshot's launch-film scorecard. About 10 s per 30 s video after the models have loaded.

earshot lives in its own virtual environment at HOME/tools/earshot (HOME is ~/CrewCut or CREWCUT_HOME): the script re-runs
itself inside venv/Scripts/python.exe on Windows or venv/bin/python on macOS and Linux.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CREWCUT_HOME") or (Path.home() / "CrewCut")).expanduser() / "tools" / "earshot"
VENV_PY = ROOT / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def reexec():
    """run again inside earshot's own Python, with its model cache and without any cloud key"""
    if not VENV_PY.exists():
        sys.exit(f"earshot is not installed ({VENV_PY} is missing)")
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
    env.update(EARSHOT_HOME=str(ROOT / "home"), EARSHOT_THREADS=env.get("EARSHOT_THREADS", "4"), PYTHONUTF8="1",
               EARSHOT_OFFLINE="1", CREWCUT_SOUNDPASS="1")
    sys.exit(subprocess.call([str(VENV_PY), "-I", str(Path(__file__).resolve()), *sys.argv[1:]], env=env))


def tc(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def one(api, path: str, a) -> dict:
    d = api.timeline(path, detail="low")
    L, fps = d["loudness"], d.get("fps") or 30.0
    ev = d.get("events") or []
    look, ok = [], []
    lufs, tp = L.get("integrated_lufs"), L.get("true_peak_dbtp")
    (ok if a.lufs[0] <= lufs <= a.lufs[1] else look).append(f"loudness {lufs} LUFS (whole mix; target {a.lufs[0]:g} to {a.lufs[1]:g})")
    (ok if tp <= a.tp else look).append(f"true peak {tp} dBTP (limit {a.tp:g})")
    clip = (L.get("clipping") or {}).get("runs", 0)
    (ok if not clip else look).append(f"clipping runs {clip}")
    dur = d["duration"]
    holes = [s for s in L.get("silences") or [] if s["dur"] >= a.hole]
    inner = [s for s in holes if s["end"] < dur - 0.3]
    tail = [s for s in holes if s["end"] >= dur - 0.3]
    if inner:
        look.append("drops in the sound: " + ", ".join(f"{tc(s['start'])} for {s['dur']:.1f} s ({s['level_lufs']:.0f} LUFS)" for s in inner))
    if tail:
        s = tail[-1]
        look.append(f"quiet ending: last {s['dur']:.1f} s at {s['level_lufs']:.0f} LUFS (no abrupt or empty ending)")
    peaks = sorted((e for e in ev if e.get("peak_dbfs") is not None), key=lambda e: -e["peak_dbfs"])
    med = sorted(e["peak_dbfs"] for e in peaks)[len(peaks) // 2] if peaks else 0
    sharp = []
    for e in peaks:
        if e["peak_dbfs"] >= med + 8 and e["peak_dbfs"] > a.sharp and all(abs(e["t"] - s["t"]) > 0.4 for s in sharp):
            sharp.append(e)
        if len(sharp) == 5:
            break
    if sharp:
        look.append("sharpest sounds (is it a word, the footage or a loud SFX?): "
                    + ", ".join(f"{tc(e['t'])} peak {e['peak_dbfs']:.1f} dBFS" for e in sorted(sharp, key=lambda e: e["t"])))
    items = ((d.get("sync") or {}).get("cuts") or {}).get("items") or []
    off = [i for i in items if i.get("offset_ms") is not None and 2000 / fps <= abs(i["offset_ms"]) <= 250
           and (i.get("event_prominence_db") or 0) >= 12]
    if off and a.sync:
        look.append("strong sound near a cut but not on it: "
                    + ", ".join(f"cut {tc(i['t'])} sound {i['offset_ms']:+.0f} ms" for i in off))
    sec = [f"{tc(s['start'])}-{tc(s['end'])} {((s.get('music_genre') or [{}])[0]).get('tag', '?')}?" for s in d.get("sections") or []]
    width = None
    try:
        m = api.measure(path)
        st = m.get("stereo") or {}
        width = st.get("side_minus_mid_db", st.get("side_db"))
    except Exception:
        pass
    return {"file": path, "duration": round(dur, 2), "look": look, "ok": ok, "cuts": len(d.get("cuts") or []),
            "sections": sec, "stereo": width, "summary": d.get("summary")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--sheets", help="write one annotated PNG per file into this folder (frames, waveform, hits)")
    ap.add_argument("--json")
    ap.add_argument("--lufs", nargs=2, type=float, default=[-23.0, -19.0])
    ap.add_argument("--tp", type=float, default=-1.0)
    ap.add_argument("--hole", type=float, default=0.7)
    ap.add_argument("--sharp", type=float, default=-2.5, help="name single sounds peaking above this (dBFS)")
    ap.add_argument("--sync", action="store_true", help="also list strong sounds beside a cut (SFX-led films; noise in talking videos)")
    a = ap.parse_args()
    for f in a.files:
        if not Path(f).is_file():
            sys.exit(f"not found: {f}")
    if os.environ.get("CREWCUT_SOUNDPASS") != "1":
        reexec()
    from earshot import api
    out = []
    for f in a.files:
        r = one(api, str(Path(f).resolve()), a)
        out.append(r)
        print(f"\n{Path(f).name}  ({r['duration']} s, {r['cuts']} cuts)", flush=True)
        for x in r["ok"]:
            print("  ok    " + x)
        for x in r["look"]:
            print("  LOOK  " + x)
        if a.sheets:
            Path(a.sheets).mkdir(parents=True, exist_ok=True)
            png = str(Path(a.sheets).resolve() / (Path(f).stem + "_sound.png"))
            api.sheet(str(Path(f).resolve()), png, detail="low")
            print("  sheet " + png)
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nMeasured, not heard by a person: list the LOOK lines for the user to listen to.")


if __name__ == "__main__":
    main()
