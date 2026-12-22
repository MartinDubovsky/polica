# Security

## Reporting a vulnerability

Please report it privately: on GitHub open *Security → Report a vulnerability* in this
repository. Do not open a public issue. Describe the version, the steps and the impact; a
proof of concept helps. Please test only on your own installation.

Fixes are released for the latest version only.

## How Polica is protected

- Passwords are hashed with Argon2id, failed sign-ins are limited, and there are no default
  accounts. Creating the first account needs a one-time code from the server log.
- Session cookies are `HttpOnly` and `SameSite`; changes need a CSRF token and the right
  origin. A strict Content-Security-Policy allows no foreign or inline scripts.
- Every operation checks the membership and role in the library, and tests prove for every
  endpoint that another library's data stays out of reach.
- Uploaded images are re-encoded, documents are read with limits on size, memory and time,
  and scripts inside ebooks never run.
- Outgoing requests go only to a fixed list of hosts. There is no telemetry.
- The container runs without root, privileges or a writable file system, except for its
  volumes.
- Dependencies are locked with hashes; dependencies, code and the image are scanned in CI.

## Running it safely

- Use HTTPS as soon as Polica leaves your home network.
- Set `POLICA_CLIENT_IP_HEADER` only behind a proxy that always sets that header.
- Backups contain everything, including personal notes. Keep them where only you can read them.
