# 10 · Brand

Brand keeps the look and the voice: looks, styles, fonts, colours, voice and taste. It locks a look in once, so every
raw file after comes out in it.

| Job | What it means |
|---|---|
| Looks | creates and keeps each look: its styles and when each fires, captions, cuts, sound, camera |
| Library | the style library: every style with its block, params and a rendered demo |
| Type and colour | fonts (licensed only) and palettes per look, per brand or per client |
| Voice and taste | `HOME/voice.md` and `HOME/taste.md`: how the user writes and what they like, learned from their notes |

## What goes in, what comes out

- **In:** a reference (from the Researcher), a past approved edit, a starter look, or the user's description.
- **Out:** `HOME/looks/<id>/look.json`, styles in `HOME/library/styles/`, lines in `taste.md` and `voice.md` (only with
  the user's yes).

## Tools

`tools/style_demo.py` renders a style's demo. If installed: `brand-motion-guidelines`, `color-motion`,
`motion-art-direction`, `animation-principles`, `shot-composition`.

## Lock in a look

1. Start from a reference (Researcher), a past approved edit, or a starter look (`core`, `beauty`, `luxury`, `arcade`,
   `expert`, `playful`).
2. Write `HOME/looks/<id>/look.json` (`reference/formats.md`): styles, rules (style and when it fires), captions (font,
   case, words, colour, y, size), cuts (gap), sound (levels), camera (punch scale, most changes per 10 s), notes.
3. Make sure every style it lists exists with a demo; render any missing demo with `tools/style_demo.py`.
4. Show it in the studio's Looks page and get the user's yes before using it.

## Brands and clients

When the user edits for brands or clients, each one's look can be its own look (`"for": "<name>"`), and its rules live
in the notes the user keeps for it. A look only mirrors the numbers so the studio can show them. When they differ, the
user's notes win: fix the look.

## Fonts

Only fonts the user has a licence for: installed on their computer, or files in the edit's `assets/fonts/`. HyperFrames
needs an `@font-face` pointing at a file in `assets/fonts/` for any font it does not bundle.

## Gate

A look change is a change to every future video: it needs the user's yes (at The Wrap or in chat) and a `look-changed`
line in the change log with before, now and why.
