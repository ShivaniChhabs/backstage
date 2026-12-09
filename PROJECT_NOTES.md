# Backstage: Project Notes

Brief: `~/Desktop/Closet App/Backstage-kickoff/BACKSTAGE_BRIEF.md`
Design references: `~/Desktop/Closet App/Backstage-kickoff/design-references/`
Forked from: `~/Desktop/Meridian Nutrition/Airtable Dupe` (copied 2026-12-05)

---

## Phases

| Phase | Goal | Status |
|---|---|---|
| 0 | Copy Airtable Dupe, strip Meridian, local git repo | ✅ Done 2026-12-05 |
| 1 | Data model (8 tables), per-user keys + `updated_by`, server-side rules, seed script | ✅ Done 2026-12-05 |
| 2 | Views: Calendar (Mon–Fri series slots), Grid preview, Needs queue, Post detail + download | ✅ Done 2026-12-05 |
| 3 | Slide templates (scrapbook style) + local Playwright renderer + Cloudinary upload + layout/contrast checks | ✅ Done 2026-12-08 |
| 4 | Content Bible drafts in `content-bible/` | ✅ Drafted 2026-12-08, Shivani reviewing |
| 5 | `/draft-week` Claude Code command, end-to-end against local SQLite | 🔜 |
| 6 | GitHub repo, Neon, Cloudinary, Vercel, keys (each step needs Shivani's OK) | 🔜 |

No accounts are needed before Phase 6, except Cloudinary for upload testing (ask first).

---

## Decisions (2026-12-05)

- **House style is the scrapbook style** (`Scrap-*` references + Brand Kit). The flat `W1-*` mockups (paper #F6F2EA, muted #6E665C) are superseded; Friday Play Theme gets redrawn in scrapbook style.
- **Layout rules beat the mockups** where they disagree: one handwritten note per slide (Scrap-Olive-1 and Scrap-Breton-1 have two), only photos and stickies tilt and only 1–2° (the 1858 stamp is at 4°), ratio labels always name the color (Scrap-Olive-1 says just "10").
- **Chocolate** (Aqua Splash formula) has no hex in the seed list → seed a Needs row, don't invent one.
- Placeholders `@[YOUR HANDLE]` → `@whatshouldiwear.app`, `[APP NAME]` → What Should I Wear.
- **Rendering is local**, not on Vercel (Playwright too big for serverless). Web app only displays image URLs.
- **SSL verification on** for Neon via `certifi` (Airtable Dupe used `CERT_NONE`). Confirm against the real Neon project in Phase 6.

- **Runway season labels** are written out: "Stella McCartney, Spring 2027" (not "SS27").
- **GitHub**: new repo `backstage` under `ShivaniChhabs`. Local commits use `ShivaniChhabs <ShivaniChhabs@users.noreply.github.com>`; confirm the email matches the GitHub account before the first push.
- **`/draft-week` is written from the brief.** Meridian's `blog.md` command could not be found; no template to copy.

---

## Phase 4 log (2026-12-08)

- `content-bible/`: README, voice, captions, series, visual-playbook, facts-and-tips, ai-phrase-banlist. Written from the brief and the approved mockup copy; no other writing samples in Shivani's voice exist in the project, so lines marked *(assumption)* need her call.
- Assumptions to confirm: the app slide alternates by post across weeks (Mon/Wed/Fri, then Tue/Thu); American spelling; the voice never pushes buying; jokes in approved mockups count as approved.
- Influence Code and Outfit Repeater examples are structure only: there are no verified tips yet to make their claims from.
- Found for Phase 5: `~/Desktop/Closet App/Nature Photos` (33 photos), `Post Photos` (2), `Brand` (icon, mark, profile picture). `Handwriting/` is empty. None are in Backstage as Assets yet.

---

## Phase 3 log (2026-12-08)

- `slides/`: `build.py` (content JSON → HTML, 14 templates, content rules), `templates/` (Jinja), `checks.js` (layout rules, run in the page), `render.py` (CLI), `samples.json`. Uses the Chrome already installed (`channel="chrome"`); fonts load from Google Fonts, and a failed font load is an error.
- Colors, formulas, facts and tips are resolved from the libraries and must be verified; content can't carry a hex. Pantone close matches are labelled on the swatch. Legends must say "legend". Em dashes, "save this", unfilled placeholders and theater words are refused.
- **Photos**: a slide with no approved asset renders a "Photo needed" placeholder and opens a `Photo: <label>` Need. Done + upload → the next render uses it. Same for a Handwriting Need asking `Write: <note text>` (untested with a real phone scan).
- **Known gap**: finishing a photo Need does not re-render by itself. Re-run `slides.render post <id>` before approving, or the old placeholder slide stays on the post.
- Layout errors block upload: edges, overlaps, text too long/small, 4.5:1 contrast, tilt rules, tape, one note with an arrow that crosses nothing. Warnings only: quadrant balance, formula colors under 12 L* apart (also shown in Post detail).
- Uploads go through `POST /api/upload`, so Cloudinary keys stay on the server.
- Departures from mockups: hang-tag replaces Olive-3's "ADMIT ONE" ticket (brief: no theater), photo captions are Inter so the slide keeps one handwritten note, handwriting is straight, notebook rules sit under the text. No mockup exists for Influence, Repeater or Color of the Year; those layouts and the "Sample copy" need Shivani's review.

---

## Phase 2 log (2026-12-05)

- New views live in `static/backstage.js` + `static/backstage.css`; `index.html` keeps the table view and shared helpers. Old calendar/feed code removed (its CSS is still in `index.html`, unused).
- **Calendar**: Mon–Fri month grid. Empty days show that weekday's series as a "+ draft" slot (creates a Draft with date + series and opens it). Fridays alternate Play Theme / Outfit Repeater from the nearest Friday post; with none yet it says "Play Theme or Outfit Repeater". December shows a Color of the Year banner. Weekend posts are listed under the grid. On phones it becomes a one-column list.
- **Grid preview**: Approved + Posted, newest first, 4:5 tiles in a phone frame; "Approved" badge until posted; pinned post (setting `pinned_post_id`) first; carousel icon for multi-slide posts.
- **Needs queue**: open Needs by due date (overdue in red), big Upload / Done buttons. "Approve" label for Photo/Joke approval. Handwriting can't be marked Done until a photo is uploaded. Photos are shrunk to 2000px JPEG in the browser before upload. Recently done list with reopen. Sidebar badge shows the open count.
- **Post detail**: title, date, series, caption (warns on >5 hashtags, em dash, "save this", >2200 chars), Pinterest title (100), X text (280), notes, formula (formulas with unverified colors are disabled and say which color), ratio bar, verified-only facts/tips checklists, assets, app slide, open Needs + add a Need. Save sends only changed fields; server errors show inline.
- **Download for posting**: copies the caption to the clipboard and downloads `<date>-<slug>.zip` with `01-<template>.png`… and `caption.txt` (zip built in the browser, no library).
- **Mark posted** only appears on Approved posts; server also refuses Posted unless the post was Approved (creating a post as Posted directly is still allowed, for backfilling history).
- **Uploads**: `POST /api/upload` → Cloudinary when `CLOUDINARY_URL` is set (`cloud.py`, signed upload, untested until the account exists), else `uploads/` locally. Refuses on Vercel/Postgres without Cloudinary.
- Tested in the browser at desktop and phone size against a copy of the DB: calendar, slot → draft, detail save, formula blocking, zip download (validated with Python `zipfile`), Mark posted, pin, grid, upload + Done, Approve blocked while a Need is open. 16 unit tests pass.

---

## Phase 1 log (2026-12-05)

- `backstage.py`: 8 core tables (code is source of truth; extra fields added via API are kept), new field types `link` and `json`, read-only `rgb`, system fields `created_at/by`, `updated_at/by`.
- Rules: posts only link verified facts/tips and formulas with all-verified colors; no Approved/Posted with open Needs; Needs open/close moves post to "Needs you"/Draft; ratios sum to 100; hex format + rgb derived; Stylist convention needs source; Needs need an ask; deletes blocked (409) while linked.
- Auth: `API_KEYS` as `key:name`; `GET /api/me`. Local `.env` has generated keys for shivani and cofounder (gitignored).
- `seed.py`: 15 verified colors + Chocolate (unverified, no hex), 5 formulas (roles/fabrics only for Olive, from the mockup), 6 facts (Napoleon story split out as legend; Wada split into two one-sentence facts), 7 series, 7 Needs (chocolate hex + source links for each fact). No tips or assets seeded.
- To confirm with Shivani: seed colors are marked verified because they come from approved mockups; their `source` is blank. Facts are verified per the brief but have no links yet (Needs rows). `rule_check` left empty.
- Table view: link fields show names (colors with swatches), formula colors show ratio + role/fabric, sources show links or "no link", server error messages shown in alerts, "Signed in as" in the sidebar. Links/JSON are not editable in the table view yet (Phase 2 Post detail).
- `tests/test_backstage.py`: 14 tests (auth, attribution, types, every rule, Needs flow, deletes, seed).

---

## Phase 0 log (2026-12-05)

Copied: `app.py`, `db.py`, `templates/index.html`, `templates/docs.html`, `requirements.txt`, `vercel.json`, `Procfile`, `start.sh`, `start.bat`, `.gitignore`.

Not copied: `.env`, `content.db`, `.git`, `.claude/`, `IG_media/`, CSV/JSON exports, `import_*.py`, `fix_instagram_import.py`, `create_calendar_entries.py`, `sync_from_prod.py`, old README/PROJECT_NOTES.

Removed:
- `/api/import` route, `pyairtable` dependency, the import banner and its JS.
- Meridian core tables (Philosophy, World, Clarity & Education, Content Calendar, Threads, Journal) and their table IDs. `CORE_TABLE_IDS` and `_CORE_TABLE_SEEDS` are empty until Phase 1.
- Cross-table Status sync (Calendar ↔ source tables) in `db.py`. Backstage has one Posts table.
- Journal feature (modal, calendar strip, CSS, JS).
- Meridian field lists, table defaults, promote-to-table map, `drinkmeridian` handle, Meridian copy in `docs.html` (table IDs, Instagram import scripts, feed architecture).

Changed:
- Branding → Backstage / What Should I Wear; views renamed Calendar and Grid preview.
- Calendar and Grid preview read a single `Posts` table (`post_date`, `title`, `status`, `slides[].image_url`). They show empty until Phase 1 creates it; Phase 2 rebuilds both.
- Status colors for Backstage values: Draft · Needs you · Approved · Posted · Unused, plus Needs Open · Done.
- `slides` cell renders `[{template, content, image_url}]`.
- Local DB file `content.db` → `backstage.db`.
- `.gitignore` now commits `.claude/commands/` (for `/draft-week`) and ignores only `.claude/settings.local.json`; also ignores `renders/`.
- Added `.env.example`, `certifi`.
- Fixed (pre-existing bug): opening a table from Grid preview left the grid visible underneath; `selectTable()` now hides the feed section.

Still Meridian-shaped, to replace in Phase 1–2: the generic image-attachment and video-URL cell renderers in `renderCell()` (harmless, unused by Backstage fields), the "Ideas" promote button (only shows on a table named Ideas).

---

## Known issues / gotchas

See the Gotchas section in `README.md`. Additions specific to Backstage:
- `API_KEYS` unset → every API call returns 500 (fail closed). Set it in `.env` before first run.
- macOS AirPlay Receiver can hold port 5000; use `PORT=5050`.
