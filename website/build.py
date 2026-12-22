"""Build the public website into ``_site``: ``python website/build.py``.

One page per language from the texts in ``texts/<lang>.json``; standard library only.
The screenshots come from ``npm run screenshots`` in ``frontend/``.
"""

import json
import shutil
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
OUT = ROOT / "_site"
URL = "https://martindubovsky.github.io/polica"
REPO = "https://github.com/MartinDubovsky/polica"
RAW = "https://raw.githubusercontent.com/MartinDubovsky/polica/main/docker"
LANGS = {"en": "English", "sk": "Slovenčina", "de": "Deutsch", "es": "Español"}

# The books on the shelf at the top lead to the sections: (section, height, width, colour)
SPINES = [
    ("add", 236, 54, "navy"),
    ("map", 206, 44, "butter"),
    ("reading", 248, 62, "blue"),
    ("ebooks", 218, 46, "cream"),
    ("stats", 230, 42, "sage"),
    ("claude", 252, 56, "plum"),
    ("yours", 210, 48, "sky"),
    ("install", 240, 60, "deep"),
]
STEPS = {
    "get": f"mkdir -p polica/{{data,library,backups,dropin}} && cd polica\n"
    f"curl -Lo compose.yml {RAW}/compose.example.yml",
    "start": "docker compose up -d",
    "account": "docker compose logs polica",
}
UPDATE = "docker compose pull && docker compose up -d"


def path(lang: str) -> str:
    return "" if lang == "en" else f"{lang}/"


def page(lang: str) -> str:
    text: dict = json.loads((HERE / "texts" / f"{lang}.json").read_text(encoding="utf-8"))
    up = "" if lang == "en" else "../"

    def t(key: str) -> str:
        value = text
        for part in key.split("."):
            value = value[part]
        return escape(str(value), quote=True)

    def shot(name: str, *, phone: bool = False, eager: bool = False, dark: str = "") -> str:
        size = 'width="780" height="1600"' if phone else 'width="2560" height="1600"'
        base = f"{up}assets/screens/{lang}"
        img = (
            f'<img src="{base}/{name}.webp" alt="{t(f"alt.{name}")}" {size}'
            f"{'' if eager else ' loading="lazy"'}>"
        )
        if dark:
            source = f'<source srcset="{base}/{dark}.webp" media="(prefers-color-scheme: dark)">'
            img = f"<picture>{source}{img}</picture>"
        return f'<div class="{"phone" if phone else "screen"}">{img}</div>'

    def section(key: str, picture: str, *, flip: bool = False) -> str:
        points = "".join(f"<li>{escape(p)}</li>" for p in text[key]["points"])
        return f"""
<section id="{key}" class="feature{" flip" if flip else ""}">
  <div class="words"><h2>{t(f"{key}.title")}</h2><p>{t(f"{key}.text")}</p><ul>{points}</ul></div>
  {picture}
</section>"""

    spines = "".join(
        f'<a href="#{key}" class="spine {colour}" style="--h:{height}px;--w:{width}px">'
        f"<span>{t(f'spines.{key}')}</span></a>"
        for key, height, width, colour in SPINES
    )
    languages = "".join(
        f'<a href="{up}{path(code) or "./"}" lang="{code}" hreflang="{code}"'
        f"{' aria-current="page"' if code == lang else ''}>{name}</a>"
        for code, name in LANGS.items()
    )
    alternates = "".join(
        f'<link rel="alternate" hreflang="{code}" href="{URL}/{path(code)}">' for code in LANGS
    )
    steps = "".join(
        f"<li><h3>{t(f'install.{key}.title')}</h3><p>{t(f'install.{key}.text')}</p>"
        f'<pre tabindex="0"><code>{escape(code)}</code></pre></li>'
        for key, code in STEPS.items()
    )
    docs = "".join(
        f'<li><a href="{REPO}/blob/main/docs/{file}">{t(f"docs.{key}")}</a></li>'
        for key, file in (
            ("installation", "installation.md"),
            ("configuration", "configuration.md"),
            ("guide", "user-guide.md"),
            ("claude", "claude.md"),
            ("backup", "backup.md"),
        )
    )
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{t("title")}</title>
<meta name="description" content="{t("lead")}">
<meta property="og:title" content="{t("title")}">
<meta property="og:description" content="{t("lead")}">
<meta property="og:type" content="website">
<meta property="og:url" content="{URL}/{path(lang)}">
<meta property="og:image" content="{URL}/assets/social.jpg">
<link rel="canonical" href="{URL}/{path(lang)}">
{alternates}<link rel="alternate" hreflang="x-default" href="{URL}/">
<link rel="icon" href="{up}assets/icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}assets/style.css">
</head>
<body>
<header class="top">
  <a class="brand" href="./"><img src="{up}assets/icon.svg" alt="" width="36" height="36">Polica</a>
  <nav class="languages" aria-label="{t("languages")}">{languages}</nav>
</header>
<main>
<section class="hero">
  <h1>{t("heading")}</h1>
  <p class="lead">{t("lead")}</p>
  <p class="actions"><a class="button" href="#install">{t("cta.install")}</a>
  <a class="button quiet" href="{REPO}">{t("cta.source")}</a></p>
  <nav class="shelf" aria-label="{t("contents")}"><div class="books">{spines}</div></nav>
</section>
<div class="wide">{shot("library", eager=True, dark="library-dark")}</div>
{section("add", shot("phone-library", phone=True))}
{section("map", shot("bookcase"), flip=True)}
{section("reading", shot("reading"))}
{section("ebooks", shot("phone-reader", phone=True), flip=True)}
{section("stats", shot("stats"))}
{section("claude", shot("proposal"), flip=True)}
{section("yours", shot("book"))}
<section id="install" class="install">
  <h2>{t("install.title")}</h2>
  <p>{t("install.text")}</p>
  <ol>{steps}</ol>
  <div class="notes">
    <div><h3>{t("install.https.title")}</h3><p>{t("install.https.text")}</p></div>
    <div><h3>{t("install.update.title")}</h3><p>{t("install.update.text")}</p>
    <pre tabindex="0"><code>{UPDATE}</code></pre></div>
    <div><h3>{t("docs.title")}</h3><ul>{docs}</ul></div>
  </div>
</section>
</main>
<footer>
  <p>{t("footer")}</p>
  <p><a href="{REPO}">GitHub</a> <a href="{REPO}/blob/main/changelog/{lang}.md">{t("changelog")}</a>
  <a href="{REPO}/blob/main/LICENSE">{t("license")}</a></p>
</footer>
</body>
</html>
"""


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(HERE / "assets", OUT / "assets")
    shutil.copy(ROOT / "frontend" / "static" / "favicon.svg", OUT / "assets" / "icon.svg")
    for lang in LANGS:
        target = OUT / path(lang) / "index.html"
        target.parent.mkdir(exist_ok=True)
        target.write_text(page(lang), encoding="utf-8")
    (OUT / ".nojekyll").touch()
    print(f"built {OUT}")


if __name__ == "__main__":
    main()
