# Configuration

Polica is configured by environment variables, in `environment:` of the compose file.
Everything has a sensible default; only `POLICA_PUBLIC_URL` has to be set. Restart the
container after a change (`docker compose up -d`).

`POLICA_GOOGLE_BOOKS_API_KEY`, `POLICA_SMTP_PASSWORD` and `POLICA_SETUP_CODE` can also come
from a file (a Docker secret): add `_FILE` to the name and give the path.

## Address and access

| Variable | Default | |
|---|---|---|
| `POLICA_PUBLIC_URL` | `http://localhost:8080` | The address in the browser, with scheme and port |
| `POLICA_PORT` | `8080` | The port Polica listens on in the container |
| `POLICA_CLIENT_IP_HEADER` | – | The header with the visitor's address from a trusted proxy: `X-Real-IP`, `X-Forwarded-For` (its last address is used) or `CF-Connecting-IP` |
| `POLICA_COOKIE_SECURE` | by the address | Cookies over HTTPS only; on when the public address is `https://` |
| `POLICA_SESSION_DAYS` | `30` | How long you stay signed in |
| `POLICA_SETUP_CODE` | random | The code for the first account, shown in the log |
| `POLICA_LOGIN_MAX_FAILURES` | `5` | Failed sign-ins before an account is locked for a while |
| `POLICA_LOGIN_LOCKOUT_MINUTES` | `15` | For how long |
| `POLICA_TIMEZONE` | `UTC` | For the backup and email times, e.g. `Europe/Bratislava` |

## Book catalogues

Also in the app: Server administration → Integrations. A value set here wins and is shown
locked there.

| Variable | Default | |
|---|---|---|
| `POLICA_GOOGLE_BOOKS_ENABLED` | `true` | |
| `POLICA_GOOGLE_BOOKS_API_KEY` | – | Without a key the shared free quota runs out quickly |
| `POLICA_OPEN_LIBRARY_ENABLED` | `true` | |
| `POLICA_METADATA_CONTACT` | – | An email or address sent to Open Library, which asks for one |
| `POLICA_OBALKY_KNIH_ENABLED` | `false` | Czech and Slovak books: covers, ratings, annotations and basic details; answers only libraries registered by IP address at obalkyknih.cz |
| `POLICA_HTTP_TIMEOUT_SECONDS` | `10` | |

## Files

| Variable | Default | |
|---|---|---|
| `POLICA_FILE_MAX_MB` | `4096` | The largest ebook or audiobook |
| `POLICA_IMPORT_MAX_MB` | `2048` | The largest library export to import |
| `POLICA_DROPIN_ENABLED` | `true` | Take files from `/dropin` |
| `POLICA_DROPIN_SECONDS` | `30` | How often it is checked |

## Backups

| Variable | Default | |
|---|---|---|
| `POLICA_BACKUP_ENABLED` | `true` | Turn off if you back up `/data` another way |
| `POLICA_BACKUP_TIME` | `03:30` | |
| `POLICA_BACKUP_KEEP_DAILY` | `7` | |
| `POLICA_BACKUP_KEEP_WEEKLY` | `4` | |
| `POLICA_BACKUP_KEEP_MONTHLY` | `12` | |
| `POLICA_BACKUP_INCLUDE_LIBRARY` | `false` | Also save ebook and audiobook files (large) |

## Email

Optional: invitations, a daily summary and failed backups.

| Variable | Default | |
|---|---|---|
| `POLICA_SMTP_HOST` | – | Turns email on |
| `POLICA_SMTP_PORT` | `587` | `465` means TLS from the start |
| `POLICA_SMTP_USERNAME`, `POLICA_SMTP_PASSWORD` | – | |
| `POLICA_SMTP_FROM` | – | e.g. `Polica <polica@example.org>` |
| `POLICA_SMTP_STARTTLS` | `true` | |
| `POLICA_NOTIFY_TIME` | `08:00` | When the daily summary is sent |

## Claude and proposals

| Variable | Default | |
|---|---|---|
| `POLICA_MCP_ENABLED` | `true` | The connector at `/mcp`; needs a public HTTPS address |
| `POLICA_MCP_ACCESS_TOKEN_MINUTES` | `60` | |
| `POLICA_MCP_REFRESH_TOKEN_DAYS` | `30` | An unused connection ends after this time |
| `POLICA_MCP_REQUESTS_PER_MINUTE` | `120` | |
| `POLICA_PROPOSAL_EXPIRE_DAYS` | `90` | Undecided proposals expire |

## Logs and directories

| Variable | Default | |
|---|---|---|
| `POLICA_LOG_LEVEL` | `INFO` | |
| `POLICA_LOG_TO_FILE` | `true` | Also into `/data/logs` |
| `POLICA_LOG_DIR` | `/data/logs` | |
| `POLICA_DATA_DIR`, `POLICA_LIBRARY_DIR`, `POLICA_BACKUP_DIR`, `POLICA_DROPIN_DIR` | `/data`, `/library`, `/backups`, `/dropin` | For running without Docker |
| `POLICA_EXPOSE_API_DOCS` | `false` | Interactive API documentation at `/api/docs` |

## Outgoing connections

Polica contacts only the book catalogues you leave on (Google Books, Open Library, and
Obálky knih with its Slovak file server obalky.cvtisr.sk) and your mail server. It sends no
telemetry and does not look for updates.
