"""The fixed list of genres and the way names from catalogues map onto it.

A work has any number of genres from this list (stored by code, shown in the
user's language) and, next to them, free-text topics (``subjects``). Catalogues
and ebook files only know free text, mostly English and rather noisy ("Fiction,
mystery & detective, general"); ``sort_out`` turns what it recognizes into genres
and leaves the rest as topics.
"""

import re
from collections import Counter
from collections.abc import Iterable
from typing import Literal

from polica.text import fold

Genre = Literal[
    # fiction and other literature
    "fiction",
    "classics",
    "crime",
    "thriller",
    "fantasy",
    "scifi",
    "horror",
    "romance",
    "historical",
    "adventure",
    "humor",
    "short_stories",
    "poetry",
    "drama",
    "comics",
    "fairy_tales",
    "children",
    "young_adult",
    # non-fiction
    "biography",
    "true_crime",
    "history",
    "politics",
    "philosophy",
    "religion",
    "psychology",
    "self_help",
    "parenting",
    "health",
    "science",
    "nature",
    "technology",
    "business",
    "law",
    "art",
    "music_film",
    "cooking",
    "home_garden",
    "travel",
    "sport",
    "education",
    "languages",
    "reference",
    "essays",
]
CODES: tuple[Genre, ...] = Genre.__args__  # type: ignore[attr-defined]
LITERATURE: frozenset[Genre] = frozenset(CODES[: CODES.index("biography")])
MAX_FROM_CATALOGUE = 4

# The same names as `genre_*` in frontend/messages (a test compares them): used by
# the exports, the search and to recognize a genre written in any of the languages.
LABELS: dict[str, dict[Genre, str]] = {
    "sk": {
        "fiction": "Beletria",
        "classics": "Klasika",
        "crime": "Krimi a detektívky",
        "thriller": "Trilery",
        "fantasy": "Fantasy",
        "scifi": "Sci-fi",
        "horror": "Horory",
        "romance": "Romantika",
        "historical": "Historické romány",
        "adventure": "Dobrodružné",
        "humor": "Humor",
        "short_stories": "Poviedky",
        "poetry": "Poézia",
        "drama": "Divadelné hry",
        "comics": "Komiksy",
        "fairy_tales": "Rozprávky a povesti",
        "children": "Pre deti",
        "young_adult": "Pre mládež",
        "biography": "Životopisy a spomienky",
        "true_crime": "Skutočné zločiny",
        "history": "História",
        "politics": "Politika a spoločnosť",
        "philosophy": "Filozofia",
        "religion": "Náboženstvo a duchovno",
        "psychology": "Psychológia",
        "self_help": "Osobný rozvoj",
        "parenting": "Rodina a výchova",
        "health": "Zdravie",
        "science": "Veda",
        "nature": "Príroda a zvieratá",
        "technology": "Technika a počítače",
        "business": "Ekonomika a podnikanie",
        "law": "Právo",
        "art": "Umenie a architektúra",
        "music_film": "Hudba, film a divadlo",
        "cooking": "Varenie",
        "home_garden": "Dom, záhrada a hobby",
        "travel": "Cestovanie a mapy",
        "sport": "Šport",
        "education": "Učebnice",
        "languages": "Jazyky",
        "reference": "Encyklopédie a slovníky",
        "essays": "Eseje a publicistika",
    },
    "en": {
        "fiction": "General fiction",
        "classics": "Classics",
        "crime": "Crime & mystery",
        "thriller": "Thrillers",
        "fantasy": "Fantasy",
        "scifi": "Science fiction",
        "horror": "Horror",
        "romance": "Romance",
        "historical": "Historical fiction",
        "adventure": "Adventure",
        "humor": "Humour",
        "short_stories": "Short stories",
        "poetry": "Poetry",
        "drama": "Plays",
        "comics": "Comics",
        "fairy_tales": "Fairy tales & legends",
        "children": "Children's books",
        "young_adult": "Young adult",
        "biography": "Biography & memoir",
        "true_crime": "True crime",
        "history": "History",
        "politics": "Politics & society",
        "philosophy": "Philosophy",
        "religion": "Religion & spirituality",
        "psychology": "Psychology",
        "self_help": "Self-help",
        "parenting": "Family & parenting",
        "health": "Health",
        "science": "Science",
        "nature": "Nature & animals",
        "technology": "Technology & computing",
        "business": "Business & economics",
        "law": "Law",
        "art": "Art & architecture",
        "music_film": "Music, film & theatre",
        "cooking": "Cooking",
        "home_garden": "Home, garden & crafts",
        "travel": "Travel & maps",
        "sport": "Sport",
        "education": "Textbooks",
        "languages": "Language learning",
        "reference": "Encyclopedias & dictionaries",
        "essays": "Essays & journalism",
    },
    "de": {
        "fiction": "Belletristik",
        "classics": "Klassiker",
        "crime": "Krimis",
        "thriller": "Thriller",
        "fantasy": "Fantasy",
        "scifi": "Science-Fiction",
        "horror": "Horror",
        "romance": "Liebesromane",
        "historical": "Historische Romane",
        "adventure": "Abenteuer",
        "humor": "Humor",
        "short_stories": "Erzählungen",
        "poetry": "Lyrik",
        "drama": "Theaterstücke",
        "comics": "Comics",
        "fairy_tales": "Märchen und Sagen",
        "children": "Kinderbücher",
        "young_adult": "Jugendbücher",
        "biography": "Biografien und Erinnerungen",
        "true_crime": "True Crime",
        "history": "Geschichte",
        "politics": "Politik und Gesellschaft",
        "philosophy": "Philosophie",
        "religion": "Religion und Spiritualität",
        "psychology": "Psychologie",
        "self_help": "Persönliche Entwicklung",
        "parenting": "Familie und Erziehung",
        "health": "Gesundheit",
        "science": "Wissenschaft",
        "nature": "Natur und Tiere",
        "technology": "Technik und Computer",
        "business": "Wirtschaft",
        "law": "Recht",
        "art": "Kunst und Architektur",
        "music_film": "Musik, Film und Theater",
        "cooking": "Kochen",
        "home_garden": "Haus, Garten und Hobby",
        "travel": "Reisen und Karten",
        "sport": "Sport",
        "education": "Lehrbücher",
        "languages": "Sprachen lernen",
        "reference": "Lexika und Wörterbücher",
        "essays": "Essays und Reportagen",
    },
    "es": {
        "fiction": "Narrativa",
        "classics": "Clásicos",
        "crime": "Novela policíaca y misterio",
        "thriller": "Thrillers",
        "fantasy": "Fantasía",
        "scifi": "Ciencia ficción",
        "horror": "Terror",
        "romance": "Novela romántica",
        "historical": "Novela histórica",
        "adventure": "Aventuras",
        "humor": "Humor",
        "short_stories": "Cuentos y relatos",
        "poetry": "Poesía",
        "drama": "Obras de teatro",
        "comics": "Cómics",
        "fairy_tales": "Cuentos de hadas y leyendas",
        "children": "Libros infantiles",
        "young_adult": "Juvenil",
        "biography": "Biografías y memorias",
        "true_crime": "Crímenes reales",
        "history": "Historia",
        "politics": "Política y sociedad",
        "philosophy": "Filosofía",
        "religion": "Religión y espiritualidad",
        "psychology": "Psicología",
        "self_help": "Desarrollo personal",
        "parenting": "Familia y crianza",
        "health": "Salud",
        "science": "Ciencia",
        "nature": "Naturaleza y animales",
        "technology": "Tecnología e informática",
        "business": "Economía y empresa",
        "law": "Derecho",
        "art": "Arte y arquitectura",
        "music_film": "Música, cine y teatro",
        "cooking": "Cocina",
        "home_garden": "Casa, jardín y manualidades",
        "travel": "Viajes y mapas",
        "sport": "Deporte",
        "education": "Libros de texto",
        "languages": "Aprender idiomas",
        "reference": "Enciclopedias y diccionarios",
        "essays": "Ensayos y periodismo",
    },
}

# Tried in this order on folded text (lower case, no accents). What a rule matches
# is taken out, so "science fiction" is neither "science" nor "fiction" any more.
_RULES: tuple[tuple[Genre, str], ...] = (
    ("true_crime", r"true crime( stories)?|skutocne zlociny|crimenes reales"),
    ("scifi", r"science[ -]fiction|sci[ -]?fi|scifi|ciencia ficcion|dystopi\w*|space opera"),
    ("fairy_tales", r"fairy ?tales?|folk ?tales|folklore|legends|mytholog\w+|myths?|fables?"
                    r"|rozpravk\w*|pohadk\w*|povesti|marchen|sagen|cuentos de hadas|leyendas"),
    ("comics", r"comics?( books?| strips?)?( & graphic novels| and graphic novels)?"
               r"|graphic novels?|manga|komiks\w*|comicromane?"),
    ("young_adult", r"young adult( fiction| nonfiction| literature)?|teenage fiction"
                    r"|pre mladez|pro mladez|jugend(buch|bucher|literatur|roman\w*)"
                    r"|(literatura )?juvenil"),
    ("children", r"juvenile (fiction|nonfiction|literature|works)"
                 r"|children'?s? (fiction|literature|books?|stories|poetry)|picture books?"
                 r"|board books?"
                 r"|pre deti|pro deti|detske knihy|detska literatura|kinder(buch|bucher|literatur)"
                 r"|(literatura |libros )infantil(es)?"),
    ("historical", r"historical (fiction|novels?|romances?)|fiction,? historical"
                   r"|historicke? roman\w*"
                   r"|historicka beletria|historische romane?|novelas? historicas?"),
    ("short_stories", r"short stories|fiction,? short stories|poviedk\w*|povidk\w*"
                      r"|erzahlung(en)?|kurzgeschichten|cuentos( y relatos)?|relatos"),
    ("crime", r"detective and mystery( stories| fiction)?|mystery (&|and) detective( stories)?"
              r"|(crime|detective|mystery|police)( fiction| stories| novels)?|myster(y|ies)|murder"
              r"|private investigators|krimi\w*|detektiv\w*|novelas? (policiacas?|negras?)"
              r"|policiacas?"),
    ("thriller", r"thrillers?( fiction)?|suspense( fiction)?|espionage|spy stories|triler\w*"
             r"|spionage\w*"),
    ("fantasy", r"fantasy( fiction)?|fantas(ia|tika)|fantasticka literatura|magic, fiction"),
    ("horror", r"horror( tales| fiction| stories)?|ghost stories|horory?|novelas? de terror"
           r"|terror, fiction"),
    ("romance", r"romance( fiction)?|love stories|liebesromane?|romantik\w*|romanticke romany"
                r"|novelas? romanticas?|zenske romany"),
    ("adventure", r"action (&|and) adventure|adventure( stories| fiction)?( and adventurers)?"
                  r"|sea stories"
                  r"|dobrodruz\w*|abenteuer\w*|aventuras?|western stories|westerns?"),
    ("humor", r"humou?r(ous)?( stories| fiction)?|satire|humoristick\w*|komedia"),
    ("poetry", r"poetry|poems|poezia|poezie|basne|lyrik|gedichte|poesia"),
    ("drama", r"drama|plays|divadelne hry|divadelni hry|theaterstucke|obras de teatro"),
    ("classics", r"classic(s| literature| fiction)|klasika|svetova klasika|klassiker|clasicos"),
    ("biography", r"(auto)?biograph(y|ies|ical)( (&|and) autobiograph(y|ies))?|memoirs?|diaries"
                  r"|zivotopis\w*|spomienky|pamati|pameti|vzpominky|(auto)?biogra(f|ph)i\w*"
                  r"|erinnerungen|memorias"),
    ("self_help", r"self[ -](help|improvement|actualization)( techniques)?|personal growth"
                  r"|osobny rozvoj"
                  r"|osobni rozvoj|desarrollo personal|autoayuda|personliche entwicklung"),
    ("cooking", r"cook(ing|ery|books?)|recipes|food|kuchark\w*|varenie|vareni|kochen|kochbuch\w*"
                r"|cocina|gastronom\w+"),
    ("parenting", r"famil(y|ies) (&|and) relationships|parenting|child rearing|vychova( deti)?"
                  r"|rodicovstvo|rodicovstvi|erziehung|crianza"),
    ("health", r"health( (&|and) fitness)?|medic(al|ine)|fitness|zdravie|zdravi|medicina|lekarstvo"
               r"|gesundheit|salud|nutrition"),
    ("psychology", r"psycholog\w*|psychiatr\w*|psicologia"),
    ("philosophy", r"philosoph(y|ie)|filozofia|filozofie|filosofie|filosofia|ethics"),
    ("religion", r"religio(n|us)( life)?|christian(ity| life)|bibles?|body, mind (&|and) spirit"
                 r"|theology"
                 r"|spiritual(ity|itat| life)|nabozenstvo|nabozenstvi|duchovn\w*|religion\w*"
                 r"|espiritualidad"
                 r"|buddhism|islam|judaism"),
    ("languages", r"foreign language study|language arts (&|and) disciplines|language and languages"
                  r"|(english|german|french|spanish|slovak|czech|italian|russian) language"
                  r"|jazykove ucebnice|cudzie jazyky|cizi jazyky|idiomas|fremdsprachen"),
    ("reference", r"reference( works)?|dictionar(y|ies)"
                  r"|encyclop(a?edia|a?edias)( and dictionaries)?"
                  r"|encyklopedi\w*|slovnik\w*|enzyklopadien?|worterbuch\w*|lexika|lexikon"
                  r"|enciclopedias?|diccionarios?"),
    ("education", r"education|study aids|textbooks?|ucebnic\w*|lehrbuch\w*|schulbuch\w*"
                  r"|libros de texto"),
    ("music_film", r"music(ians)?|performing arts|motion pictures|film|theater|theatre|cinema|hudba"
                   r"|divadlo|musik|musica|cine|teatro"),
    ("art", r"arts?( history)?|architecture|photography|design|painting|umenie|umeni|architektura"
            r"|fotografia|fotografie|kunst|architektur|arte|arquitectura"),
    ("home_garden", r"crafts (&|and) hobbies|house (&|and) home|garden(s|ing)?|handicraft|hobby"
                    r"|games (&|and) activities|antiques (&|and) collectibles|zahrad\w*|rucne prace"
                    r"|rucni prace|garten\w*|jardineria|manualidades|knitting"),
    ("travel", r"travel|guidebooks|voyages|maps|atlas(es)?|cestovanie|cestovani|cestopis\w*"
               r"|sprievodc\w*"
               r"|pruvodc\w*|reisen|reisefuhrer|viajes"),
    ("sport", r"sports?( (&|and) recreation)?|football|soccer|mountaineering|deportes?"),
    ("technology", r"technology( (&|and) engineering)?|computers?( science)?|programming"
                   r"|engineering"
                   r"|transportation|pocitac\w*|technika|informatika|technik|informatik|tecnologia"
                   r"|informatica"),
    ("business", r"business( (&|and) economics)?|economics|finance|management|marketing"
                 r"|ekonomi(a|ka|e)"
                 r"|podnikanie|podnikani|wirtschaft|economia|empresa"),
    ("law", r"(?<!-)law( and legislation)?|pravo|recht|derecho"),
    ("nature", r"nature|natural history|animals|pets|gardens|birds|ecology|plants|priroda"
               r"|priroda a zvierata|zvierata"
               r"|zvirata|natur|tiere|naturaleza|animales"),
    ("politics", r"political science|politics( and government| and literature)?|social sciences?"
                 r"|sociology|current affairs|politika|sociologia|politik|gesellschaft|politica"
                 r"|sociedad"),
    ("science", r"science|mathematics|physics|biology|chemistry|astronomy|veda|vedy|prirodne vedy"
                r"|popularno[ -]naucna|matematika|fyzika|chemia|biologia|naturwissenschaft\w*"
                r"|wissenschaft|ciencias?"),
    ("history", r"history|world war,?[ \d,-]*|historia|dejiny|dejepis|historie|geschichte"),
    ("essays", r"literary collections|literary criticism|essays?|journalism|reportage|eseje|esej"
               r"|publicistika|reportaz\w*|ensayos?|periodismo"),
    ("fiction", r"fiction( in english)?|novels?|beletria|beletrie|roman|romany|belletristik|romane"
                r"|narrativa|ficcion|novelas?"),
)  # fmt: skip
_COMPILED = [(code, re.compile(rf"(?<!\w)(?:{pattern})(?!\w)")) for code, pattern in _RULES]
_BY_LABEL: dict[str, Genre] = {
    fold(label): code for labels in LABELS.values() for code, label in labels.items()
}
_FILLER = re.compile(
    r"\b(general|generally|and|a|y|und|the|of|etc|other|books?|literature)\b|[\W_]"
)
_NOISE = {
    "general",
    "large type books",
    "accessible book",
    "protected daisy",
    "open library staff picks",
}


def _match(name: str) -> tuple[list[Genre], bool]:
    """Genres named by one catalogue entry, and whether they say all there is in it."""
    text = fold(name)
    if (code := _BY_LABEL.get(text)) is not None:
        return [code], True
    found: list[Genre] = []
    for genre, pattern in _COMPILED:
        text, n = pattern.subn(" ", text)
        if n:
            found.append(genre)
    return found, not _FILLER.sub("", text)


def sort_out(names: Iterable[str]) -> tuple[list[Genre], list[str]]:
    """Split free-text subjects into genres of the list and the remaining topics.

    The most often named genres come first, at most ``MAX_FROM_CATALOGUE``.
    """
    counts: Counter[Genre] = Counter()
    topics: list[str] = []
    for name in names:
        found, complete = _match(name)
        counts.update(found)
        if not (found and complete) and fold(name) not in _NOISE:
            topics.append(name)
    genres = [g for g, _ in counts.most_common()]
    if LITERATURE & set(genres):
        # a novel "about history" is not a history book
        genres = [g for g in genres if g in LITERATURE]
        if len(genres) > 1 and "fiction" in genres:
            genres.remove("fiction")  # it says nothing next to a real genre
    return genres[:MAX_FROM_CATALOGUE], topics


def find(name: str) -> Genre | None:
    """The genre with this code or name (in any language)."""
    key = fold(name)
    return next((c for c in CODES if c == key), None) or _BY_LABEL.get(key)


def search_text(codes: Iterable[str]) -> str:
    """Names of the genres in all languages, for the full-text index."""
    names = {labels[c]: None for c in CODES if c in set(codes) for labels in LABELS.values()}
    return " ".join(names)
