"""Step 1: decide which emails belong together.

Subjects that "partly match" differ only in the date and in small typing differences:
    Interview Appointment for AI Engineer on 30th Jul, 2026
    Interview Appointment for AI Engineer on 31th Jul, 2026      <- "31th" typo, same group
    Interview Appointment for Sales & Marketing Trainee on 30th Jul ,2026   <- other group
So we cut the subject into  <prefix> for <POSITION> on <date>  and group by the POSITION part.
Plain string equality would fail on case, extra spaces, "Re:/Fwd:" and "&" vs "and";
a fuzzy match (difflib, standard library) catches small typos like "Enginer".
"""
import re
from difflib import SequenceMatcher

from .models import Email, Group

SUBJECT_RE = re.compile(
    r"interview\s+appointment\s+for\s+(?P<position>.+?)\s+on\s+(?P<date>.+)$",
    re.IGNORECASE,
)
REPLY_PREFIX = re.compile(r"^\s*((re|fw|fwd|ตอบกลับ|ส่งต่อ)\s*:\s*)+", re.IGNORECASE)
FUZZY_MIN = 0.88  # measured (scripts/bench.py): typo "AI Enginer" 0.95 joins; "Data Engineer" 0.83,
                  # "Senior AI Engineer" 0.76, "AI Engineer Trainee" 0.73 stay apart


def normalise_position(text: str) -> str:
    t = text.casefold().replace("&", " and ")
    t = re.sub(r"[^\w\s]", " ", t)       # drop punctuation
    return re.sub(r"\s+", " ", t).strip()


def parse_subject(subject: str) -> tuple[str, str] | None:
    """-> (position as written, date text) or None if this is not an interview email."""
    s = REPLY_PREFIX.sub("", subject).strip()
    m = SUBJECT_RE.search(s)
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group("position")).strip(), m.group("date").strip()


def group_emails(emails: list[Email]) -> tuple[list[Group], list[Email]]:
    """-> (groups, skipped emails that are not interview appointments)."""
    groups: list[Group] = []
    skipped: list[Email] = []
    for e in emails:
        parsed = parse_subject(e.subject)
        if not parsed:
            skipped.append(e)
            continue
        position, _ = parsed
        key = normalise_position(position)
        target = next((g for g in groups if g.key == key), None)
        if target is None:  # no exact key: try a fuzzy match against existing groups
            best = max(groups, key=lambda g: SequenceMatcher(None, g.key, key).ratio(), default=None)
            if best and SequenceMatcher(None, best.key, key).ratio() >= FUZZY_MIN:
                target = best
        if target is None:
            target = Group(position=position, key=key)
            groups.append(target)
        target.emails.append(e)
    return groups, skipped
