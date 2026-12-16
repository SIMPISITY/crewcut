"""Smoke test of an installed CrewCut (CI runs it on Windows, macOS and Linux after install.py --profile).

    python scripts/smoke_test.py --profile DIR [--port 4799]

Checks, in order: the skill and the starter looks are in place, doctor passes, a project is created, a draft goes into
review, the studio starts and answers, a note drawn on a frame is saved and submitted, Claude's side sees it in the
inbox, writes the note's composite frame, replies, and the note turns Updated. Stops the studio it started.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

WIN = os.name == "nt"
failures: list[str] = []


def ok(cond: bool, what: str) -> bool:
    print(("PASS  " if cond else "FAIL  ") + what, flush=True)
    if not cond:
        failures.append(what)
    return cond


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--port", type=int, default=4799)
    a = ap.parse_args()
    profile = Path(a.profile).resolve()
    home = profile / "CrewCut"
    engine = profile / ".claude" / "skills" / "crewcut"
    py = home / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")
    py = py if py.exists() else Path(sys.executable)
    env = dict(os.environ, CREWCUT_HOME=str(home), CREWCUT_PORT=str(a.port), PYTHONUTF8="1")
    base = f"http://127.0.0.1:{a.port}"

    def crew(*args: str) -> subprocess.CompletedProcess:
        r = subprocess.run([str(py), str(engine / "tools" / "crew.py"), *args], env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"  crew {' '.join(args)} -> exit {r.returncode}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        return r

    def http(method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8")
            return json.loads(raw) if r.headers.get("Content-Type", "").startswith("application/json") else raw

    ok((engine / "SKILL.md").exists(), "crewcut skill installed")
    looks = sorted(p.parent.name for p in (home / "looks").glob("*/look.json"))
    ok(len(looks) >= 6, f"starter looks seeded ({', '.join(looks)})")
    tools = [p.name for p in (profile / ".claude" / "skills").iterdir() if (p / ".crewcut-source").exists()]
    ok(len(tools) >= 10, f"{len(tools)} skills installed by CrewCut")

    ok(crew("doctor").returncode == 0, "doctor passes")
    r = crew("new", "Smoke Test", "--format", "reel", "--look", "core", "--route", "external")
    if not ok(r.returncode == 0, "project created"):
        return 1
    pid_proj = "smoke-test"

    tmp = Path(tempfile.mkdtemp(prefix="crewcut-smoke-"))
    draft = tmp / "draft.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30",
                    "-t", "3", "-pix_fmt", "yuv420p", str(draft)], check=False)
    ok(draft.exists(), "test draft rendered with ffmpeg")
    ok(crew("review", pid_proj, "--video", str(draft)).returncode == 0, "draft put in review (external route)")

    r = crew("open", "--port", str(a.port))
    started = re.search(r"PID (\d+)", r.stdout or "")
    if not ok(r.returncode == 0, "studio started"):
        return 1
    try:
        state = http("GET", "/api/state")
        ok(state.get("app") == "CrewCut Studio", "studio answers /api/state")
        ok("CrewCut Studio" in http("GET", "/"), "studio page loads")
        api_looks = http("GET", "/api/looks")
        n_looks = len(api_looks if isinstance(api_looks, list) else api_looks.get("looks", []))
        ok(n_looks >= 6, f"studio lists {n_looks} looks")
        proj = http("GET", f"/api/projects/{pid_proj}")
        proj = proj.get("project", proj)
        ok(proj.get("status") == "in_review", "project shows as in review")

        note = {"id": "n_smoke0001", "t": 1.5, "text": "Make the title bigger",
                "shapes": [{"type": "circle", "points": [[0.4, 0.4], [0.6, 0.55]], "color": "#ff5a36"}]}
        saved = http("PUT", f"/api/projects/{pid_proj}/notes", {"notes": [note]})
        ok(saved.get("saved") == 1, "note drawn on a frame is saved as a draft")
        http("POST", f"/api/projects/{pid_proj}/submit", {})
        inbox = json.loads(crew("inbox", "--json").stdout or "[]")
        ok(any(e.get("kind") == "notes" and e.get("project") == pid_proj for e in inbox), "Submit all reaches the inbox")
        notes = crew("notes", pid_proj, "--json")
        ok(notes.returncode == 0 and "Make the title bigger" in notes.stdout, "notes are read on Claude's side")
        snaps = list((home / "AI Edited Content").glob("*/working/review/snaps/n_smoke0001*.png"))
        ok(bool(snaps), "composite of the noted frame written")
        ok(crew("reply", pid_proj, "n_smoke0001", "Title is 20% bigger now").returncode == 0, "reply sent")
        after = http("GET", f"/api/projects/{pid_proj}/notes")
        st = next((n.get("status") for n in after.get("notes", []) if n.get("id") == "n_smoke0001"), None)
        ok(st == "updated", f"note turned Updated (status {st})")
        ok(crew("done", "all").returncode == 0, "inbox events marked done")
    finally:
        if started:
            pid = int(started.group(1))
            if WIN:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
            else:
                try:
                    os.killpg(pid, signal.SIGTERM)
                except OSError:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
    print(f"\n{len(failures)} failure(s)" if failures else "\nall checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
