"""Maintainers only: resolve every upstream tool skill to a pinned commit and write tool-skills.json.

    python scripts/pin_tool_skills.py            pin each repo's current default-branch commit
    python scripts/pin_tool_skills.py --check    only verify that every pinned skill still resolves

The installer fetches tool skills from their original repositories at these commits, so the CrewCut repo never ships
anyone else's code and an upstream change can only reach users after a maintainer re-pins and reviews it.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import install  # noqa: E402  (shares the resolver with the installer)

# repo -> {skill name: tier}. "core" is what the crew uses most; "full" adds the rest.
WANTED: dict[str, dict[str, str]] = {
    "heygen-com/hyperframes": {"hyperframes": "core", "hyperframes-cli": "core", "hyperframes-registry": "core",
                               "media-use": "core", "figma": "full", "remotion-to-hyperframes": "full",
                               "slideshow": "full"},
    "kajisho5/ffmpeg-skill": {"ffmpeg-skill": "core"},
    "Leonxlnx/earshot": {"earshot": "core", "real-sound": "core"},
    "daymade/claude-code-skills": {"youtube-downloader": "core"},
    "kurbaitaev/ghost-editor": {"ghost-editor": "full"},
    "iart-ai/tiktok-video-skills": {"caption-animation": "core", "short-form-video": "core", "lower-thirds": "full",
                                    "countdown-video": "full"},
    "iart-ai/kinetic-typography-skills": {"kinetic-typography": "core"},
    "iart-ai/b-roll-skills": {"talking-head-b-roll": "core"},
    "iart-ai/motion-design-skills": {"beat-sync-editing": "core", "after-effects": "full",
                                     "animation-principles": "full", "color-motion": "full", "logo-animation": "full",
                                     "motion-art-direction": "full", "motion-background": "full",
                                     "remotion-video": "full", "shot-composition": "full"},
    "iart-ai/web-animation-skills": {"60fps-animation": "full", "accessible-animation": "full",
                                     "ascii-animation": "full", "glassmorphism": "full", "gsap-web": "full",
                                     "lottie-animation": "full", "micro-interaction": "full",
                                     "page-transition-animation": "full", "svg-animation": "full"},
    "iart-ai/ad-video-skills": {"ad-creative-video": "full", "launch-video": "full", "testimonial-video": "full"},
    "iart-ai/data-animation-skills": {"animated-infographic": "full", "chart-animation": "full",
                                      "presentation-video": "full"},
    "iart-ai/youtube-video-skills": {"audiogram": "full", "youtube-intro-outro": "full"},
    "iart-ai/freelance-motion-skills": {"brand-motion-guidelines": "full", "client-revisions": "full",
                                        "creative-brief": "full", "motion-pricing": "full",
                                        "video-delivery-specs": "full"},
    "iart-ai/explainer-video-skills": {"diagram-animation": "full", "explainer-video": "full",
                                       "isometric-animation": "full", "whiteboard-animation": "full",
                                       "wrapped-video": "full"},
    "iart-ai/javascript-animation-skills": {"javascript-animation": "full", "soundtrack": "full"},
    "iart-ai/manim-skills": {"manim": "full"},
    "iart-ai/map-animation-skills": {"map-animation": "full"},
    "iart-ai/webgl-animation-skills": {"particle-system": "full", "shader-glsl": "full"},
    "iart-ai/ecommerce-video-skills": {"photo-slideshow": "full", "product-demo-video": "full", "promo-video": "full"},
    "iart-ai/talking-head-skills": {"talking-head": "full"},
    "iart-ai/text-message-video-skills": {"text-message-animation": "full"},
    "cloudai-x/threejs-skills": {n: "full" for n in (
        "threejs-animation", "threejs-asset-pipeline", "threejs-fundamentals", "threejs-geometry",
        "threejs-interaction", "threejs-lighting", "threejs-loaders", "threejs-materials", "threejs-performance",
        "threejs-postprocessing", "threejs-react-three-fiber", "threejs-shaders", "threejs-textures")},
}


# Repos held at a fixed commit instead of their newest one. HyperFrames' skills must match the CLI version the engine
# renders with (skills/crewcut/HF_VERSION), so they stay on that release tag until both are moved together.
FIXED = {"heygen-com/hyperframes": "638209cf14142f52139da30cbb12d32252cb8199"}  # tag v0.9.102


def head_commit(repo: str) -> str:
    if repo in FIXED:
        return FIXED[repo]
    out = subprocess.run(["git", "ls-remote", f"https://github.com/{repo}.git", "HEAD"],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0 or not out.stdout.strip():
        raise RuntimeError(f"{repo}: git ls-remote failed: {out.stderr.strip()}")
    return out.stdout.split()[0]


def licence_of(archive: Path) -> str:
    for n in install.list_root(archive):
        if n.upper().startswith(("LICENSE", "LICENCE", "COPYING")):
            text = install.read_file(archive, n) or ""
            first = next((l.strip() for l in text.splitlines() if l.strip()), "")
            for key, spdx in (("MIT", "MIT"), ("Apache", "Apache-2.0"), ("BSD", "BSD"), ("GNU GENERAL", "GPL"),
                              ("Mozilla", "MPL-2.0"), ("ISC", "ISC"), ("Unlicense", "Unlicense")):
                if key.lower() in text[:400].lower():
                    return spdx
            return first[:40] or n
    return "none found"


def write_credits(sources: list[dict]) -> None:
    lines = ["# Credits", "",
             "CrewCut stands on open-source work. None of the projects below is copied into this repository: the",
             "installer fetches each tool skill from its own repository, at the commit listed here, onto your computer.",
             "Each one keeps its own licence. Thank you to every author.", "",
             "## Tool skills", "", "| Skill | Tier | Repository | Commit | Licence |", "|---|---|---|---|---|"]
    for s in sorted(sources, key=lambda x: x["repo"].lower()):
        lic = s["licence"] if s["licence"] != "none found" else "no licence file (all rights reserved by the author)"
        for name, info in sorted(s["skills"].items()):
            lines.append(f"| `{name}` | {info['tier']} | [{s['repo']}](https://github.com/{s['repo']}) "
                         f"| `{s['ref'][:7]}` | {lic} |")
    lines += ["", "## Programs CrewCut runs", "",
              "- [HyperFrames](https://github.com/heygen-com/hyperframes) by HeyGen (Apache-2.0): HTML to video, the live "
              "preview and the renderer. Pinned in `skills/crewcut/HF_VERSION`.",
              "- [FFmpeg](https://ffmpeg.org) (LGPL/GPL), [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense), "
              "[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT), "
              "[PySceneDetect](https://github.com/Breakthrough/PySceneDetect) (BSD-3), "
              "[OpenCV](https://opencv.org) (Apache-2.0), [Pillow](https://python-pillow.org) (MIT-CMU), NumPy and SciPy (BSD).",
              "- [earshot](https://github.com/Leonxlnx/earshot) (MIT), optional: listens to every draft.",
              "- [Openverse](https://openverse.org) by WordPress: the public catalogue the `openverse` skill searches.",
              ""]
    (ROOT / "CREDITS.md").write_text("\n".join(lines), encoding="utf-8")
    print("wrote CREDITS.md")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    path = ROOT / "tool-skills.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"sources": []}
    pinned = {s["repo"]: s["ref"] for s in old.get("sources", [])}
    tmp = Path(tempfile.mkdtemp(prefix="crewcut-pin-"))
    sources, bad = [], []
    try:
        for repo, skills in WANTED.items():
            ref = pinned[repo] if a.check and repo in pinned else head_commit(repo)
            archive = install.download_repo(repo, ref, tmp)
            found = install.find_skills(archive)
            entry = {"repo": repo, "ref": ref, "licence": licence_of(archive), "skills": {}}
            for name, tier in skills.items():
                if name in found:
                    entry["skills"][name] = {"tier": tier, "path": found[name]}
                else:
                    bad.append(f"{repo}: {name} not found (has: {', '.join(sorted(found)) or 'no skills'})")
            sources.append(entry)
            print(f"{repo} @ {ref[:10]}  {entry['licence']:<12} {len(entry['skills'])}/{len(skills)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for b in bad:
        print("MISSING", b)
    if not a.check:
        data = {"version": 1, "about": "Tool skills CrewCut can install from their original repositories, pinned to "
                "reviewed commits. Edit with scripts/pin_tool_skills.py.", "sources": sources}
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {path} ({sum(len(s['skills']) for s in sources)} skills from {len(sources)} repos)")
        write_credits(sources)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
