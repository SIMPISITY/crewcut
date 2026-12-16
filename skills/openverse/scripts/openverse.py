"""openverse: search the Openverse catalogue (openly licensed images and audio) and keep the licence with every file.

  python openverse.py search image "wooden table top light" [--n 20] [--orient tall|wide|square] [--size large]
         [--category photograph|illustration|digitized_artwork] [--license cc0,pdm,by] [--source flickr,...]
         [--sheet sheet.png] [--json]
  python openverse.py search audio "door close" [--length shortest|short|medium|long]
         [--category sound_effect|music|podcast|news|audiobook|pronunciation] [--license cc0] [--json]
  python openverse.py show  image|audio ID          one result: licence, author, source page, attribution line
  python openverse.py get   image|audio ID --out DIR   download it + a .credit.json + a line in DIR/CREDITS.md
  python openverse.py limits                        what is left of the anonymous quota today

Anonymous public API only (no account, no key). Stdlib; Pillow only for --sheet. Nothing is uploaded: only the search
words leave your computer, so never put a client, project or person name in them.
Default licences: cc0, pdm, by (commercial use and edits allowed). NC / ND / SA and unknown are refused by `get`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.openverse.org/v1/"
UA = "openverse-cli/1.0"
SAFE = ("cc0", "pdm", "by")
MAX_BYTES = 150 * 1024 * 1024
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp", "image/svg+xml": ".svg",
       "image/tiff": ".tif", "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/ogg": ".ogg", "audio/wav": ".wav",
       "audio/x-wav": ".wav", "audio/flac": ".flac", "audio/x-flac": ".flac", "audio/mp4": ".m4a", "audio/aac": ".aac"}

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def call(url: str, limit: int | None = None):
    if not url.lower().startswith("https://"):
        sys.exit(f"refused: not an https address: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read((limit or MAX_BYTES) + 1)
            return data, dict((k.lower(), v) for k, v in r.headers.items())
    except urllib.error.HTTPError as e:
        body = e.read(600).decode("utf-8", "replace")
        hint = {429: " (quota used up: wait, do not retry in a loop)", 401: " (anonymous calls: page size 20 at most)"}
        sys.exit(f"{urllib.parse.urlsplit(url).netloc} answered {e.code}{hint.get(e.code, '')}: {body}")
    except urllib.error.URLError as e:
        sys.exit(f"no connection to {urllib.parse.urlsplit(url).netloc}: {e.reason}")


def api(path: str, **params):
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    data, headers = call(API + path + (f"?{q}" if q else ""), 8 * 1024 * 1024)
    return json.loads(data), headers


def folder(kind: str) -> str:
    return {"image": "images", "audio": "audio"}[kind]


def lic(r: dict) -> str:
    return f"{r.get('license', '?')} {r.get('license_version') or ''}".strip().upper()


def row(i: int, kind: str, r: dict) -> str:
    size = (f"{r.get('width')}x{r.get('height')}" if kind == "image"
            else f"{(r.get('duration') or 0) / 1000:.2f} s")
    return (f"{i:2d}  {r['id']}  {lic(r):9s} {size:12s} {(r.get('title') or 'untitled')[:60]!r} by "
            f"{(r.get('creator') or 'unknown')[:30]} [{r.get('source')}]\n      {r.get('foreign_landing_url')}")


def sheet(results: list, out: str):
    from PIL import Image, ImageDraw
    cell, cols = 260, 5
    rows = (len(results) + cols - 1) // cols
    im = Image.new("RGB", (cols * cell, rows * (cell + 22)), "white")
    d = ImageDraw.Draw(im)
    for i, r in enumerate(results):
        x, y = (i % cols) * cell, (i // cols) * (cell + 22)
        try:
            data, _ = call(r["thumbnail"], 6 * 1024 * 1024)
            t = Image.open(io.BytesIO(data)).convert("RGB")
            t.thumbnail((cell - 8, cell - 8))
            im.paste(t, (x + 4, y + 4))
        except (SystemExit, Exception) as e:  # one missing thumbnail never stops the sheet
            d.text((x + 8, y + 8), "no preview: open the source page", fill="red")
            d.text((x + 8, y + 24), str(e)[:40], fill="red")
        d.text((x + 4, y + cell), f"{i + 1}  {lic(r)}  {r.get('width')}x{r.get('height')}", fill="black")
    im.save(out)
    print(f"sheet: {Path(out).resolve()}")


def cmd_search(a):
    p = dict(q=a.query, license=a.license, page_size=min(a.n, 20), source=a.source, category=a.category, mature="false")
    if a.kind == "image":
        p.update(aspect_ratio=a.orient, size=a.size)
    else:
        p.update(length=a.length)
    js, h = api(folder(a.kind) + "/", **p)
    res = js["results"]
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(f"{js['result_count']} found, {len(res)} shown, licences {a.license}")
        for i, r in enumerate(res, 1):
            print(row(i, a.kind, r))
        print(f"quota left today: {h.get('x-ratelimit-available-anon_sustained', '?')}")
    if a.sheet and a.kind == "image" and res:
        sheet(res, a.sheet)


def one(kind: str, ident: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", ident):
        sys.exit("ID must be the Openverse id from search")
    return api(f"{folder(kind)}/{ident}/")[0]


def cmd_show(a):
    r = one(a.kind, a.id)
    for k in ("title", "creator", "creator_url", "source", "foreign_landing_url", "url", "license_url", "attribution"):
        print(f"{k:20s} {r.get(k)}")
    print(f"{'licence':20s} {lic(r)}")
    print(f"{'size':20s} {r.get('filesize')} bytes {r.get('filetype')}"
          + (f" {r.get('width')}x{r.get('height')}" if a.kind == "image" else f" {(r.get('duration') or 0) / 1000:.2f} s"))


def cmd_get(a):
    r = one(a.kind, a.id)
    if r.get("license") not in SAFE:
        sys.exit(f"refused: {lic(r)} (allowed here: {', '.join(SAFE)})")
    data, h = call(r["url"])
    if len(data) > MAX_BYTES:
        sys.exit("refused: larger than 150 MB")
    ctype = h.get("content-type", "").split(";")[0].strip().lower()
    if ctype == "application/ogg":
        ctype = "audio/ogg"
    if not ctype.startswith(a.kind + "/") or ctype not in EXT:
        sys.exit(f"refused: the source sent {ctype or 'no type'}, not {a.kind}")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", (r.get("title") or "untitled").lower()).strip("-")[:40] or "untitled"
    f = out / f"openverse-{slug}-{r['id'][:8]}{EXT[ctype]}"
    if f.exists():
        sys.exit(f"exists already: {f}")
    f.write_bytes(data)
    cred = {k: r.get(k) for k in ("id", "title", "creator", "creator_url", "source", "foreign_landing_url", "url",
                                  "license", "license_version", "license_url", "attribution")}
    cred.update(file=f.name, bytes=len(data), downloaded=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                licence_confirmed_on_source_page=False)
    f.with_suffix(f.suffix + ".credit.json").write_text(json.dumps(cred, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out / "CREDITS.md", "a", encoding="utf-8") as c:
        c.write(f"- `{f.name}`: {r.get('attribution')} Source: {r.get('foreign_landing_url')}\n")
    print(f"{f}  ({len(data) / 1024:.0f} KB, {lic(r)})")
    print(f"NOT confirmed yet: open {r.get('foreign_landing_url')} and check the licence there before it is used.")


def cmd_limits(_):
    _, h = api("images/", q="sky", page_size=1)
    for k in sorted(h):
        if k.startswith("x-ratelimit"):
            print(k, h[k])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("search")
    s.add_argument("kind", choices=("image", "audio"))
    s.add_argument("query")
    s.add_argument("--n", type=int, default=20)
    s.add_argument("--license", default=",".join(SAFE))
    s.add_argument("--source")
    s.add_argument("--category")
    s.add_argument("--orient", choices=("tall", "wide", "square"))
    s.add_argument("--size", choices=("small", "medium", "large"))
    s.add_argument("--length", choices=("shortest", "short", "medium", "long"))
    s.add_argument("--sheet")
    s.add_argument("--json", action="store_true")
    s.set_defaults(f=cmd_search)
    for name, fn in (("show", cmd_show), ("get", cmd_get)):
        g = sp.add_parser(name)
        g.add_argument("kind", choices=("image", "audio"))
        g.add_argument("id")
        if name == "get":
            g.add_argument("--out", required=True)
        g.set_defaults(f=fn)
    sp.add_parser("limits").set_defaults(f=cmd_limits)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
