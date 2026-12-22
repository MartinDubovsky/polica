# Contributing

Bug reports, ideas, translations and code are welcome. For anything bigger than a fix,
please open an issue first, so that we agree on the direction before you spend time on it.

## Development

You need [uv](https://docs.astral.sh/uv/) and Node.js 24 or newer; uv installs Python.
Tesseract is needed only for reading text from photos.

```sh
# backend on :8080; the log shows the setup code
cd backend
uv sync
mkdir -p .data
POLICA_DATA_DIR=./.data POLICA_BACKUP_DIR=./.data/backups \
POLICA_LIBRARY_DIR=./.data/library POLICA_DROPIN_DIR=./.data/dropin \
POLICA_PUBLIC_URL=http://localhost:5173 uv run python -m polica

# frontend on :5173, in another terminal
cd frontend
npm ci
npm run api
npm run dev
```

Before a pull request:

```sh
cd backend && uv run ruff format polica tests && uv run ruff check polica tests && uv run mypy && uv run pytest
cd frontend && npm run format && npm run check && npm run build && npm run test:e2e
```

[AGENTS.md](AGENTS.md) describes the architecture, the conventions and the rules that are not
negotiable, such as one write path through the services and a test for every endpoint that
another library's data cannot be reached. It is written for AI agents but holds for everyone.
Its commands section is the complete list.

## Translations

The texts of the app are in `frontend/messages/<language>.json`, those of the website in
`website/texts/`, the changelog in `changelog/`. Polica addresses people informally. If you
speak one of the languages and something sounds wrong, a small pull request or an issue with
the better wording helps a lot.

A new language needs `messages/<code>.json`, the code in `frontend/project.inlang/settings.json`
and the places that list the languages (search for `"es"`).

## Sample data

Do not use real people, libraries, calendars or photos in code, tests, issues or screenshots.
`frontend/e2e/demo.ts` creates an invented library.

## Licence

By contributing you agree that your contribution is published under the [MIT licence](LICENSE).
