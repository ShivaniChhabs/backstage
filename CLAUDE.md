# Backstage: notes for Claude

The content tool for **What Should I Wear** (@whatshouldiwear.app), an outfit and color app. Shivani and her cofounder use it to plan, draft, render and approve Instagram carousels. Posting is manual. History and decisions are in `PROJECT_NOTES.md`; how to run things is in `README.md`; voice, captions, series and layout rules are in `content-bible/`.

## Hard rules

- **Verified only.** Posts use only Colors, Facts and Tips marked verified in Backstage. Anything missing becomes a Need, never an invented value (no guessed hex, fabric, date or claim).
- **Ask Shivani first** before creating any account, pushing to GitHub (pushes to `main` deploy the live site), changing production data, or changing Vercel/Neon/Cloudinary settings.
- **Secrets:** never print or paste values from `.env` or `.env.production`, and never commit them. Read them in scripts and mask output. Shivani adds secrets to the files herself; don't ask her to paste them in chat.
- Brand: "What Should I Wear", not the old name "Dress Rehearsal". No theater references (tickets, curtains, "rehearsing", "opening night"). The Friday-style series is "Weekly Challenge", not "Play Theme".
- Nothing from Meridian (Shivani's other company): no Meridian data, table ids, copy or accounts. This Mac's saved GitHub login is **merinu** (Meridian); the `origin` remote names `ShivaniChhabs@` on purpose. Leave it.

## Where things are

- **Live:** https://backstagewhatshouldiwear.vercel.app (Vercel, from private GitHub repo `ShivaniChhabs/backstage`). Database: Neon project `backstage`. Images: Cloudinary, folder `backstage/uploads`.
- **Neon is the source of truth.** The local `backstage.db` is a stale test copy. `.env` keeps `DATABASE_URL` commented out so the local server never touches Neon.
- `/draft-week` (`.claude/commands/draft-week.md`, tools in `slides/week.py`) and the slide renderer (`slides/render.py`) run on this Mac and write to the **live** site via `BACKSTAGE_URL` and the production `claude` key in `.env`.
- Rendering needs Playwright and the installed Chrome: use `.venv/bin/python`. Tests: `.venv/bin/python -m unittest discover tests`.
- Local server: `python3 app.py`, port **5050** (local upload links include the port).
- **Look:** the site wears the What Should I Wear brand. All colors and fonts are tokens in `static/brand.css` (from the Brand Kit: paper, ink, pen blue, butter, rose, sky; Instrument Serif headlines, Inter body). Use the tokens, not new hex values. The hanger mark is `static/brand/`.

## Schedule

One post **every other day, weekends included**, from the `cadence_start` setting (default 2026-12-20). Series have no weekday: they take turns by their `rotation` number (1 Color Formula, 2 Style or Color History, 3 Runway Reference, 4 Style Influence Code, 5 Weekly Challenge / Outfit Repeater alternating). Color of the Year takes the first post day from Dec 1 to 14. The rule is in `slides/week.py` (`Cadence`) and `static/backstage.js` (`seriesForDate`); change both together.
