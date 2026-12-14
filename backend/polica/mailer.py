"""Outgoing email through the SMTP server from the configuration (optional).

The SMTP settings come only from the environment (the password from a Docker
secret file), never from the database, so the password is never stored by
Polica or returned by the API. Port 465 uses implicit TLS; other ports use
STARTTLS unless ``POLICA_SMTP_STARTTLS=false``.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from polica.config import Settings

log = logging.getLogger(__name__)


class MailError(Exception):
    """The message could not be handed to the SMTP server."""


def configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and settings.smtp_from)


def _one_line(value: str) -> str:
    return " ".join(value.split())


def build(settings: Settings, to: str, subject: str, text: str) -> EmailMessage:
    sender = settings.smtp_from or ""
    domain = parseaddr(sender)[1].rpartition("@")[2] or None
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = _one_line(to)
    msg["Subject"] = _one_line(subject)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=domain)
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(text)
    return msg


def send(settings: Settings, to: str, subject: str, text: str) -> None:
    """Send one plain-text message. Raises :class:`MailError` on any failure."""
    if not configured(settings):
        raise MailError("email is not configured")
    msg = build(settings, to, subject, text)
    host = settings.smtp_host or ""
    timeout = settings.http_timeout_seconds * 2
    context = ssl.create_default_context()
    try:
        smtp: smtplib.SMTP
        if settings.smtp_port == 465:
            smtp = smtplib.SMTP_SSL(host, settings.smtp_port, timeout=timeout, context=context)
        else:
            smtp = smtplib.SMTP(host, settings.smtp_port, timeout=timeout)
        with smtp:
            if settings.smtp_port != 465 and settings.smtp_starttls:
                smtp.starttls(context=context)
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password or "")
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError, ValueError) as e:
        # the message of an SMTP error never contains the password
        detail = str(e) or type(e).__name__
        log.warning("email not sent", extra={"error": detail})
        raise MailError(detail) from e
    log.info("email sent", extra={"subject": msg["Subject"]})
