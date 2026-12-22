"""Exports of the filtered works: a CSV file and the rows of the print view."""

import csv
import io
import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel

from polica import genres
from polica.api.browse import WorkCard, WorkFilter
from polica.api.deps import CtxDep
from polica.services import export as svc
from polica.services.browse import Sort

router = APIRouter(prefix="/libraries/{library_id}/export", tags=["export"])

Lang = Literal["sk", "en", "de", "es"]
PRINT_LIMIT = 5000

HEADERS: dict[str, dict[str, str]] = {
    "sk": {"title": "Názov", "subtitle": "Podnázov", "authors": "Autori", "series": "Séria",
           "series_position": "Diel", "year": "Rok vydania", "audience": "Pre koho",
           "genres": "Žánre", "subjects": "Témy",
           "formats": "Formáty", "isbn": "ISBN", "publisher": "Vydavateľ",
           "language": "Jazyk", "pages": "Strany", "copies": "Exempláre", "location": "Miesto",
           "added": "Pridané", "read_by": "Prečítal(a)", "last_read": "Naposledy dočítané",
           "rating": "Hodnotenie", "community_rating": "Hodnotenie čitateľov (Obálky knih)",
           "id": "ID"},
    "en": {"title": "Title", "subtitle": "Subtitle", "authors": "Authors", "series": "Series",
           "series_position": "Volume", "year": "Year", "audience": "Audience",
           "genres": "Genres", "subjects": "Topics",
           "formats": "Formats", "isbn": "ISBN", "publisher": "Publisher",
           "language": "Language", "pages": "Pages", "copies": "Copies", "location": "Location",
           "added": "Added", "read_by": "Read by", "last_read": "Last finished",
           "rating": "Rating", "community_rating": "Readers' rating (Obálky knih)",
           "id": "ID"},
    "de": {"title": "Titel", "subtitle": "Untertitel", "authors": "Autoren", "series": "Reihe",
           "series_position": "Band", "year": "Erscheinungsjahr", "audience": "Zielgruppe",
           "genres": "Genres", "subjects": "Themen",
           "formats": "Formate", "isbn": "ISBN", "publisher": "Verlag",
           "language": "Sprache", "pages": "Seiten", "copies": "Exemplare", "location": "Standort",
           "added": "Hinzugefügt", "read_by": "Gelesen von", "last_read": "Zuletzt beendet",
           "rating": "Bewertung", "community_rating": "Leserbewertung (Obálky knih)",
           "id": "ID"},
    "es": {"title": "Título", "subtitle": "Subtítulo", "authors": "Autores", "series": "Serie",
           "series_position": "Volumen", "year": "Año", "audience": "Público",
           "genres": "Géneros", "subjects": "Temas",
           "formats": "Formatos", "isbn": "ISBN", "publisher": "Editorial",
           "language": "Idioma", "pages": "Páginas", "copies": "Ejemplares",
           "location": "Ubicación", "added": "Añadido", "read_by": "Leído por",
           "last_read": "Terminado por última vez", "rating": "Valoración",
           "community_rating": "Valoración de lectores (Obálky knih)", "id": "ID"},
}  # fmt: skip
CODES: dict[str, dict[str, str]] = {
    "sk": {"print_book": "Tlačená kniha", "ebook": "E-kniha", "audiobook": "Audiokniha",
           "magazine": "Časopis", "comic": "Komiks", "other_print": "Iná tlač",
           "children": "Deti", "youth": "Mládež", "adult": "Dospelí"},
    "en": {"print_book": "Printed book", "ebook": "E-book", "audiobook": "Audiobook",
           "magazine": "Magazine", "comic": "Comic", "other_print": "Other print",
           "children": "Children", "youth": "Young adults", "adult": "Adults"},
    "de": {"print_book": "Gedrucktes Buch", "ebook": "E-Book", "audiobook": "Hörbuch",
           "magazine": "Zeitschrift", "comic": "Comic", "other_print": "Andere Drucksache",
           "children": "Kinder", "youth": "Jugendliche", "adult": "Erwachsene"},
    "es": {"print_book": "Libro impreso", "ebook": "Libro electrónico",
           "audiobook": "Audiolibro", "magazine": "Revista", "comic": "Cómic",
           "other_print": "Otro impreso", "children": "Niños", "youth": "Juvenil",
           "adult": "Adultos"},
}  # fmt: skip

# a cell starting with one of these is a formula in spreadsheets (CSV injection)
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _safe(text: str) -> str:
    return "'" + text if text.startswith(_FORMULA) else text


def _number(value: float | None, decimal: str) -> str:
    if value is None:
        return ""
    text = str(int(value)) if float(value).is_integer() else str(value)
    return text.replace(".", decimal)


def _cell(row: svc.WorkRow, column: svc.Column, lang: Lang, decimal: str) -> str:
    c = row.card
    codes = CODES[lang]
    match column:
        case "title":
            return c.title
        case "subtitle":
            return c.subtitle or ""
        case "authors":
            return "; ".join(c.authors)
        case "series":
            return c.series_name or ""
        case "series_position":
            return _number(c.series_position, decimal)
        case "year":
            return _number(c.year, decimal)
        case "audience":
            return codes.get(c.audience, c.audience) if c.audience else ""
        case "genres":
            return "; ".join(genres.LABELS[lang].get(g, g) for g in row.genres)  # type: ignore[call-overload]
        case "subjects":
            return "; ".join(row.subjects)
        case "formats":
            return "; ".join(codes.get(f, f) for f in c.formats)
        case "isbn":
            return "; ".join(row.isbns)
        case "publisher":
            return "; ".join(row.publishers)
        case "language":
            return "; ".join(row.languages)
        case "pages":
            return _number(row.pages, decimal)
        case "copies":
            return str(c.item_count)
        case "location":
            return "; ".join(row.locations)
        case "added":
            return c.created_at.date().isoformat()
        case "read_by":
            return "; ".join(row.read_by)
        case "last_read":
            return row.last_read.isoformat() if row.last_read else ""
        case "rating":
            return _number(row.rating, decimal)
        case "community_rating":
            return _number(row.community_rating, decimal)
        case "id":
            return str(c.id)


@router.get(
    "/works.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def works_csv(
    library_id: uuid.UUID,
    ctx: CtxDep,
    query: WorkFilter,
    columns: list[svc.Column] = Query(default_factory=list),
    sort: Sort = "title",
    desc: bool = False,
    lang: Lang = "sk",
    delimiter: Literal["comma", "semicolon"] = "comma",
) -> Response:
    """The filtered works as CSV (UTF-8 with BOM, so spreadsheets read the accents).

    ``delimiter=semicolon`` also writes decimal commas, as spreadsheets in most
    European languages expect.
    """
    chosen = [c for c in svc.COLUMNS if c in columns] if columns else list(svc.DEFAULT_COLUMNS)
    sep, decimal = (";", ",") if delimiter == "semicolon" else (",", ".")
    rows = svc.work_rows(
        ctx, library_id, query.group, sort=sort, descending=desc, list_id=query.list_id
    )

    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer, delimiter=sep, lineterminator="\r\n")
    writer.writerow([HEADERS[lang][c] for c in chosen])
    for row in rows:
        writer.writerow([_safe(_cell(row, c, lang, decimal)) for c in chosen])
    stamp = date.today().isoformat()
    return Response(
        buffer.getvalue().encode(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="polica-{stamp}.csv"'},
    )


class PrintRow(BaseModel):
    card: WorkCard
    genres: list[str]
    subjects: list[str]
    isbns: list[str]
    publishers: list[str]
    languages: list[str]
    pages: int | None
    locations: list[str]
    read_by: list[str]
    last_read: date | None
    rating: float | None


class PrintPage(BaseModel):
    items: list[PrintRow]
    truncated: bool


@router.get("/works", response_model=PrintPage)
def works_print(
    library_id: uuid.UUID,
    ctx: CtxDep,
    query: WorkFilter,
    sort: Sort = "title",
    desc: bool = False,
) -> Any:
    """The filtered works with details for the print view (at most 5 000)."""
    rows = [
        PrintRow.model_validate(
            {**r.__dict__, "card": WorkCard.model_validate(r.card, from_attributes=True)}
        )
        for r in svc.work_rows(
            ctx,
            library_id,
            query.group,
            sort=sort,
            descending=desc,
            list_id=query.list_id,
            limit=PRINT_LIMIT + 1,
        )
    ]
    return PrintPage(items=rows[:PRINT_LIMIT], truncated=len(rows) > PRINT_LIMIT)
