"""Check that the repository holds nothing private before it is pushed (runs in CI on every push and pull request).

    python scripts/check_public.py                       scan the repository
    python scripts/check_public.py --words FILE          also flag every word or name listed in FILE (one per line)

Looks for keys and tokens, private network addresses and share paths, personal folder paths and email addresses.
Keep a private word list (client names, people, internal hosts) OUTSIDE the repository and pass it with --words
before you push; never commit that list here.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
BINARY = {".mp4", ".mov", ".gif", ".jpg", ".jpeg", ".png", ".webp", ".wav", ".mp3", ".ttf", ".otf", ".woff",
          ".woff2", ".ico", ".pdf", ".zip", ".bin", ".task", ".onnx"}
# Third-party files kept byte for byte (they carry their own test values).
VENDOR = {"skills/crewcut/studio/public/vendor/hyperframes-player.js"}

CHECKS = {
    "API key or token": r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{20,}|\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}"
                        r"|github_pat_[A-Za-z0-9_]{30,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_\-]{35}\b"
                        r"|\bxox[abprs]-[A-Za-z0-9\-]{10,}|\b(?:sk|rk)_live_[A-Za-z0-9]{16,}|\bsbp_[A-Za-z0-9]{20,}"
                        r"|\b\d{8,10}:AA[A-Za-z0-9_\-]{30,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "JSON web token": r"\beyJ[A-Za-z0-9_\-]{15,}\.eyJ[A-Za-z0-9_\-]{15,}\.[A-Za-z0-9_\-]{10,}",
    "webhook": r"discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_\-]+|hooks\.slack\.com/services/[A-Za-z0-9/]+",
    "password or secret in code": r"(?i)(?:passw(?:or)?d|secret|api[_-]?key|access[_-]?token)\s*[:=]\s*['\"][^'\"\s<>{}]{12,}['\"]",
    "private network address": r"\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
                               r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})\b",
    "network share path": r"\\\\\\\\?[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\\\\?\\[A-Za-z0-9_$][^\s\\'\"]*",
    "personal folder path": r"(?i)\b[A-Z]:[\\/]+Users[\\/]+(?!(?:you|name|username|<[^>]+>|\.\.\.|%)[\\/])[A-Za-z0-9_.\-]+"
                            r"|/Users/(?!(?:you|name|username|<[^>]+>|\$)\b)[a-z][a-z0-9_.\-]+/|/home/(?!(?:you|user|runner|<)\b)[a-z][a-z0-9_.\-]+/",
    "Windows computer name": r"\bDESKTOP-[A-Z0-9]{6,8}\b",
    "email address": r"\b[A-Za-z0-9._%+\-]+@(?!(?:example\.(?:com|org)|users\.noreply\.github\.com)\b)[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b",
}
ALLOWED = [
    # documented example ranges and code that tells private ranges apart
    re.compile(r"\b(?:10\.0\.0\.0|172\.16\.0\.0|192\.168\.0\.0|10\.255\.255\.255)\b"),
]


def files() -> list[Path]:
    out = []
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            p = Path(dp) / fn
            if p.suffix.lower() in BINARY:
                continue
            out.append(p)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", help="a private file of words or names to flag (one per line, # for comments)")
    a = ap.parse_args()
    checks = {k: re.compile(v) for k, v in CHECKS.items()}
    if a.words:
        words = [w.strip() for w in Path(a.words).read_text(encoding="utf-8").splitlines()
                 if w.strip() and not w.lstrip().startswith("#")]
        if words:
            checks["private word"] = re.compile(r"(?i)\b(?:" + "|".join(re.escape(w) for w in words) + r")\b")
    hits = 0
    for p in files():
        rel = p.relative_to(ROOT).as_posix()
        if rel in VENDOR or rel == "scripts/check_public.py":
            continue
        try:
            raw = p.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:4096]:
            continue
        text = raw.decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            for name, rx in checks.items():
                for m in rx.finditer(line):
                    if any(al.search(m.group(0)) for al in ALLOWED):
                        continue
                    hits += 1
                    print(f"{rel}:{n}: {name}: {m.group(0)[:60]}")
    print(f"\n{hits} finding(s)" if hits else "clean: nothing private found")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
