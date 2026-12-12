"""Generate samples/*.eml: 9 fictional emails that cover the cases in the brief + the hard ones.
All names are invented. Re-run to rebuild:  python scripts/make_samples.py
"""
from email.message import EmailMessage
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "samples"
HR = "HR Team <hr@example.com>"


def html_table(header, rows):
    th = "".join(f"<th>{h}</th>" for h in header)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<p>Dear team,</p><p>Please find the interview schedule below.</p><table border='1'><tr>{th}</tr>{tr}</table><p>Best regards,<br>HR</p>"


SAMPLES = [
    # 1. The brief's first example. HTML table, rows NOT in time order.
    ("01-ai-30jul.eml", "Interview Appointment for AI Engineer on 30th Jul, 2026", "Thu, 23 Jul 2026 09:00:00 +0700",
     None, html_table(["Candidate Name", "Position", "Date", "Time"], [
         ["Somchai Rattana", "AI Engineer", "30 Jul 2026", "13:30"],
         ["Kanya Srisuk", "AI Engineer", "30 Jul 2026", "09:00"],
         ["Peter Lim", "AI Engineer", "30 Jul 2026", "10:30"]])),
    # 2. The brief's "31th" typo. Date and time in ONE column.
    ("02-ai-31jul.eml", "Interview Appointment for AI Engineer on 31th Jul, 2026", "Fri, 24 Jul 2026 10:00:00 +0700",
     None, html_table(["Name", "Date/Time"], [
         ["Wanida Chaiyo", "31 Jul 2026 14:00"],
         ["Arthit Boonmee", "31 Jul 2026 09:30"]])),
    # 3. The brief's Sales example: space before the comma. Must be summarised SEPARATELY.
    ("03-sales-30jul.eml", "Interview Appointment for Sales & Marketing Trainee on 30th Jul ,2026", "Thu, 23 Jul 2026 11:00:00 +0700",
     None, html_table(["ชื่อผู้สมัคร", "ตำแหน่ง", "วันที่", "เวลา"], [
         ["Malee Thongdee", "Sales & Marketing Trainee", "30/07/2026", "11:00"],
         ["John Carter", "Sales & Marketing Trainee", "30/07/2026", "10:00 - 10:45"]])),
    # 4. Reply prefix, lower case, no comma, EARLIER date; plain-text pipe table without a date column.
    ("04-re-ai-29jul.eml", "RE: interview appointment for ai engineer on 29th Jul 2026", "Wed, 22 Jul 2026 16:00:00 +0700",
     "Hi,\n\nSchedule for tomorrow (date as in subject):\n\n| Time | Candidate |\n|------|-----------|\n| 15:00 | Nattapong Kaew |\n| 10:00 | Siriporn Mee |\n\nThanks\n", None),
    # 5. Forwarded copy of email 1 -> the same 3 rows must not appear twice.
    ("05-fwd-ai-30jul.eml", "Fwd: Interview Appointment for AI Engineer on 30th Jul, 2026", "Thu, 23 Jul 2026 12:00:00 +0700",
     None, html_table(["Candidate Name", "Position", "Date", "Time"], [
         ["Somchai Rattana", "AI Engineer", "30 Jul 2026", "13:30"],
         ["Kanya Srisuk", "AI Engineer", "30 Jul 2026", "09:00"],
         ["Peter Lim", "AI Engineer", "30 Jul 2026", "10:30"]])),
    # 6. "and" instead of "&", and NO table: free sentences -> LLM fallback path.
    ("06-sales-1aug-notable.eml", "Interview Appointment for Sales and Marketing Trainee on 1st Aug, 2026", "Mon, 27 Jul 2026 09:00:00 +0700",
     "Dear team,\n\nNicha Wongsa will meet the panel on 1 Aug 2026 at 10:30.\nTanawat Suksan is confirmed on 1 Aug 2026 at 09:15.\n\nRegards,\nHR\n", None),
    # 7. Typo in the position ("Enginer") -> fuzzy match into AI Engineer. Tab table with 12-hour times.
    ("07-ai-typo-31jul.eml", "Interview Appointment for AI Enginer on 31th Jul, 2026", "Fri, 24 Jul 2026 15:00:00 +0700",
     "Additional slots:\n\nName\tDate\tTime\nPloy Chanthra\t31 Jul 2026\t2:00 PM\nDavid Tan\t31 Jul 2026\tTBD\n", None),
    # 8. Not an interview email -> skipped.
    ("08-newsletter.eml", "Weekly AI newsletter: agents in production", "Sat, 25 Jul 2026 08:00:00 +0700",
     "This week: 5 things about AI agents.\n| Topic | Link |\n| RAG | example.com |\n", None),
    # 9. Third position, to show N groups (not only 2).
    ("09-data-analyst-30jul.eml", "Interview Appointment for Data Analyst Intern on 30th Jul, 2026", "Thu, 23 Jul 2026 13:00:00 +0700",
     None, html_table(["Name", "Date", "Time"], [["Krit Phan", "30 Jul 2026", "16:00"]])),
]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for name, subject, date, text, html in SAMPLES:
        m = EmailMessage()
        m["From"], m["To"], m["Subject"], m["Date"] = HR, "recruit@example.com", subject, date
        m["Message-ID"] = f"<{name}@example.com>"
        if text:
            m.set_content(text)
        if html:
            if not text:
                m.set_content("This email contains an HTML table.")
            m.add_alternative(html, subtype="html")
        (OUT / name).write_bytes(bytes(m))
    print(f"wrote {len(SAMPLES)} emails to {OUT}")


if __name__ == "__main__":
    main()
