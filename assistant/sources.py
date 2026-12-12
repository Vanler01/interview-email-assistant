"""Where emails come from.

- demo:  a folder of .eml files (samples/)            -> no account needed, used by tests
- imap:  a real mailbox (Gmail with an App Password)  -> credentials only from environment variables
"""
import email
import imaplib
import os
from email import policy
from email.utils import parsedate_to_datetime
from pathlib import Path

from .models import Email


def parse_message(raw: bytes, fallback_id: str = "") -> Email:
    msg = email.message_from_bytes(raw, policy=policy.default)
    text = html = ""
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        if part.get_content_disposition() == "attachment":
            continue
        if ctype == "text/plain" and not text:
            text = part.get_content()
        elif ctype == "text/html" and not html:
            html = part.get_content()
    try:
        received = parsedate_to_datetime(msg["Date"]) if msg["Date"] else None
    except (TypeError, ValueError):
        received = None
    return Email(
        message_id=str(msg["Message-ID"] or fallback_id),
        subject=str(msg["Subject"] or ""),
        sender=str(msg["From"] or ""),
        received=received,
        text=text,
        html=html,
    )


def from_folder(folder: Path | str) -> list[Email]:
    return [parse_message(p.read_bytes(), p.name) for p in sorted(Path(folder).glob("*.eml"))]


def from_imap(search: str = '(SUBJECT "Interview Appointment")', limit: int = 200) -> list[Email]:
    """Read matching emails from IMAP. Needs IMAP_HOST, IMAP_USER, IMAP_PASSWORD in the environment.
    Gmail: IMAP_HOST=imap.gmail.com and an App Password (not the account password)."""
    host, user, pw = (os.environ.get(k) for k in ("IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"))
    if not (host and user and pw):
        raise RuntimeError("IMAP_HOST / IMAP_USER / IMAP_PASSWORD are not set (see .env.example)")
    out = []
    with imaplib.IMAP4_SSL(host) as box:
        box.login(user, pw)
        box.select("INBOX", readonly=True)  # read-only: never marks mail as read or deletes it
        _, data = box.search(None, search)
        for num in data[0].split()[-limit:]:
            _, parts = box.fetch(num, "(RFC822)")
            out.append(parse_message(parts[0][1], f"imap-{num.decode()}"))
    return out
