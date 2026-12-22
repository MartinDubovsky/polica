# AGENTS.md – Polica

Instructions for AI agents (and humans) who build and maintain **Polica**, a
self-hosted home library manager. Read this file fully before any change.

## Project status

- **Phase: implementation of stage 1.** Milestones M0–M8 are done: skeleton,
  accounts, libraries, the catalogue, the frontend screens (browse, add/scan,
  detail, map, wishes, history, trash, settings) and browsing (FTS5 search,
  filter trees, lists, saved views, global search, bulk edit), readings, loans,
  reading calendar and iCal feed, the MCP server with OAuth and proposals
  with their approval UI, shelf photos (straightening, shelf strips, spine
  boxes, the photo queue for Claude), the bookcase page, and notes, quotes and
  highlights with page photos and OCR (Tesseract), statistics, CSV export and
  the print view, automatic backups, notifications and email, full library
  export/import and CSV import, polish (M9: genres, security and accessibility
  audits, documentation, website), files (M10), reader (M11) and player (M12).
  The app is public: MIT licence, image on ghcr.io, website on GitHub Pages. The plan lives in
  [`docs/plan.md`](docs/plan.md) (in Slovak) and is the single source of truth
  for scope, architecture and decisions. Its section 2 is the decision log.
- When a decision changes, update `docs/plan.md` (including the decision log)
  in the same change. When a convention changes, update this file.

## Communication

- The owner writes in **Slovak**. Answer in Slovak, plainly and concisely.
- Code, identifiers, comments, commit messages and technical docs for agents:
  **English**. User documentation (`README.md`, `docs/`): English; `docs/plan.md`: Slovak.
- UI text is never hard-coded: every string goes through i18n.
  Languages: **sk** (default), **en**, **de**, **es**. Add keys to all four;
  if a translation is unknown, use English and mark it for review.
- Ask before decisions that the plan does not cover and that are hard to undo
  (data model, security, public behaviour). Record the answer in the plan.

## What Polica is (short)

Complete management of a household library: printed books, other printed
material, ebooks and audiobooks; locations on real shelves (map + photos);
reading history per person; loans in both directions; lists, saved views,
notes/quotes with OCR; statistics; export and backups. Claude accesses the
data through an MCP server; every MCP write is a **proposal** that a library
manager approves. Runs in Docker on the owner's x86_64 Linux server behind a
Cloudflare Tunnel. It is public, so other people run it too: no assumptions about
one server, and upgrades must keep working from every released version.

## Glossary (SK ↔ code)

| Slovak (UI) | Code | Meaning |
|---|---|---|
| Knižnica | `Library` | Top-level tenant, e.g. one household |
| Členstvo | `Membership` | User in a library with a role |
| Vlastník / Správca / Editor / Čitateľ | `owner` / `manager` / `editor` / `viewer` | Library roles; only owner and manager approve proposals |
| Správca inštancie | `instance admin` | Server-wide admin (first account); not a library role |
| Osoba | `Person` | Household member (account optional) or contact |
| Dielo | `Work` | The abstract text |
| Vydanie | `Edition` | A specific edition (ISBN, format, publisher…) |
| Exemplár | `Item` | A concrete copy: physical book or digital file |
| Séria | `Series` | |
| Žáner / Téma | `Genre` / `subjects` | Genres are codes from a fixed list (`genres.py`); topics are free tags |
| Čítanie | `Reading` | One reading of a work, with participants |
| Výpožička | `Loan` | Direction `out` or `in` |
| Želanie | `Wish` | Want to read / want to buy |
| Zoznam | `List` | User-defined collection of works |
| Pohľad | `View` | Saved filter + sort + display mode + columns |
| Poznámka / citát / zvýraznenie | `Note` (`note` / `quote` / `highlight`) | |
| Miestnosť / Regál / Polica | `Room` / `Bookcase` / `Shelf` | Physical locations |
| Fotka police | `ShelfPhoto` | Photo queued for processing via Claude |
| Sada návrhov / Návrh zmeny | `ChangeSet` / `Change` | Proposals awaiting approval |
| História zmien | `History` / audit | Applied changes, revertible |
| Kôš | trash | Soft-deleted records |

## Architecture (planned)

- **Backend:** Python 3.15, FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic,
  SQLite (WAL) with FTS5 (diacritics-insensitive), official MCP Python SDK
  (Streamable HTTP at `/mcp`), DB-backed background job queue, `uv` with a
  hash-locked lockfile.
- **Frontend:** SvelteKit + TypeScript, static adapter (SPA served by the
  backend), Tailwind with design tokens, Bits UI, Paraglide JS (i18n),
  TanStack Virtual, own SVG charts, API client generated from OpenAPI.
- **One container**, data in host directories: `/data` (DB, config, media),
  `/library` (ebook/audiobook files), `/backups`, `/dropin`, `/logs`.
- Details and rationale: `docs/plan.md` sections 3–4.

## Hard rules

1. **One write path.** Every write (UI, MCP, imports, jobs) goes through the
   service layer: validation, authorization, history, version check. No direct
   DB writes from routes, MCP tools or scripts.
2. **MCP writes are proposals.** MCP tools that change library content create
   `Change` records only. The only direct MCP write is the shelf-photo
   processing status. Never add an MCP tool that bypasses approval.
3. **Authorization everywhere.** Every service call checks library membership
   and role. Every endpoint and MCP tool has a test proving another library's
   data is not reachable (IDOR).
4. **No family-specific code.** One-off imports of the owner's own data are
   done by Claude through MCP proposals, never as parsers in the app. Generic
   importers (Polica export, generic CSV) are fine.
5. **No personal data in the repository.** No real names, exports, calendars
   or photos in code, fixtures, tests, docs or commits. Use invented sample data.
6. **Security is not optional** (plan section 12): Argon2id, secure cookies,
   CSRF, rate limits, strict CSP, upload validation and image re-encoding,
   path-traversal protection, outbound HTTP only to allow-listed hosts, no shell
   with user input, no default credentials, no hidden accounts, no telemetry,
   secrets never in repo or logs.
7. **Schema changes only via Alembic migrations**, tested up and down.
   A migration runs automatically on start, after an automatic backup.
   Migrations run with SQLite foreign keys off (`migrate.run_safely`): a batch
   rebuild drops the old table, which would otherwise cascade-delete rows. Add
   columns with a plain `op.add_column` when you can, and add a data-keeping
   case to `tests/test_migrations.py` for any migration that rebuilds a table.
8. **Data stays readable outside the app**: library files in the
   human-readable folder structure with `metadata.json` (plan section 10).
9. **Soft delete.** Deletions go to trash; permanent removal only by explicit
   trash purge or retention policy.
10. **Keep dependencies minimal.** Every new dependency needs a reason; prefer
    the standard library and existing deps. Pin and lock.

## Versioning and changelog

- Version = release date in CalVer: `YYYY.MM.DD`, or `YYYY.MM.DD.N` for more
  releases on the same day. Shown in the app and returned by the API.
- The changelog exists in four languages: `changelog/sk.md`, `en.md`, `de.md`,
  `es.md` (shown in the app in the user's language). Every user-visible change
  adds an entry to **all four** under the "upcoming" heading, written for users,
  grouped as New / Improved / Fixed / Security (translated headings). Releasing
  turns the upcoming section into a `## YYYY.MM.DD` heading in all four files;
  a test checks that the version headings match.

## Design

- Pastel blue (not saturated), deep navy text, a tiny butter-yellow accent,
  decorative forget-me-not flowers (logo, empty states, header), ratings shown
  as 1–5 forget-me-nots. Serif headings, rounded sans UI. Use design tokens;
  never hard-code colours.
- Mobile and desktop are both complete. Mobile: bottom bar (library, reading, a
  central "Add", wishes, "More" with everything else as tiles). Desktop: sidebar
  with "Add book" on top, bulk operations, keyboard shortcuts.
- Screen space goes to what matters: a page starts with `PageHead` (one row:
  title, count, actions) and content follows at once. Rare actions go into
  `MoreMenu` ("…"), explanations into the empty state, filters into a `chip-row`
  (on a phone the library's filters open in a sheet). Things that change rarely,
  such as the current library, stay out of the bars.
- Touch targets: 44 px for buttons and fields, 40 px for chips on coarse pointers
  (set globally in `src/app.css`); nothing may be reachable by hover only.
- Animations short (150–250 ms) and smooth; respect `prefers-reduced-motion`.
- Performance: interactions under 100 ms, smooth with 20 000+ items
  (virtualized lists, server-side filtering and pagination, cached thumbnails).
- Accessibility: WCAG 2.2 AA.

## Repository layout

```
backend/            Python package `polica` (FastAPI)
  polica/api/       HTTP routes (thin: parse, call a service, serialize)
    body_limit.py   request size limits before parsing; a new upload route must be listed there
  polica/services/  business logic; the only write path (see Hard rules)
    entities.py     generic create/update/delete/restore/undo + history
    catalog.py      entity specs (schemas, references, dependants) for the catalogue
    filters.py      filter tree (AND/OR/NOT) compiled to SQL; organize.py lists + views
    reading.py      readings and loans; calendar.py iCal export and feed tokens
    proposals.py    change sets: propose (dry run), approve, reject, withdraw
    oauth.py        OAuth clients, consent, grants and tokens for MCP
    photos.py       shelf photos: upload, straighten, shelf strips, bookcase view
    notes.py        notes, quotes, highlights (personal or shared), Markdown export
    reader.py       place in a file (per user, no history), bookmarks, progress mirrored into readings
    notifications.py what needs a user's attention; the daily email digest (mail_texts.py)
    stats.py        statistics of the library and of its readers (same filter tree)
    export.py       rows for the CSV export and the print view of filtered works
    transfer.py     full library export (ZIP) and its import as a new library
    csv_import.py   generic CSV import of books: preview, mapping, dry run, import
    enrich.py       fill in editions from Obálky knih (covers, ratings, annotation, contents); never overwrites
    files.py        ebook/audiobook files: layout on disk, metadata.json, renaming, purge
    file_imports.py the import queue: staging, reading, matching, accepting files
    integrations.py catalogue settings set by the instance admin in the UI (env wins; secrets encrypted)
  polica/mcp/       MCP server (tools, prompts) and the OAuth provider for the SDK
  polica/search.py  FTS5 index of works, kept up to date by session events
  polica/genres.py  the fixed list of genres, their names and the rules that sort catalogue topics into them
  polica/cli.py     commands for whoever runs the server (`python -m polica reset-password <email>`)
  polica/secret_box.py AES-GCM for secrets stored in the DB; key file <data>/config/secret.key
  polica/backups.py instance backups: ZIP snapshot, verify, rotation, daily scheduler
  polica/mailer.py  SMTP from the environment (stdlib smtplib); polica/jobs.py daily digest loop
  polica/files/     reading EPUB, PDF (separate limited process), MP3 and M4B; safe names
  polica/filejobs.py worker: import queue, drop-in folder, moving files after renames
  polica/ocr.py     Tesseract subprocess (fixed args, stdin/stdout, allow-listed languages)
  polica/models/    SQLAlchemy models
  polica/metadata/  external book data providers + allow-listed HTTP client
  polica/migrations Alembic migrations
  tests/            pytest (API-level tests through TestClient)
changelog/          user-facing changelog in sk/en/de/es
docs/*.md            user documentation in English (installation, configuration, guide, Claude, backup)
docs/plan.md        plan and decision log (Slovak)
docs/design/        design system and screen mock-ups from Google Stitch
frontend/           SvelteKit SPA (adapter-static), served by the backend
  src/lib/          API client, state, i18n helpers, components (`#lib/...`)
    barcode.ts      ISBN barcode reader (native BarcodeDetector or ZXing in JS)
  src/lib/reader/   reading in the app: `Engine` (engine.ts) over foliate-js (EPUB) and pdf.js (PDF), looks
  src/lib/player.svelte.ts the audiobook player, one for the whole app; UI in components/player/
  src/routes/read/  the full-screen reader, outside the app shell
  src/routes/       pages; `(app)/l/[lib]/...` are the library screens
  messages/         translations sk/en/de/es (Paraglide)
  e2e/              Playwright tests against the real backend; demo.ts seeds an invented library
                    (a11y.spec.ts runs axe over every screen: add new screens there)
docker/             Dockerfile, compose examples
website/            the public website (GitHub Pages): build.py + texts per language, screenshots
.github/            CI, release workflow, Dependabot
```

Adding a new kind of library record: write Create/Update schemas and an
`EntitySpec` in a service module, register it, add the collection name in
`polica/api/entities.py` (`COLLECTIONS`) and generate a migration. CRUD routes,
history, undo, trash and IDOR checks then come for free; still add tests.

## Commands

Backend (run in `backend/`, requires `uv`):

```
uv sync                                  # install
uv run ruff format polica tests          # format
uv run ruff check polica tests           # lint
uv run mypy                              # type-check (strict)
uv run pytest                            # tests
uv run pytest -m perf -s                 # performance test on a generated 20 000-book library (slow)
uv run alembic revision --autogenerate -m "..."   # new migration (set POLICA_DATA_DIR to a scratch dir)
uv run alembic check                     # models and migrations in sync
POLICA_DATA_DIR=./.data POLICA_BACKUP_DIR=./.data/backups \
  POLICA_EXPOSE_API_DOCS=true uv run python -m polica   # dev server on :8080 (POLICA_PORT)
                                         # the log shows the setup code for the first account
```

Docker (run in the repository root):

```
docker build -f docker/Dockerfile --build-arg POLICA_VERSION=dev -t polica .
docker run --rm -p 8080:8080 polica
```

Deployment examples: `docker/compose.example.yml`, with `docker/compose.cloudflare.example.yml`
on top for a Cloudflare Tunnel. A new or changed setting also goes into `docs/configuration.md`.
Releasing: update the four changelogs, then create a tag `YYYY.MM.DD` on `main`; the
`Release` workflow builds, scans and pushes the image to ghcr.io.

Every push to `main` also publishes `ghcr.io/martindubovsky/polica:dev` in about a minute
(`dev-image.yml`), without waiting for CI: for trying changes out, never for other users.
Run the checks locally before the push, as always.

Website: `python3 website/build.py` writes `_site/`; texts are in `website/texts/<lang>.json`
(all four languages), pictures come from `npm run screenshots`. A push to `main` publishes it.

Frontend (run in `frontend/`, Node 24+ (the image and CI use Node 26 LTS); the API client is generated from the
backend, so `uv` is needed too):

```
npm ci                       # install
npm run api                  # regenerate the typed API client after backend changes
npm run dev                  # dev server on :5173, proxies /api to the backend on :8080
npm run check                # i18n compile + svelte-check (strict, warnings fail)
npm run format               # prettier
npm run build                # static build into build/ (served via POLICA_STATIC_DIR)
npm run test:e2e             # Playwright; run `npm run build` first
                             # (POLICA_E2E_CHROMIUM=/path/to/chrome uses another Chromium;
                             # POLICA_E2E_PORT + POLICA_E2E_DIR let `--project desktop` and
                             # `--project mobile` run side by side; never both on one server)
npm run screenshots          # pictures for the website, in all languages (build first)
```

Design conventions: radii are concentric (inner = outer − padding; use the
`menu`/`menu-item` utilities, `Segmented` for switches); collections fill the
width, forms and text stay narrow and left-aligned; reserve space for content
that loads later (no layout jumps).

Frontend conventions: SvelteKit 3 uses `#lib/...` imports with explicit
extensions (`.ts`, `.svelte`, paraglide `.js`); Svelte 5 runes only; every text
via `m.key()` from `#lib/paraglide/messages.js`; colours only via tokens in
`src/app.css`; the backend caches `index.html`, so restart it after a rebuild.

## Workflow

- Work on a branch; open a PR only when the owner asks.
- Before finishing a change: lint, type-check and tests pass; new behaviour has
  tests; i18n keys exist in all four languages; `changelog/*.md` updated for
  user-visible changes; `docs/plan.md` updated if scope or decisions changed.
- CI (GitHub Actions): lint, type-check, tests, e2e, dependency audit, secret
  scan, image scan; on release builds and pushes the image to
  `ghcr.io/martindubovsky/polica`. CI runs only for pull requests, pushes to `main` and on demand, not for pushes to work
  branches: run the backend and frontend checks locally before every push.
  Dependabot runs monthly.
- Do not commit generated files, local data, `.env` files or secrets.
