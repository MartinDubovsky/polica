"""Texts of the emails Polica sends, in the recipient's language (sk, en, de, es)."""

from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from polica.models import User
    from polica.services.notifications import Notice

T: dict[str, dict[str, str]] = {
    "digest_subject": {
        "sk": "Polica: čo potrebuje tvoju pozornosť",
        "en": "Polica: what needs your attention",
        "de": "Polica: was deine Aufmerksamkeit braucht",
        "es": "Polica: lo que necesita tu atención",
    },
    "hello": {
        "sk": "Ahoj {name},",
        "en": "Hi {name},",
        "de": "Hallo {name},",
        "es": "Hola, {name}:",
    },
    "intro": {
        "sk": "v Polica je niečo nové:",
        "en": "there is something new in Polica:",
        "de": "in Polica gibt es Neues:",
        "es": "hay novedades en Polica:",
    },
    "loans": {
        "sk": "Výpožičky",
        "en": "Loans",
        "de": "Ausleihen",
        "es": "Préstamos",
    },
    "loan_out_due": {
        "sk": "{title} – požičané: {person}, vrátiť do {date}",
        "en": "{title} – lent to {person}, due {date}",
        "de": "{title} – verliehen an {person}, fällig am {date}",
        "es": "{title} – prestado a {person}, vence el {date}",
    },
    "loan_in_due": {
        "sk": "{title} – požičané od: {person}, vrátiť do {date}",
        "en": "{title} – borrowed from {person}, return by {date}",
        "de": "{title} – geliehen von {person}, zurück bis {date}",
        "es": "{title} – prestado por {person}, devolver antes del {date}",
    },
    "loan_out_overdue": {
        "sk": "{title} – požičané: {person}, po termíne od {date}",
        "en": "{title} – lent to {person}, overdue since {date}",
        "de": "{title} – verliehen an {person}, überfällig seit {date}",
        "es": "{title} – prestado a {person}, vencido desde el {date}",
    },
    "loan_in_overdue": {
        "sk": "{title} – požičané od: {person}, po termíne od {date}",
        "en": "{title} – borrowed from {person}, overdue since {date}",
        "de": "{title} – geliehen von {person}, überfällig seit {date}",
        "es": "{title} – prestado por {person}, vencido desde el {date}",
    },
    "proposals": {
        "sk": "Návrhy na schválenie",
        "en": "Proposals to review",
        "de": "Vorschläge zum Prüfen",
        "es": "Propuestas por revisar",
    },
    "proposal": {
        "sk": "{title} – zmien: {count}",
        "en": "{title} – changes: {count}",
        "de": "{title} – Änderungen: {count}",
        "es": "{title} – cambios: {count}",
    },
    "server": {
        "sk": "Server",
        "en": "Server",
        "de": "Server",
        "es": "Servidor",
    },
    "backup_failed": {
        "sk": "Automatická záloha zlyhala: {detail}",
        "en": "The automatic backup failed: {detail}",
        "de": "Die automatische Sicherung ist fehlgeschlagen: {detail}",
        "es": "La copia de seguridad automática falló: {detail}",
    },
    "backup_unavailable": {
        "sk": "Adresár so zálohami {detail} nie je dostupný.",
        "en": "The backup directory {detail} is not available.",
        "de": "Das Sicherungsverzeichnis {detail} ist nicht erreichbar.",
        "es": "El directorio de copias {detail} no está disponible.",
    },
    "footer": {
        "sk": "E-maily s upozorneniami vypneš v Polica v nastaveniach účtu.",
        "en": "You can turn these emails off in Polica, in your account settings.",
        "de": "Diese E-Mails kannst du in Polica in den Kontoeinstellungen abschalten.",
        "es": "Puedes desactivar estos correos en Polica, en los ajustes de tu cuenta.",
    },
    "test_subject": {
        "sk": "Polica: skúšobný e-mail",
        "en": "Polica: test email",
        "de": "Polica: Test-E-Mail",
        "es": "Polica: correo de prueba",
    },
    "test_body": {
        "sk": "Odosielanie e-mailov z Polica funguje.",
        "en": "Sending email from Polica works.",
        "de": "Der E-Mail-Versand aus Polica funktioniert.",
        "es": "El envío de correo desde Polica funciona.",
    },
    "invite_subject": {
        "sk": "{name} ťa pozýva do knižnice {library}",
        "en": "{name} invites you to the library {library}",
        "de": "{name} lädt dich in die Bibliothek {library} ein",
        "es": "{name} te invita a la biblioteca {library}",
    },
    "invite_body": {
        "sk": "{name} ťa pozýva do domácej knižnice {library} v aplikácii Polica.\n\n"
        "Pozvánku prijmeš tu (platí do {date}):\n{url}",
        "en": "{name} invites you to the home library {library} in Polica.\n\n"
        "Accept the invitation here (valid until {date}):\n{url}",
        "de": "{name} lädt dich in die Hausbibliothek {library} in Polica ein.\n\n"
        "Hier nimmst du die Einladung an (gültig bis {date}):\n{url}",
        "es": "{name} te invita a la biblioteca de casa {library} en Polica.\n\n"
        "Acepta la invitación aquí (válida hasta el {date}):\n{url}",
    },
    "invite_ignore": {
        "sk": "Ak ju nečakáš, tento e-mail ignoruj.",
        "en": "If you did not expect it, ignore this email.",
        "de": "Wenn du sie nicht erwartest, ignoriere diese E-Mail.",
        "es": "Si no la esperabas, ignora este correo.",
    },
}

_MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def text(key: str, locale: str, **values: object) -> str:
    variants = T[key]
    return variants.get(locale, variants["en"]).format(**values)


def day(d: date, locale: str) -> str:
    if locale == "en":
        return f"{d.day} {_MONTHS_EN[d.month - 1]} {d.year}"
    if locale == "de":
        return f"{d.day}.{d.month}.{d.year}"
    if locale == "es":
        return f"{d.day}/{d.month}/{d.year}"
    return f"{d.day}. {d.month}. {d.year}"


def _loan(n: "Notice", locale: str) -> str:
    direction = "in" if n.direction == "in" else "out"
    key = f"loan_{direction}_{'overdue' if n.kind == 'loan_overdue' else 'due'}"
    return text(
        key,
        locale,
        title=n.title or "",
        person=n.person or "?",
        date=day(n.due_on, locale) if n.due_on else "",
    )


def digest(user: "User", notices: list["Notice"], base_url: str) -> tuple[str, str]:
    """Subject and plain text of one digest email."""
    loc = user.locale
    lines = [text("hello", loc, name=user.display_name), "", text("intro", loc)]

    server = [n for n in notices if n.kind in ("backup_failed", "backup_unavailable")]
    if server:
        lines += ["", text("server", loc)]
        for n in server:
            lines.append(f"- {text(n.kind, loc, detail=n.detail or '')}")
        lines.append(f"  {base_url}{server[0].path}")

    libraries: dict[object, list[Notice]] = {}
    for n in notices:
        if n.library_id is not None:
            libraries.setdefault(n.library_id, []).append(n)
    for items in libraries.values():
        lines += ["", f"== {items[0].library_name} =="]
        loans = [n for n in items if n.kind in ("loan_due", "loan_overdue")]
        proposals = [n for n in items if n.kind == "proposals"]
        if loans:
            lines += ["", text("loans", loc)]
            for n in loans:
                lines += [f"- {_loan(n, loc)}", f"  {base_url}{n.path}"]
        if proposals:
            lines += ["", text("proposals", loc)]
            for n in proposals:
                lines += [
                    f"- {text('proposal', loc, title=n.title or '', count=n.count)}",
                    f"  {base_url}{n.path}",
                ]
    lines += ["", "--", text("footer", loc), f"{base_url}/settings"]
    return text("digest_subject", loc), "\n".join(lines) + "\n"


def invite(locale: str, inviter: str, library: str, url: str, until: date) -> tuple[str, str]:
    subject = text("invite_subject", locale, name=inviter, library=library)
    body = text(
        "invite_body", locale, name=inviter, library=library, url=url, date=day(until, locale)
    )
    return subject, f"{body}\n\n{text('invite_ignore', locale)}\n"


def test(locale: str, base_url: str) -> tuple[str, str]:
    return text("test_subject", locale), f"{text('test_body', locale)}\n\n{base_url}\n"
