import json
from datetime import datetime
from pathlib import Path

import pytest

from assistant import extract as ex
from assistant.__main__ import load_env, mock_llm, run
from assistant.grouping import group_emails, normalise_position, parse_subject
from assistant.models import Email
from assistant.notify import LineNotifier
from assistant.sources import from_folder
from assistant.summarize import split_for_line

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def mail(subject, text="", html="", mid=None):
    return Email(mid or subject, subject, "hr@example.com", None, text, html)


# ---------- grouping ----------
def test_brief_example_makes_two_groups():
    emails = [mail("Interview Appointment for AI Engineer on 30th Jul, 2026"),
              mail("Interview Appointment for AI Engineer on 31th Jul, 2026"),
              mail("Interview Appointment for Sales & Marketing Trainee on 30th Jul ,2026")]
    groups, skipped = group_emails(emails)
    assert [len(g.emails) for g in groups] == [2, 1] and not skipped


@pytest.mark.parametrize("subject", [
    "RE: Interview Appointment for AI Engineer on 1 Aug 2026",
    "Fwd: Re: interview appointment for ai engineer on 1st Aug, 2026",
    "Interview Appointment for  AI   Engineer on 2 Aug 2026",
    "Interview Appointment for AI Enginer on 2 Aug 2026",          # typo -> fuzzy
])
def test_same_position_variants_join_ai_group(subject):
    groups, _ = group_emails([mail("Interview Appointment for AI Engineer on 30th Jul, 2026"), mail(subject)])
    assert len(groups) == 1


@pytest.mark.parametrize("other", ["Senior AI Engineer", "AI Engineer Trainee", "Data Engineer"])
def test_different_positions_stay_apart(other):
    groups, _ = group_emails([mail("Interview Appointment for AI Engineer on 30 Jul 2026"),
                              mail(f"Interview Appointment for {other} on 30 Jul 2026")])
    assert len(groups) == 2


def test_and_equals_ampersand_and_non_interview_skipped():
    assert normalise_position("Sales & Marketing") == normalise_position("sales and marketing")
    assert parse_subject("Weekly newsletter") is None
    assert parse_subject("") is None


# ---------- dates ----------
@pytest.mark.parametrize("d,t,expected", [
    ("30 Jul 2026", "13:30", datetime(2026, 7, 30, 13, 30)),
    ("30th Jul, 2026", "9:00", datetime(2026, 7, 30, 9, 0)),
    ("31th Jul ,2026", "2:00 PM", datetime(2026, 7, 31, 14, 0)),
    ("30/07/2026", "10:00 - 10:45", datetime(2026, 7, 30, 10, 0)),
    ("2026-07-30", "10.15", datetime(2026, 7, 30, 10, 15)),
    ("31 Jul 2026 14:00", None, datetime(2026, 7, 31, 14, 0)),     # one cell
])
def test_parse_datetime(d, t, expected):
    assert ex.parse_datetime(d, t) == expected


@pytest.mark.parametrize("d,t", [("31 Jul 2026", "TBD"), ("someday", "10:00"), ("32 Jul 2026", "10:00"), ("", "")])
def test_parse_datetime_rejects(d, t):
    assert ex.parse_datetime(d, t) is None


# ---------- end to end on samples ----------
def summary(llm=None):
    groups = run(from_folder(SAMPLES), llm, LineNotifier(dry_run=True), show_log=False)
    return {g.position: g for g in groups}


def test_demo_ai_group_merged_sorted_deduped(capsys):
    g = summary()["AI Engineer"]
    got = [(a.start.strftime("%d %H:%M"), a.candidate) for a in g.appointments]
    assert got == [("29 10:00", "Siriporn Mee"), ("29 15:00", "Nattapong Kaew"),
                   ("30 09:00", "Kanya Srisuk"), ("30 10:30", "Peter Lim"), ("30 13:30", "Somchai Rattana"),
                   ("31 09:30", "Arthit Boonmee"), ("31 14:00", "Ploy Chanthra"), ("31 14:00", "Wanida Chaiyo")]
    assert len(g.emails) == 5                       # incl. RE:, Fwd: and the "Enginer" typo
    assert any("David Tan" in p for p in g.problems)  # "TBD" reported, not invented


def test_demo_sales_is_separate_and_llm_fallback_fills_free_text(capsys):
    s = summary()
    assert set(s) == {"AI Engineer", "Sales & Marketing Trainee", "Data Analyst Intern"}
    assert [a.candidate for a in s["Sales & Marketing Trainee"].appointments] == ["John Carter", "Malee Thongdee"]
    with_llm = summary(mock_llm)["Sales & Marketing Trainee"]
    assert [a.candidate for a in with_llm.appointments] == ["John Carter", "Malee Thongdee", "Tanawat Suksan", "Nicha Wongsa"]


def test_llm_invented_name_is_rejected():
    e = mail("Interview Appointment for QA on 1 Aug 2026", text="Nicha Wongsa on 1 Aug 2026 at 10:30.")
    fake = lambda _: json.dumps([{"candidate": "Nicha Wongsa", "date": "2026-08-01", "time": "10:30"},
                                 {"candidate": "Ghost Person", "date": "2026-08-01", "time": "11:00"}])
    rows, problems, method = ex.extract(e, "QA", "1 Aug 2026", fake)
    assert method == "llm" and [r.candidate for r in rows] == ["Nicha Wongsa"]
    assert any("Ghost Person" in p for p in problems)


@pytest.mark.parametrize("fake", [lambda _: "not json", lambda _: json.dumps({"x": 1}),
                                  lambda _: (_ for _ in ()).throw(RuntimeError("quota"))])
def test_llm_failure_never_crashes(fake):
    e = mail("Interview Appointment for QA on 1 Aug 2026", text="hello")
    rows, problems, _ = ex.extract(e, "QA", "1 Aug 2026", fake)
    assert rows == []


def test_empty_and_odd_bodies_do_not_crash():
    for body in ["", "|", "| a |\n| b |", "<table><tr><td>x</td></tr></table>", "ก" * 20000, "<table>" * 50]:
        ex.extract(mail("Interview Appointment for QA on 1 Aug 2026", text=body, html=body), "QA", "1 Aug 2026")


# ---------- LINE ----------
def test_split_for_line_respects_limit():
    parts = split_for_line("\n".join(f"  10:00  Person {i}" for i in range(1000)), limit=5000)
    assert len(parts) > 1 and all(len(p) <= 5000 for p in parts)


def test_send_mode_needs_token(monkeypatch):
    monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
    with pytest.raises(RuntimeError):
        LineNotifier(dry_run=False)


def test_push_payload_and_batching(monkeypatch):
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "test-token")
    monkeypatch.setenv("LINE_TO", "U123")
    sent = []

    class Resp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout):
        sent.append((req.full_url, req.get_header("Authorization"), json.loads(req.data)))
        return Resp()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    n = LineNotifier(dry_run=False)
    n.send([f"msg {i}" for i in range(7)])
    assert n.pushes == 2                                  # 5 + 2 messages
    assert sent[0][0].endswith("/v2/bot/message/push") and sent[0][1] == "Bearer test-token"
    assert sent[0][2]["to"] == "U123" and len(sent[0][2]["messages"]) == 5


def test_load_env_ignores_inline_comments_and_empty_values(tmp_path, monkeypatch):
    for k in ("LINE_TO", "IMAP_PASSWORD", "LINE_CHANNEL_ACCESS_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    f = tmp_path / ".env"
    f.write_text("LINE_TO=Uabc123   # userId\nIMAP_PASSWORD=            # app password\nLINE_CHANNEL_ACCESS_TOKEN=\n")
    load_env(f)
    import os
    assert os.environ["LINE_TO"] == "Uabc123"
    assert "IMAP_PASSWORD" not in os.environ
    assert "LINE_CHANNEL_ACCESS_TOKEN" not in os.environ
