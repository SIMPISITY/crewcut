#!/usr/bin/env python3
"""hf_captions.py: write a HyperFrames captions scene (one timed element per word) from a words list.

Usage:
  python hf_captions.py <words.json> [--style word-captions] [--out compositions/captions.html]
                        [--comp-id captions] [--fps 30] [--y 0.57] [--size 0.035] [--colour "#ffffff"]
                        [--set key=value ...] [--case upper|lower|asis] [--keep-punct] [--no-numbers]
                        [--offset 0.0] [--lead 0.0] [--bridge 0.6] [--hold 0.25] [--last-hold 0.4]
  python hf_captions.py --selftest

Input: faster-whisper words on the EDIT timeline, a JSON list of {"w": " word", "s": 1.23, "e": 1.48}
(also accepted: {"word"|"text", "start", "end"}, {"words": [...]}, {"segments": [{"words": [...]}]}).
Use --offset to shift source times onto the edit timeline when the words come from one uncut source.

The caption style's block.html is the template (word-captions by default; any caption style that follows
the same contract works, e.g. one added from a Style Lens study): the word clips sit between
<!-- caption-words:start --> and <!-- caption-words:end -->, the first clip is the pattern (id, data-start,
data-duration, a --fit value and one element with data-caption-text). The output keeps the style's CSS
and script, renames the composition to --comp-id, writes one clip per word with ids cap-0001, cap-0002 ...
and bakes --y/--size/--colour/--set values into the variable defaults.

Numbers are written the way they are read, conservatively:
  "a hundred to two hundred dollars" -> "$100 to $200"    "twenty twenty six" -> "2026"
  "fifty percent" -> "50%"   "twelve thousand five hundred" -> "12,500"   "two point five" -> "2.5"
  single words zero to nine stay words ("one of the best", "three tips"); two plain numbers next to each
  other that are not a year stay words ("nine thirty"); "a million dollars" -> "$1M".
Prints the host line to paste into index.html.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
STARTER = ENGINE / "starter-kit" / "styles"
HOME_LIB = Path(os.environ.get("CREWCUT_HOME") or (Path.home() / "CrewCut")).expanduser() / "library" / "styles"

UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000, "billion": 1_000_000_000}
CURRENCY = {"dollar": "$", "dollars": "$", "bucks": "$", "euro": "€", "euros": "€"}
PERCENT = {"percent"}
RANGE_WORDS = {"to", "or", "-"}
PUNCT = ".,;:!?\"“”‘’()[]…«»"


def norm(tok: str) -> str:
    return tok.strip().strip(PUNCT).lower().replace("’", "'")


def is_numword(w: str) -> bool:
    return w in UNITS or w in TENS or w in SCALES


def digits_value(w: str):
    m = re.fullmatch(r"\$?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?%?", w)
    if not m:
        return None
    return float((m.group(1) or "").replace(",", "") + (m.group(2) or ""))


def parse_cardinal(parts: list[str]):
    """Parse number words (already split on hyphens). Returns (value, used) for the longest valid prefix."""
    total, current, used, last = 0, 0, 0, None
    i = 0
    while i < len(parts):
        w = parts[i]
        if w in UNITS:
            if last in ("unit", "teen") or (last == "tens" and UNITS[w] >= 10) or (last == "tens" and UNITS[w] == 0):
                break
            current += UNITS[w]
            last = "teen" if UNITS[w] >= 10 else "unit"
        elif w in TENS:
            if last in ("unit", "teen", "tens"):
                break
            current += TENS[w]
            last = "tens"
        elif w == "hundred":
            if last == "hundred" or last in ("thousand", "million", "billion"):
                break
            current = (current or 1) * 100
            last = "hundred"
        elif w in ("thousand", "million", "billion"):
            if last is None and current == 0:
                current = 1
            if last in ("thousand", "million", "billion") and current == 0:
                break
            total += (current or 1) * SCALES[w]
            current = 0
            last = w
        elif w == "and" and last in ("hundred", "thousand", "million") and i + 1 < len(parts) \
                and (parts[i + 1] in UNITS or parts[i + 1] in TENS):
            i += 1
            continue
        elif w in ("a", "an") and i == 0 and i + 1 < len(parts) and parts[i + 1] in SCALES:
            current = 1
            last = None
            i += 1
            used = i
            continue
        else:
            break
        i += 1
        used = i
    return total + current, used


def fmt_int(v: int, year_ok: bool) -> str:
    if year_ok and 1900 <= v <= 2099:
        return str(v)
    for div, suf in ((1_000_000_000, "B"), (1_000_000, "M")):
        if v >= div and v % div == 0:
            return f"{v // div}{suf}"
    return f"{v:,}"


def format_numbers(words: list[dict]) -> list[dict]:
    """words: [{'w','s','e'}] -> same shape with number phrases merged into one token each."""
    out: list[dict] = []
    n = len(words)
    i = 0
    while i < n:
        raw = words[i]["w"]
        w = norm(raw)
        # Spoken number phrase (hyphenated words split), e.g. "a hundred", "twenty-six", "two thousand and twenty".
        parts_idx = []  # (part, token index)
        j = i
        while j < n:
            nw = norm(words[j]["w"])
            sub = nw.split("-") if "-" in nw and all(is_numword(p) for p in nw.split("-")) else [nw]
            if is_numword(sub[0]) or (nw in ("a", "an") and j == i) or (nw == "and" and parts_idx):
                parts_idx += [(p, j) for p in sub]
                j += 1
            else:
                break
        value, used = parse_cardinal([p for p, _ in parts_idx]) if parts_idx else (0, 0)
        if used and parts_idx[0][0] in ("a", "an") and used == 1:
            used = 0
        if used:
            last_tok = parts_idx[used - 1][1]
            # Do not end on a token whose hyphen parts were only partly used.
            while used < len(parts_idx) and parts_idx[used][1] == last_tok:
                used -= 1
                last_tok = parts_idx[used - 1][1] if used else -1
            if used <= 0:
                used = 0
        if used:
            tok_end = parts_idx[used - 1][1]
            ntoks = tok_end - i + 1
            spoken = [norm(words[k]["w"]) for k in range(i, tok_end + 1)]
            decimal = None
            # "two point five"
            k = tok_end + 1
            if k + 1 < n and norm(words[k]["w"]) == "point" and norm(words[k + 1]["w"]) in UNITS \
                    and UNITS[norm(words[k + 1]["w"])] < 10:
                ds = ""
                k += 1
                while k < n and norm(words[k]["w"]) in UNITS and UNITS[norm(words[k]["w"])] < 10:
                    ds += str(UNITS[norm(words[k]["w"])])
                    k += 1
                decimal = ds
                tok_end = k - 1
                ntoks = tok_end - i + 1
            out.append({"w": raw, "s": words[i]["s"], "e": words[tok_end]["e"], "num": int(value),
                        "dec": decimal, "spoken": spoken, "ntoks": ntoks, "trail": raw.strip()[-1:] if raw.strip()[-1:] in PUNCT else ""})
            i = tok_end + 1
            continue
        dv = digits_value(w) if not w.startswith("$") else None
        if dv is not None and not raw.strip().endswith("%"):
            out.append({"w": raw, "s": words[i]["s"], "e": words[i]["e"], "digits": raw.strip().strip(PUNCT),
                        "ntoks": 1, "trail": ""})
            i += 1
            continue
        out.append(dict(words[i]))
        i += 1

    # Years: "twenty twenty six" -> 2026 ("nineteen" / "twenty" + 10..99 or "oh" + digit).
    merged: list[dict] = []
    k = 0
    while k < len(out):
        a = out[k]
        if "num" in a and a["ntoks"] == 1 and a["num"] in (19, 20) and a.get("dec") is None and k + 1 < len(out):
            b = out[k + 1]
            nb = norm(b["w"])
            if "num" in b and b.get("dec") is None and 10 <= b["num"] <= 99 and not b["spoken"][0] in ("a", "an"):
                merged.append({"w": a["w"], "s": a["s"], "e": b["e"], "year": a["num"] * 100 + b["num"], "trail": b.get("trail", "")})
                k += 2
                continue
            if nb in ("oh", "o") and k + 2 < len(out) and "num" in out[k + 2] and 1 <= out[k + 2]["num"] <= 9 \
                    and out[k + 2]["ntoks"] == 1:
                merged.append({"w": a["w"], "s": a["s"], "e": out[k + 2]["e"], "year": a["num"] * 100 + out[k + 2]["num"],
                               "trail": out[k + 2].get("trail", "")})
                k += 3
                continue
        merged.append(a)
        k += 1
    out = merged

    # Currency, percent, ranges, and how each number is written.
    res: list[dict] = []
    k = 0
    while k < len(out):
        t = out[k]
        if "year" in t:
            res.append({"w": str(t["year"]) + t.get("trail", ""), "s": t["s"], "e": t["e"], "isnum": True})
            k += 1
            continue
        if "num" in t or "digits" in t:
            nxt = norm(out[k + 1]["w"]) if k + 1 < len(out) else ""
            nxt2 = norm(out[k + 2]["w"]) if k + 2 < len(out) else ""
            sym, pct, e = "", False, t["e"]
            consumed = 1
            if nxt in CURRENCY:
                sym, e, consumed = CURRENCY[nxt], out[k + 1]["e"], 2
            elif nxt in PERCENT:
                pct, e, consumed = True, out[k + 1]["e"], 2
            elif nxt == "per" and nxt2 == "cent":
                pct, e, consumed = True, out[k + 2]["e"], 3
            if "digits" in t:
                text = t["digits"]
            else:
                v = t["num"]
                single_small = t["ntoks"] == 1 and v < 10 and t.get("dec") is None
                prev_num = bool(res) and (res[-1].get("spokennum") or (res[-1].get("isnum") and res[-1].get("plain")))
                next_num = k + 1 < len(out) and ("num" in out[k + 1]) and not sym and not pct
                if single_small and not sym and not pct:
                    res.append({"w": t["w"], "s": t["s"], "e": t["e"], "spokennum": True, "num": v})
                    k += 1
                    continue
                if (prev_num or next_num) and not sym and not pct and t.get("dec") is None and t["ntoks"] == 1:
                    # Two plain numbers in a row that are not a year ("nine thirty"): keep the words.
                    res.append({"w": t["w"], "s": t["s"], "e": t["e"], "spokennum": True, "num": v})
                    k += 1
                    continue
                text = fmt_int(v, year_ok=not sym and not pct) if t.get("dec") is None else f"{v}.{t['dec']}"
            if sym:
                text = sym + text
            if pct:
                text = text + "%"
            trail = out[k + consumed - 1].get("trail", "") if consumed > 1 else t.get("trail", "")
            if not trail:
                last_raw = out[k + consumed - 1]["w"].strip()
                trail = last_raw[-1] if last_raw and last_raw[-1] in ".,!?" else ""
            res.append({"w": text + trail, "s": t["s"], "e": e, "isnum": True, "plain": not sym and not pct,
                        "sym": sym, "pct": pct})
            k += consumed
            continue
        res.append({"w": t["w"], "s": t["s"], "e": t["e"]})
        k += 1

    # Ranges: "$100 to $200" -- the second number's unit carries back to the first.
    for idx in range(len(res) - 2):
        a, mid, b = res[idx], res[idx + 1], res[idx + 2]
        if a.get("spokennum") and b.get("isnum") and (b.get("sym") or b.get("pct")) and norm(mid["w"]) in RANGE_WORDS:
            a["w"], a["isnum"], a["spokennum"] = str(a["num"]), True, False  # "nine to ten dollars" -> "$9 to $10"
        if a.get("isnum") and b.get("isnum") and norm(mid["w"]) in RANGE_WORDS:
            if b.get("sym") and not a.get("sym") and not a["w"].startswith(b["sym"]):
                a["w"] = b["sym"] + a["w"]
                a["sym"] = b["sym"]
            if b.get("pct") and not a.get("pct") and not a["w"].rstrip(PUNCT).endswith("%"):
                a["w"] = a["w"].rstrip(PUNCT) + "%" + a["w"][len(a["w"].rstrip(PUNCT)):]
                a["pct"] = True
    return [{"w": r["w"], "s": r["s"], "e": r["e"]} for r in res]


def load_words(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if "words" in data:
            data = data["words"]
        elif "segments" in data:
            data = [w for seg in data["segments"] for w in (seg.get("words") or [])]
    words = []
    for x in data:
        w = x.get("w", x.get("word", x.get("text")))
        s = x.get("s", x.get("start"))
        e = x.get("e", x.get("end"))
        if w is None or s is None or e is None:
            continue
        if not re.search(r"[0-9A-Za-zÀ-ɏ؀-ۿ]", str(w)):
            continue  # drop non-word tokens (music notes, replacement characters)
        words.append({"w": str(w).strip(), "s": float(s), "e": float(e)})
    words.sort(key=lambda d: d["s"])
    return words


def clean_text(w: str, case: str, keep_punct: bool) -> str:
    t = w.strip().replace("’", "'").replace("‘", "'")
    if not keep_punct:
        t = t.strip(".,;:!?\"“”()[]…«»")
    else:
        t = t.strip(".,;:\"“”()[]…«»")
    if case == "upper":
        t = t.upper()
    elif case == "lower":
        t = t.lower()
    return t


def find_style(ref: str) -> Path:
    p = Path(ref)
    if p.is_dir() and (p / "block.html").exists():
        return p
    for base in (HOME_LIB, STARTER):
        if (base / ref / "block.html").exists():
            return base / ref
    raise SystemExit(f"caption style not found: {ref}")


def match_element(src: str, start: int) -> tuple[int, int]:
    """Return (start, end) of the element whose start tag begins at `start` (same-tag nesting aware)."""
    m = re.match(r"<([a-zA-Z][\w-]*)", src[start:])
    tag = m.group(1)
    depth, pos = 0, start
    pat = re.compile(rf"<(/?){tag}\b[^>]*?(/?)>", re.S)
    for mm in pat.finditer(src, start):
        if mm.group(1) == "/":
            depth -= 1
        elif mm.group(2) != "/":
            depth += 1
        if depth == 0:
            return start, mm.end()
        pos = mm.end()
    raise SystemExit("caption template: unbalanced word element")


def build(words: list[dict], style_dir: Path, args) -> tuple[str, dict]:
    style = json.loads((style_dir / "style.json").read_text(encoding="utf-8")) if (style_dir / "style.json").exists() else {}
    params = style.get("params", {})
    sid = style.get("id", style_dir.name)
    src = (style_dir / "block.html").read_text(encoding="utf-8")
    m0 = src.find("<!-- caption-words:start -->")
    m1 = src.find("<!-- caption-words:end -->")
    if m0 < 0 or m1 < 0:
        raise SystemExit("caption template: caption-words markers not found in block.html")
    first = re.search(r"<[a-zA-Z][^>]*\bclass=\"[^\"]*\bclip\b[^\"]*\"[^>]*>", src[m0:m1])
    if not first:
        raise SystemExit("caption template: no clip element between the markers")
    a, b = match_element(src, m0 + first.start())
    pattern = src[a:b]
    indent = src[src.rfind("\n", 0, a) + 1:a]

    fps = args.fps
    snap = lambda t: round(round(t * fps) / fps, 3)
    case = args.case or params.get("case", "upper")
    size = float(args.size if args.size is not None else params.get("size", 0.035))
    max_w = float(params.get("max_width", 0.82)) * 1080
    char_w = float(params.get("char_width", 0.74))
    H = 1920

    toks = [dict(w, s=w["s"] + args.offset, e=w["e"] + args.offset) for w in words]
    if not args.no_numbers:
        toks = format_numbers(toks)
    toks = [dict(t, text=clean_text(t["w"], case, args.keep_punct)) for t in toks]
    toks = [t for t in toks if t["text"]]

    clips, end_time, prev_start = [], 0.0, -1.0
    for idx, t in enumerate(toks):
        s = max(0.0, snap(t["s"] - args.lead))
        if s <= prev_start:
            s = round(prev_start + 1 / fps, 3)
        nxt = snap(toks[idx + 1]["s"] - args.lead) if idx + 1 < len(toks) else None
        e_spoken = snap(t["e"])
        if nxt is None:
            e = e_spoken + args.last_hold
        elif nxt - e_spoken <= args.bridge:
            e = nxt
        else:
            e = min(nxt, e_spoken + args.hold)
        e = max(e, s + 1 / fps)
        if nxt is not None:
            e = min(e, max(nxt, s + 1 / fps))
        dur = round(e - s, 3)
        prev_start = s
        end_time = max(end_time, s + dur)
        est = len(t["text"]) * size * H * char_w
        fit = 1.0 if est <= max_w else round(max_w / est, 3)
        el = pattern
        el = re.sub(r'\bid="[^"]*"', f'id="cap-{idx + 1:04d}"', el, count=1)
        el = re.sub(r'\bdata-start="[^"]*"', f'data-start="{s:g}"', el, count=1)
        el = re.sub(r'\bdata-duration="[^"]*"', f'data-duration="{dur:g}"', el, count=1)
        el = re.sub(r"--fit:\s*[0-9.]+", f"--fit:{fit:g}", el, count=1)
        el = re.sub(r"(<[^>]*\bdata-caption-text\b[^>]*>)(.*?)(</)", lambda mm: mm.group(1) + html.escape(t["text"], quote=False) + mm.group(3),
                    el, count=1, flags=re.S)
        clips.append(el)

    body = ("\n" + indent).join(clips)
    out = src[:m0] + "<!-- caption-words:start -->\n" + indent + body + "\n" + indent + src[m1:]
    # Rename the composition and its timeline key.
    out = out.replace(f'data-composition-id="{sid}"', f'data-composition-id="{args.comp_id}"', 1)
    out = out.replace(f'window.__timelines["{sid}"]', f'window.__timelines["{args.comp_id}"]')
    out = out.replace(f"window.__timelines['{sid}']", f"window.__timelines['{args.comp_id}']")
    # Bake option values into the variable defaults.
    sets = dict(kv.split("=", 1) for kv in (args.set or []))
    if args.y is not None:
        sets["y"] = args.y
    if args.size is not None:
        sets["size"] = args.size
    if args.colour is not None:
        sets["colour"] = args.colour
    sets.setdefault("fps", fps)
    vm = re.search(r"data-composition-variables='(.*?)'", out, re.S)
    if vm and sets:
        decl = json.loads(html.unescape(vm.group(1)))
        for d in decl:
            if d.get("id") in sets:
                val = sets[d["id"]]
                if d.get("type") == "number":
                    val = float(val)
                    val = int(val) if val.is_integer() else val
                elif d.get("type") == "boolean":
                    val = str(val).lower() in ("1", "true", "yes")
                d["default"] = val
        rows = ",\n      ".join(json.dumps(d, ensure_ascii=False) for d in decl)
        new = "[\n      " + rows + "\n    ]"
        out = out[:vm.start(1)] + new.replace("&", "&amp;").replace("'", "&#39;") + out[vm.end(1):]
    out = re.sub(r"<!--\n  (\w+ starter style)", lambda mm: f"<!--\n  Generated by tools/hf_captions.py from the \"{sid}\" caption style "
                 f"({len(clips)} words).\n  {mm.group(1)}", out, count=1)
    info = {"words": len(clips), "end": round(end_time, 3), "style": sid,
            "numbers": [t["text"] for t in toks if re.search(r"\d", t["text"])]}
    return out, info


SELFTEST = [
    ("a hundred to two hundred dollars", ["$100", "to", "$200"]),
    ("twenty twenty six", ["2026"]),
    ("in twenty twenty six we grew", ["in", "2026", "we", "grew"]),
    ("nineteen ninety nine", ["1999"]),
    ("twenty oh five", ["2005"]),
    ("two thousand and twenty four", ["2024"]),
    ("three tips", ["three", "tips"]),
    ("one of the best", ["one", "of", "the", "best"]),
    ("no one cares", ["no", "one", "cares"]),
    ("fifty percent", ["50%"]),
    ("ten to twenty percent", ["10%", "to", "20%"]),
    ("it costs five dollars", ["it", "costs", "$5"]),
    ("the twenty dollar bill", ["the", "$20", "bill"]),
    ("twelve thousand five hundred views", ["12,500", "views"]),
    ("five hundred and fifty", ["550"]),
    ("two and three", ["two", "and", "three"]),
    ("twenty-six", ["26"]),
    ("100 dollars", ["$100"]),
    ("$100 to $200", ["$100", "to", "$200"]),
    ("two point five percent", ["2.5%"]),
    ("a million dollars", ["$1M"]),
    ("at nine thirty", ["at", "nine", "thirty"]),
    ("seven days", ["seven", "days"]),
    ("ten days", ["10", "days"]),
    ("a thousand followers", ["1,000", "followers"]),
    ("forty five seconds", ["45", "seconds"]),
    ("I made a video", ["I", "made", "a", "video"]),
    ("a hundred and twenty", ["120"]),
    ("Twenty twenty-five.", ["2025."]),
    ("thirty dollars, not forty", ["$30,", "not", "40"]),
    ("nine to ten dollars", ["$9", "to", "$10"]),
    ("one two three", ["one", "two", "three"]),
    ("from five to eight percent", ["from", "5%", "to", "8%"]),
]


def selftest() -> int:
    bad = 0
    for text, want in SELFTEST:
        words = [{"w": w, "s": i * 0.3, "e": i * 0.3 + 0.25} for i, w in enumerate(text.split())]
        got = [t["w"] for t in format_numbers(words)]
        ok = got == want
        bad += not ok
        print(("ok   " if ok else "FAIL ") + f"{text!r:42} -> {got}" + ("" if ok else f"   want {want}"))
    # Timing: one token per number, start of the first word, end of the last.
    t = format_numbers([{"w": "a", "s": 1.0, "e": 1.1}, {"w": "hundred", "s": 1.1, "e": 1.4},
                        {"w": "dollars", "s": 1.4, "e": 1.8}])
    tok = t == [{"w": "$100", "s": 1.0, "e": 1.8}]
    bad += not tok
    print(("ok   " if tok else "FAIL ") + f"timing merge -> {t}")
    print(f"{len(SELFTEST) + 1 - bad}/{len(SELFTEST) + 1} passed")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Write a HyperFrames captions scene from a words list.")
    ap.add_argument("words", nargs="?", help="words JSON from faster-whisper")
    ap.add_argument("--style", default="word-captions", help="caption style id or folder (its block.html is the template)")
    ap.add_argument("--out", default="compositions/captions.html")
    ap.add_argument("--comp-id", default="captions")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--y", type=float, default=None)
    ap.add_argument("--size", type=float, default=None)
    ap.add_argument("--colour", default=None)
    ap.add_argument("--set", action="append", help="variable default to bake in, key=value (repeatable)")
    ap.add_argument("--case", choices=["upper", "lower", "asis"], default=None)
    ap.add_argument("--keep-punct", action="store_true", help="keep ? and ! on words")
    ap.add_argument("--no-numbers", action="store_true", help="leave numbers exactly as transcribed")
    ap.add_argument("--offset", type=float, default=0.0, help="seconds added to every word time")
    ap.add_argument("--lead", type=float, default=0.0, help="show each word this much before it is said")
    ap.add_argument("--bridge", type=float, default=0.6, help="gaps up to this long keep the word up until the next")
    ap.add_argument("--hold", type=float, default=0.25, help="hold after a word before a longer pause")
    ap.add_argument("--last-hold", type=float, default=0.4)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.words:
        ap.error("words JSON is required")
    words = load_words(Path(a.words))
    if not words:
        raise SystemExit("no words in the input")
    text, info = build(words, find_style(a.style), a)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    dur = round(info["end"] + 0.1, 2)
    print(f"wrote {out} ({info['words']} words from {info['style']}, last word ends {info['end']} s)")
    if info["numbers"]:
        print("numbers: " + " ".join(info["numbers"]))
    print("host for index.html (raise data-duration to the edit's length if it is longer):")
    print(f'<div id="{a.comp_id}" data-composition-id="{a.comp_id}" data-composition-src="compositions/{out.name}" '
          f'data-start="0" data-duration="{dur:g}" data-track-index="20" data-track-kind="captions" '
          f'data-width="1080" data-height="1920" style="z-index:50"></div>')
    return 0


if __name__ == "__main__":
    sys.exit(main())
