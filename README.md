# Backstage

The content tool for **What Should I Wear** (Instagram @whatshouldiwear.app). It holds the content libraries (colors, formulas, facts, tips, assets), plans posts on a calendar (one every other day, series in rotation), renders carousel slides in the brand style, and queues anything that needs a founder's input. A Claude Code command (`/draft-week`) drafts posts into it. Posting is manual.

Forked from Meridian's Airtable Dupe (Flask + one-file HTML frontend + JSON records). See `PROJECT_NOTES.md` for the build phases and decisions.

---

## Architecture

```
Browser (desktop or phone)
    │  HTTPS, X-API-Key header
    ▼
Flask app (Vercel serverless in production, python3 app.py locally)
    │  SQLAlchemy
    ▼
SQLite (backstage.db, local)  or  Neon Postgres via pg8000 (production)

Slide rendering runs on a Mac, not on Vercel:
/draft-week → HTML templates → Playwright → PNG → Cloudinary → image URL saved on the Post
```

- **Flask** backend, no build step.
- **Plain HTML/JS** frontend (`templates/index.html` + `static/backstage.js`): no npm, no React, no build.
- **pg8000**, not psycopg2: pure Python, works on Vercel serverless.
- **NullPool**: no connection pool across serverless invocations.
- Playwright's browser is too large for a Vercel function, so rendering is local only.

## Project structure

```
Backstage/
├── app.py              # Flask routes, auth, table config, validation
├── db.py               # All SQL (SQLite locally, Postgres in production)
├── cloud.py            # Cloudinary upload (production)
├── templates/
│   ├── index.html      # Frontend shell, table view, shared helpers
│   └── docs.html       # API reference, served at /docs
├── static/
│   ├── backstage.js    # Calendar, Grid preview, Needs queue, Post detail
│   └── backstage.css
├── requirements.txt
├── vercel.json         # Routes everything to app.py
├── copy_to_cloud.py    # One-off: local DB + uploads → Neon + Cloudinary
├── Procfile            # For non-Vercel hosts
├── start.sh / start.bat
├── .env.example        # Copy to .env
├── README.md
└── PROJECT_NOTES.md    # Phases, decisions, gotchas
```

Also: `backstage.py` (tables + content rules), `seed.py` (brief's seed data, safe to re-run), `tests/`.

`slides/` holds the slide templates and renderer.

`content-bible/` holds the content rules `/draft-week` follows.

`.claude/commands/draft-week.md` is the `/draft-week` command.

## Running locally

```bash
cd "~/Desktop/Closet App/Backstage"
cp .env.example .env        # then set API_KEYS
pip3 install -r requirements.txt
python3 app.py
```

Then `python3 seed.py` to load the seed data. Run tests with `python3 -m unittest discover tests`.

Open http://127.0.0.1:5050 and log in with one of your `API_KEYS`. Or double-click `start.sh` (Mac) / `start.bat` (Windows).

> Keep it on 5050. Locally, uploaded photos and rendered slides are saved as `http://127.0.0.1:5050/uploads/…`, so they only show while Backstage runs on that port. In production they live in Cloudinary instead.

## Rendering slides (Mac only)

Needs Google Chrome. One-time setup:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-render.txt
```

| Command | Does |
|---|---|
| `.venv/bin/python -m slides.render samples` | Renders every template to `renders/samples/` |
| `.venv/bin/python -m slides.render post <id> --dry-run` | Renders a post to `renders/<id>/`, changes nothing |
| `.venv/bin/python -m slides.render post <id>` | Renders, checks, uploads, saves image URLs, opens photo Needs |

`post` uses `BACKSTAGE_URL` (default `http://127.0.0.1:5050`) and `BACKSTAGE_KEY` from `.env` (the `claude` key, so its edits show as "claude"). Approved/Posted posts need `--force`.

## Drafting a week: `/draft-week`

Open Claude Code **in this folder** (`cd Backstage && claude`), start Backstage, then:

```
/draft-week 2026-12-21
```

It reads `content-bible/`, plans the week (`slides.week plan`), checks the verified library (`slides.week library`), writes each post to `drafts/<date>.json`, checks and renders it, and only then creates it as a Draft with its Needs. A day that can't be drafted honestly (no verified tips, no runway looks) becomes a stub post with Needs saying what's missing. The command is `.claude/commands/draft-week.md`; the tools are in `slides/week.py`.

Run the tests with `.venv/bin/python -m unittest discover tests` (the week tests need the render venv).

## Moving the local Backstage to production

After Neon and Cloudinary exist, copy everything you built locally (library, drafts, Needs, photos):

```
DATABASE_URL='<neon url>' CLOUDINARY_URL='<cloudinary url>' .venv/bin/python copy_to_cloud.py           # dry run
DATABASE_URL='<neon url>' CLOUDINARY_URL='<cloudinary url>' .venv/bin/python copy_to_cloud.py --apply
```

Record ids stay the same, and local photo links (`127.0.0.1:5050/uploads/…`) are uploaded to Cloudinary and rewritten. It refuses a non-empty database unless `--merge`.

## Environment variables

| Variable | Where | Notes |
|---|---|---|
| `API_KEYS` | `.env` locally, Vercel in production | `key:name` pairs, comma-separated. The name is saved as `updated_by`. The app refuses requests (500) if unset. |
| `DATABASE_URL` | Vercel only | Neon connection string. Unset locally → SQLite. |
| `CLOUDINARY_URL` | Vercel (and your Mac for rendering) | `cloudinary://KEY:SECRET@CLOUD`. Unset locally → uploads go to `uploads/`. |

Generate a key: `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`

## API

Full reference at `/docs`. Every route except `/` and `/docs` needs `X-API-Key: <key>` (or `?key=`).

| Route | Method | What it does |
|---|---|---|
| `/api/tables` | GET, POST | List tables, create a table |
| `/api/tables/<table_id>` | PATCH, DELETE | Edit or delete a non-core table |
| `/api/schema/<table_id>` | GET | Dropdown/checkbox schema |
| `/api/records/<table_id>` | GET, POST | List (with `?field=value` filters), create |
| `/api/records/<table_id>/<id>` | GET, DELETE | One record |
| `/api/create/<table_id>` | POST | Create with `{"fields": {...}}`, returns the record |
| `/api/update/<table_id>/<id>` | PATCH | `{"field","value"}` or `{"fields": {...}}` |
| `/api/fields/<table_id>` | POST | Add a field |
| `/api/fields/<table_id>/<name>` | DELETE | Remove a field from every record |
| `/api/settings/<key>` | GET, POST | Shared key/value settings (e.g. pinned post) |
| `/api/db-status` | GET | Record counts; also used to test a key |

## Database

One `records` table; each row's fields are a JSON string:

```sql
CREATE TABLE records (
    id         TEXT PRIMARY KEY,
    table_id   TEXT NOT NULL,
    fields     TEXT NOT NULL,
    updated_at TEXT
);
```

Table definitions live in the same table under `table_id = 'tblConfig'`, settings under `'tblSettings'`. Adding a field needs no migration.

## Gotchas (carried over from Airtable Dupe)

- **pg8000 + Neon SSL**: strip `?sslmode=require` from `DATABASE_URL` and pass an `ssl_context` instead (done in `db.py`). Backstage verifies the certificate using `certifi`; Airtable Dupe had verification turned off.
- **NullPool** on Postgres: required for serverless.
- **JSON in TEXT, not JSONB**: pg8000 returns JSONB oddly; `_parse_fields` handles both.
- **Column resize** needs `table-layout: fixed` *and* an explicit pixel width on the table: `applyTableWidth()` runs on every resize tick.
- **Column reorder uses plain mouse events**; the HTML5 drag API fights the resize handles.
- **Never put `display:none` and `display:flex` in the same inline style**: the second one wins.
- **Vercel Hobby plan** only deploys commits from the account owner, unless the repo is public. Decide repo visibility before Phase 6.
- **Cold starts** re-run `init_db()` and reload table configs from the DB; both are safe to repeat.
