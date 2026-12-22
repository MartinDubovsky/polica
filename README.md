<p align="center"><img src="frontend/static/icons/icon-192.png" alt="" width="96" height="96"></p>
<h1 align="center">Polica</h1>
<p align="center">Every book in the house, and where it stands.<br>
A self-hosted home library for printed books, ebooks and audiobooks.</p>
<p align="center"><a href="https://martindubovsky.github.io/polica/">Website</a> ·
<a href="docs/installation.md">Installation</a> ·
<a href="docs/user-guide.md">User guide</a> ·
<a href="changelog/en.md">What’s new</a></p>

![The library as a wall of covers](website/assets/screens/en/library.webp)

*Polica* means “shelf” in Slovak. It keeps track of the books you own, the room and shelf
each one stands on, who has read it and who has borrowed it. It runs in one container on
your own server.

- **Add books** by scanning the barcode with a phone, by title, from a photo of the cover
  or from a spreadsheet. Details and covers come from Google Books and Open Library.
- **Find them**: a map of your rooms and bookcases, photos of the real shelves, search that
  ignores accents, filters you can combine and save.
- **Remember reading**: who read what and when, ratings, a calendar, quotes and notes, also
  from a photo of the page. Loans in both directions, with reminders.
- **Read and listen** to EPUB, PDF, MP3 and M4B in the browser. Files stay on the disk in
  readable folders by author and title.
- **Ask Claude** (optional): it can read the library and propose changes, for example the
  books in a photo of a shelf. Nothing changes until you approve it.
- **Keep your data**: daily backups, a full export that opens without Polica, no telemetry.
- Several libraries and people with roles; English, Slovak, German and Spanish; phone and
  desktop, light and dark.

## Quick start

You need Docker with Docker Compose on a 64-bit Intel or AMD machine.

```sh
mkdir -p polica/{data,library,backups,dropin} && cd polica
curl -Lo compose.yml https://raw.githubusercontent.com/MartinDubovsky/polica/main/docker/compose.example.yml
docker compose up -d
docker compose logs polica
```

The log shows a link with a one-time code for creating the first account, which becomes
the administrator. Polica then runs at <http://localhost:8080>.

Scanning with a phone and connecting Claude need HTTPS. [Installation](docs/installation.md)
shows how to put Polica behind a reverse proxy or a Cloudflare Tunnel.

## Documentation

| | |
|---|---|
| [Installation](docs/installation.md) | first start, HTTPS, updating, forgotten password |
| [Configuration](docs/configuration.md) | every environment variable |
| [User guide](docs/user-guide.md) | what Polica can do and where to find it |
| [Connecting Claude](docs/claude.md) | setting up the connector, proposals, prompts |
| [Backup and restore](docs/backup.md) | what is saved, how to restore, moving to another server |
| [Contributing](CONTRIBUTING.md) | development setup, tests, translations |
| [Security](SECURITY.md) | reporting a vulnerability, how Polica is protected |

The [plan and decision log](docs/plan.md) is in Slovak.

## Licence

[MIT](LICENSE). The app includes other open-source software under its own licences, among
them foliate-js (MIT), pdf.js (Apache 2.0), the Fraunces and Nunito Sans fonts (OFL) and,
in the container image, Tesseract (Apache 2.0). Book data from Google Books, Open Library
and Obálky knih is subject to the terms of those services.
