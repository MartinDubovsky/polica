# Installation

## What you need

- A 64-bit Intel or AMD (`linux/amd64`) machine with Docker and Docker Compose 2.24 or newer.
  There is no ARM image yet.
- About 500 MB of memory in normal use. Photos, OCR and imports need more for a moment; the
  example allows up to 2 GB.
- Disk space for the database and images (roughly 1 GB for a few thousand books) plus your
  ebooks, audiobooks and backups.

## First start

```sh
mkdir -p polica/{data,library,backups,dropin} && cd polica
curl -Lo compose.yml https://raw.githubusercontent.com/MartinDubovsky/polica/main/docker/compose.example.yml
```

Open `compose.yml` and check two things:

- `user:` must own the four directories. `id -u` and `id -g` show your numbers.
- `POLICA_PUBLIC_URL` must be exactly the address you will open in the browser. Polica
  refuses changes coming from any other address (“origin not allowed”).

Then start it and look at the log:

```sh
docker compose up -d
docker compose logs polica
```

The log contains a line like this:

```
no account yet: create the administrator at http://localhost:8080/setup#ABCD-EFGH-JKLM (setup code ABCD-EFGH-JKLM)
```

Open the link and create your account. The code changes on every start and stops working
once the account exists. Other people join by invitation: Library settings → Members.

| Directory | In the container | Contents |
|---|---|---|
| `data` | `/data` | database, images, settings, logs |
| `library` | `/library` | ebook and audiobook files |
| `backups` | `/backups` | daily backups; best on another disk or a NAS |
| `dropin` | `/dropin` | files you copy here are imported and moved to `library` |

## From other devices in your network

Publish the port on all interfaces and use the server's address:

```yaml
    ports:
      - "8080:8080"
    environment:
      POLICA_PUBLIC_URL: http://192.168.1.10:8080
```

Everything works except scanning with the camera and the Claude connector: browsers allow
the camera only on HTTPS pages, and Claude connects only to HTTPS addresses.

## HTTPS with a reverse proxy

Point your proxy to port 8080 and set:

```yaml
    environment:
      POLICA_PUBLIC_URL: https://books.example.org
      POLICA_CLIENT_IP_HEADER: X-Real-IP
```

`POLICA_CLIENT_IP_HEADER` names the header in which the proxy passes the visitor's address.
Without it, everyone shares one limit of failed sign-ins. Set it only when Polica can be
reached *only* through the proxy, because anybody else could send a made-up header.

Caddy:

```
books.example.org {
    reverse_proxy 127.0.0.1:8080 {
        header_up X-Real-IP {remote_host}
    }
}
```

nginx:

```nginx
server {
    listen 443 ssl;
    server_name books.example.org;
    # ssl_certificate and ssl_certificate_key ...

    client_max_body_size 2g;          # imports of a whole library
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_buffering off;          # progress of imports
        proxy_request_buffering off;
        proxy_read_timeout 600s;
    }
}
```

## HTTPS with a Cloudflare Tunnel

No port has to be open on your router. Save
[`compose.cloudflare.example.yml`](../docker/compose.cloudflare.example.yml) next to
`compose.yml` as `compose.override.yml` and follow the steps at its top. The tunnel's public
hostname points to `http://polica:8080`.

- Cloudflare allows at most 100 MB per request. Ebooks and audiobooks are sent in small
  parts, so only the import of a whole library is limited.
- If you use Cloudflare Access and want to connect Claude, leave out the paths `/mcp`,
  `/register`, `/authorize`, `/token`, `/revoke` and `/.well-known/`.

## Installing it as an app

Open Polica on the phone and choose *Add to Home Screen* (Safari) or *Install app* (Chrome,
Edge). It needs HTTPS.

## Updating

```sh
docker compose pull && docker compose up -d
```

Polica saves a copy of the database before it upgrades it. Versions are named by date; to
stay on one, use its tag instead of `latest`, for example
`ghcr.io/martindubovsky/polica:2026.12.22`. Going back to an older version after an upgrade
of the database means [restoring a backup](backup.md).

## Forgotten password

```sh
docker compose exec polica python -m polica reset-password you@example.org
```

prints a new password and signs the account out everywhere.

## When something does not work

| | |
|---|---|
| “origin not allowed”, or nothing can be saved | `POLICA_PUBLIC_URL` differs from the address in the browser |
| Signing in seems to work but asks again | `POLICA_PUBLIC_URL` is `https://…` and you opened the page by `http://…` |
| The container restarts, “permission denied” in the log | `user:` does not own the directories |
| “too many failed logins” for everybody | set `POLICA_CLIENT_IP_HEADER` |
| No camera on the phone | the page is not on HTTPS, or the browser was denied the camera |

Logs: `docker compose logs polica`, or `data/logs`.
