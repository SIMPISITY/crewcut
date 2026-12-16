# Hook variations

"The morning routine video did well. Make me three new hooks for it."

1. **Find the project.** `crew.py status` or the Projects page; match the title the user says. It must have an approved
   edit (a final exists).
2. **Find the split.** The hook runs from 0:00 to the end of the first sentence, or to the end of the hook beat in the
   beat map (usually 2 to 5 s). The body starts on the first frame after it and stays exactly as approved: cut,
   graphics, camera, sound and captions.
3. **Make the variations.** `crew.py hooks <project> add B "new effect"` copies the approved edit to
   `working/hooks/B` (media hard-linked, not duplicated) and adds it to `project.hooks`. Change ONLY the intro, one idea
   per hook:
   - a new effect on the hook (a title card, a different camera move, a different first graphic);
   - new words on screen (a stronger claim, a number, a question);
   - a different first line said, only if a usable second take exists in the raw footage (never invent words).
   The cut into the body stays on the same frame, so the body plays identically.
4. **Review.** The review room shows tabs Hook A (original), Hook B and Hook C; each note carries its hook id. The
   normal note loop applies.
5. **Approve and export.** The user approves the hooks they like (the `hooks-approved` event lists them). Render each
   approved hook once: `final/hook-B-v1.mp4`, `final/hook-C-v1.mp4`. Verify each like any final.
6. **Trial reels.** Social adds them to the calendar (at the same time, or spread out). Posting is done by the user;
   never post without their yes.
7. **Learn.** After the trial, the Analyst compares the hooks; a clear winner becomes a line in `taste.md`, with the
   user's yes.

External route: the same idea in the user's editor. Duplicate the project there, change only the intro, and export one
draft per hook with the hook letter in its name; review each with `crew.py review <project> --video <draft>`.
