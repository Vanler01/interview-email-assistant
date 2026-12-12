"""Step 2: pull (candidate, position, date-time) rows out of each email body.

Order = cheapest and most reliable first:
  1. HTML <table>          (most HR emails)         -> code, no AI
  2. plain-text table      (| pipes | or tabs)      -> code, no AI
  3. LLM fallback          (free-form sentences)    -> Gemini, JSON schema, then validated
The LLM is only asked when code finds nothing, and its answer is rejected unless every
name appears in the email text and every date parses. That blocks invented rows.
"""
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from typing import Callable

from .models import Appointment, Email

# ---------- dates ----------
DATE_FORMATS = ["%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%b %d %Y", "%B %d %Y"]
TIME_FORMATS = ["%H:%M", "%H.%M", "%I:%M %p", "%I %p", "%I:%M%p", "%I%p"]


def clean_date(text: str) -> str:
    t = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", text, flags=re.I)  # 31th -> 31 (typos kept harmless)
    t = t.replace(",", " ")
    return re.sub(r"\s+", " ", t).strip()


def parse_date(text: str):
    t = clean_date(text)
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(t, f).date()
        except ValueError:
            pass
    return None


def parse_time(text: str):
    t = re.split(r"\s*[-–~]\s*|\s+to\s+", text.strip())[0].strip().upper().replace(".", ":", 1)  # "10:00-10:30" -> start
    for f in TIME_FORMATS:
        try:
            return datetime.strptime(t, f).time()
        except ValueError:
            pass
    return None


def parse_datetime(date_text: str | None, time_text: str | None, fallback_date=None) -> datetime | None:
    """Date and time may come in one cell ('30 Jul 2026 10:00') or two cells."""
    if date_text and not time_text:
        m = re.search(r"(\d{1,2}[:.]\d{2}\s*(?:[AaPp][Mm])?|\d{1,2}\s*[AaPp][Mm])\s*$", date_text.strip())
        if m:
            time_text, date_text = m.group(1), date_text[: m.start()]
    d = parse_date(date_text) if date_text and date_text.strip() else fallback_date
    t = parse_time(time_text) if time_text else None
    if d is None or t is None:
        return None
    return datetime.combine(d, t)


# ---------- tables ----------
COLS = {
    "candidate": ("name", "candidate", "applicant", "ชื่อ", "ผู้สมัคร"),
    "position": ("position", "role", "job", "ตำแหน่ง"),
    "date": ("date", "day", "วันที่", "วัน"),
    "time": ("time", "เวลา"),
}


def column_map(header: list[str]) -> dict[str, int]:
    out = {}
    for i, h in enumerate(header):
        h = h.casefold()
        for field, words in COLS.items():
            if field not in out and any(w in h for w in words):
                # "Date/Time" header counts as date (time is split out by parse_datetime)
                out[field] = i
                break
    return out


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if any(self._row):
                self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def html_tables(html: str) -> list[list[list[str]]]:
    p = _TableParser()
    p.feed(html)
    return [t for t in p.tables if len(t) >= 2]


def text_tables(text: str) -> list[list[list[str]]]:
    """Pipe or tab separated blocks of >= 2 lines."""
    tables, cur = [], []
    for line in text.splitlines() + [""]:
        if "|" in line or "\t" in line:
            cells = [c.strip() for c in re.split(r"\||\t", line.strip().strip("|"))]
            if not all(re.fullmatch(r"[-:\s]*", c) for c in cells):  # skip |---|---| rulers
                cur.append(cells)
        else:
            if len(cur) >= 2:
                tables.append(cur)
            cur = []
    return tables


def rows_from_tables(tables, position: str, fallback_date, source: str) -> tuple[list[Appointment], list[str]]:
    found, problems = [], []
    for table in tables:
        cols = column_map(table[0])
        if "candidate" not in cols or ("date" not in cols and "time" not in cols):
            continue  # not an interview table
        for row in table[1:]:
            get = lambda f: row[cols[f]] if f in cols and cols[f] < len(row) else None
            name = (get("candidate") or "").strip()
            if not name:
                continue
            start = parse_datetime(get("date"), get("time"), fallback_date)
            if start is None:
                problems.append(f"{name}: อ่านวัน/เวลาไม่ได้ ({' '.join(x for x in (get('date'), get('time')) if x)})")
                continue
            found.append(Appointment(name, (get("position") or position).strip(), start, source))
    return found, problems


# ---------- LLM fallback ----------
LLM_SCHEMA = {
    "type": "ARRAY",
    "items": {
        "type": "OBJECT",
        "properties": {
            "candidate": {"type": "STRING"},
            "date": {"type": "STRING", "description": "YYYY-MM-DD"},
            "time": {"type": "STRING", "description": "HH:MM 24h, start time"},
        },
        "required": ["candidate", "date", "time"],
    },
}
LLM_PROMPT = (
    "Extract every interview appointment from this email. Return only people who are named "
    "in the email with a date and start time. Do not guess missing values; skip such rows.\n\n"
    "Subject: {subject}\n\n{body}"
)

LLMFn = Callable[[str], str]  # prompt -> JSON text
llm_calls = 0                # counted so the run report can show how many requests were used


def gemini(prompt: str) -> str:
    """Google Gemini REST API with JSON-schema output. Needs GEMINI_API_KEY."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not set")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")  # pin the model: defaults change
    body = {
        "contents": [{"parts": [{"text": prompt[:8000]}]}],  # cap input size
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": LLM_SCHEMA, "temperature": 0},
    }
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},  # key in header, not URL
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    return data["candidates"][0]["content"]["parts"][0]["text"]


def rows_from_llm(e: Email, position: str, llm: LLMFn) -> tuple[list[Appointment], list[str]]:
    global llm_calls
    body = e.text or re.sub(r"<[^>]+>", " ", e.html)
    llm_calls += 1
    try:
        items = json.loads(llm(LLM_PROMPT.format(subject=e.subject, body=body)))
    except (RuntimeError, urllib.error.URLError, json.JSONDecodeError, KeyError, IndexError, TimeoutError) as err:
        return [], [f"อีเมล '{e.subject}': ให้ AI อ่านไม่สำเร็จ ({type(err).__name__})"]
    found, problems = [], []
    for it in items if isinstance(items, list) else []:
        name = str(it.get("candidate", "")).strip()
        start = parse_datetime(it.get("date"), it.get("time"))
        if not name or name.casefold() not in body.casefold():   # guard: the name must be in the email
            problems.append(f"อีเมล '{e.subject}': ตัดแถวที่ AI ให้มาแต่ไม่มีชื่อนี้ในอีเมล ({name!r})")
        elif start is None:
            problems.append(f"{name}: AI ให้วัน/เวลาที่อ่านไม่ได้")
        else:
            found.append(Appointment(name, position, start, e.message_id))
    return found, problems


def extract(e: Email, position: str, subject_date: str, llm: LLMFn | None = None) -> tuple[list[Appointment], list[str], str]:
    """-> (appointments, problems, method used)."""
    fallback_date = parse_date(subject_date)
    for method, tables in (("html-table", html_tables(e.html) if e.html else []),
                           ("text-table", text_tables(e.text))):
        rows, problems = rows_from_tables(tables, position, fallback_date, e.message_id)
        if rows or problems:
            return rows, problems, method
    if llm is None:
        return [], [f"อีเมล '{e.subject}': ไม่มีตาราง (เปิดโหมด AI เพื่ออ่านข้อความอิสระ)"], "none"
    rows, problems = rows_from_llm(e, position, llm)
    return rows, problems, "llm"
