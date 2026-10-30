"""Outgoing e-mail. Backend chosen by XENMETA_MAIL_BACKEND:
console (local: logged), smtp, memory (tests: kept in `outbox`), disabled."""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger(__name__)


@dataclass
class Mail:
    to: str
    subject: str
    body: str


outbox: list[Mail] = []


class MailDisabled(RuntimeError):
    pass


def send(to: str, subject: str, body: str) -> None:
    s = get_settings()
    mail = Mail(to, subject, body)
    if s.mail_backend == "disabled":
        raise MailDisabled("E-mail is disabled")
    if s.mail_backend == "memory":
        outbox.append(mail)
    elif s.mail_backend == "console":
        log.warning("[mail → %s] %s\n%s", to, subject, body)  # local dev only (blocked in production)
    else:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.mail_from, to, subject
        msg.set_content(body)
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
            if s.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
            smtp.send_message(msg)


def send_safely(to: str, subject: str, body: str) -> None:
    """For background tasks: never raise (the request already answered)."""
    try:
        send(to, subject, body)
    except Exception:  # noqa: BLE001
        log.exception("failed to send mail to %s", to)
