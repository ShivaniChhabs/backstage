---
description: Draft the next 7 days of What Should I Wear posts (one every other day) into Backstage as Drafts, with rendered slides and Needs for anything missing
argument-hint: <first day to plan, YYYY-MM-DD>
---

Draft the posts due in the 7 days starting **$ARGUMENTS** into Backstage. Posts go out every other day, weekends included, so that is 3 or 4 posts; `plan` says which days.

You are drafting for Shivani. She approves everything before it posts, so your job is a strong first draft that never invents anything. **The hard rule: use only Colors, Facts and Tips that are verified in Backstage. Anything missing becomes a Need. Never fill a gap with a plausible value.**

Run everything from the Backstage folder. `PY=.venv/bin/python`.

## 1. Make sure Backstage is running

Drafts go to the **live** Backstage (https://backstagewhatshouldiwear.vercel.app): `.env` sets `BACKSTAGE_URL` to it and `BACKSTAGE_KEY` to the production `claude` key. Rendering still happens on this Mac; the slide images upload to Cloudinary through the live site.

```bash
$PY -c "from slides.render import Api; a=Api(); print(a.base, a.call('GET','/api/me'))"
```

It should print the live address and `{'user': 'claude'}`. If it's a 401, stop and tell Shivani the `claude` key in `.env` doesn't match `API_KEYS` on Vercel. Only draft against the local copy (`http://127.0.0.1:5050`) if Shivani asks for a test run.

## 2. Read the rules

Read every file in `content-bible/`. They override anything here about tone, captions, series and layout. Pay most attention to `voice.md`, `captions.md` and `series.md`.

## 3. See the week and the library

```bash
$PY -m slides.week plan $ARGUMENTS
$PY -m slides.week library
```

- `plan` gives each post day (`slots`): its date, series, the templates to use in order (including `app-tag` when `app_slide` is true) and `skip` if a post already exists. **Never draft over a skipped slot**, and draft nothing on days that aren't slots. `posts_off_cadence` lists posts on in-between days; leave them alone. For a longer stretch add `--days 14`.
- `library` lists what you may use: verified colors, formulas (with `usable` and what blocks them), verified facts and tips (with ids), approved assets, and `recent_posts`. Don't repeat a formula, fact or topic from `recent_posts`.
- The content each template takes is documented at the top of `slides/build.py` and in the `TEMPLATES` table there; `slides/samples.json` has a working example of every template. Read both before writing slides.

## 4. Draft each day

For each slot that isn't skipped, write `drafts/<date>.json`:

```json
{"post": {"title": "...", "series": "...", "post_date": "YYYY-MM-DD", "app_slide": true,
          "caption": "...", "pinterest_title": "...", "x_text": "...", "notes": "..."},
 "slides": [{"template": "...", "content": {...}}, ...],
 "needs": [{"type": "Joke approval", "ask": "OK this line? \"...\""}]}
```

Rules while drafting:

- **Facts:** every history paragraph and fun fact names a verified fact (`"fact": "<id>"`). You may reword for flow; you may not change the meaning. A legend says "legend".
- **Free text** (titles, intros, rows, notes, captions) may restate verified facts and tips, formula data, or plain opinion and how-to. **Any other factual claim** (a date, a name, "X was invented by", how a fabric behaves) needs a verified Fact or Tip. If there isn't one, leave the claim out and add a `"Fact check"` Need with the exact claim you wanted to make.
- **Colors** by name from the library. A shade you want that isn't there is a Need (`"Other"`: "Add a verified color for …"), not a hex.
- **Photos:** use an approved asset if one fits (`"asset": "<id>"`). Otherwise give a clear `label` ("moss on wet stone"); the renderer shows a placeholder and opens the photo Need itself.
- **Handwritten notes:** one per slide at most, short (under 8 words), dry. The renderer opens the "Write: …" Need itself; don't add it.
- **Jokes:** any line meant to be funny gets a `"Joke approval"` Need quoting it exactly.
- **Runway:** you can't see shows, so don't describe looks you haven't been given. If there are no runway looks in the library or notes, make the Runway Reference slot a stub (step 5).
- **Caption:** follows `captions.md`. One first-person line about the app, max 5 hashtags, no em dashes, never "save this". Pinterest title ≤100 characters, X text ≤280.

Check it, fix what it reports, and repeat until it passes:

```bash
$PY -m slides.week draft drafts/<date>.json --check
```

Look at the rendered PNGs it points to before creating anything. Fix anything that looks wrong even if the checks pass. Then create it:

```bash
$PY -m slides.week draft drafts/<date>.json
```

## 5. When a slot can't be drafted

If a slot's series needs something that doesn't exist yet (no usable formula, no verified tips for an Influence Code, no runway looks), don't force it. Write the same file with `post` (including `notes` that describe the idea and what you'd draft) and `needs` saying exactly what's missing, no slides, and run:

```bash
$PY -m slides.week stub drafts/<date>.json
```

## 6. Summary

End with a short table: date, series, title, status, open Needs. Then list every Need you opened that only Shivani can do (handwriting, photos, jokes, facts), grouped by type, with due dates. Don't claim anything is done that the tool output doesn't show.
