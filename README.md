# Interview-Email AI Assistant (Skill test: AI Engineer Trainee)

Reads incoming emails. Emails whose subjects match except for the date (for example *Interview Appointment for AI Engineer on 30th Jul / 31th Jul*) are merged into one summary. The assistant pulls each interview table (candidate, position, date-time), joins the rows, sorts them from the earliest date to the latest, and keeps every other position (for example *Sales & Marketing Trainee*) in its own summary. Each summary is sent to the right people on **LINE**.

```
 Mailbox (IMAP) / samples/*.eml
        │
        ▼
 1. Group by subject ── "Interview Appointment for <POSITION> on <date>"
        │                normalise (case, spaces, Re:/Fwd:, & = and) + fuzzy match for typos
        ▼
 2. Extract rows ────── HTML table → text table → LLM fallback (Gemini, JSON schema)
        │                LLM rows rejected unless the name is in the email and the date parses
        ▼
 3. Merge + dedupe + sort (oldest → newest), one summary per position
        ▼
 4. LINE Messaging API push (dry-run by default, push cap, 5,000-character split)
```

## Run (Python 3.10+, no packages needed)
```bash
git clone https://github.com/Vanler01/interview-email-assistant.git && cd interview-email-assistant
python3 -m assistant --demo              # 9 sample emails → LINE messages printed (dry-run)
python3 -m assistant --demo --llm mock   # also reads the free-text email via the LLM fallback path
python3 -m assistant --imap --llm gemini --send   # real mailbox + Gemini + real LINE push (fill .env first)
```
Tests: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m pytest -q`, which gives **29 passed**.

## Example output (real, from `--demo --llm mock`; full log in `docs/demo-output.txt`)
```text
📋 สรุปนัดสัมภาษณ์: AI Engineer
ทั้งหมด 8 คน · จาก 5 อีเมล

🗓 พ. 29 Jul 2026
  10:00  Siriporn Mee
  15:00  Nattapong Kaew

🗓 พฤ. 30 Jul 2026
  09:00  Kanya Srisuk
  10:30  Peter Lim
  13:30  Somchai Rattana

🗓 ศ. 31 Jul 2026
  09:30  Arthit Boonmee
  14:00  Ploy Chanthra
  14:00  Wanida Chaiyo

⚠️ ต้องตรวจเอง 1 รายการ:
  • David Tan: อ่านวัน/เวลาไม่ได้ (31 Jul 2026 TBD)
```
(Separate messages follow for *Sales & Marketing Trainee*, 4 people, and *Data Analyst Intern*, 1 person.)

## Cases covered by the sample emails (`scripts/make_samples.py`, fictional names)
| # | Case | Result |
|---|---|---|
| 1–3 | The 3 subjects from the brief (incl. "31th" and " ,2026") | AI Engineer merged; Sales kept separate |
| 4 | `RE:`, lower case, an **earlier** date, a text table with no date column | Date taken from the subject; sorted first |
| 5 | `Fwd:` copy of email 1 | Same 3 rows listed once |
| 6 | "Sales **and** Marketing" + no table, only sentences | Same group as "&"; read by the LLM fallback |
| 7 | Typo "AI Enginer", tab table, 12-hour time, one time "TBD" | Fuzzy-matched; "TBD" **reported, never invented** |
| 8 | Newsletter | Skipped |
| 9 | Third position | Its own summary |

## Measured (`python scripts/bench.py` → `docs/benchmark-raw.md`)
| Mode | Precision | Recall | LLM requests |
|---|---|---|---|
| Code only | 100% | 85% (11/13) | 0 |
| Code + LLM fallback (**mock model**) | 100% | 100% (13/13) | 1 |

- 8 of 9 emails need **no LLM at all**. That makes them free, instant and impossible to hallucinate. The LLM is called only for the 1 email without a table.
- Speed of the code path: 1,000 emails in 86 ms, about 86 µs per email.
- Fuzzy threshold 0.88, chosen from measured ratios: the typo "AI Enginer" scores 0.95 and joins; "Data Engineer" 0.83, "Senior AI Engineer" 0.76 and "AI Engineer Trainee" 0.73 stay separate.
- Mutation check: 6 bugs planted on purpose (no dedupe, no sort, no anti-hallucination guard, loose fuzzy, & ≠ and, no "th" strip). **6/6 were caught** by tests.

## Not verified yet (honest limits)
- **Real Gemini**: the code path is written (`assistant/extract.py::gemini`) but has not been called, because no API key was used. The 100% row above uses a mock model.
- **Real LINE push** and **real IMAP**: the request format is unit-tested with a fake server, but nothing was sent from a real account.
- The sample emails were written by me, so they are not the company's real email format.

## Files
`assistant/` (sources · grouping · extract · summarize · notify · `__main__`) · `samples/` · `tests/` · `scripts/` (make_samples, bench) · `docs/`

## Why built this way (short; full reasoning in the PDF)
- **Code first, AI second**: tables are structured, so a parser is exact, free and fast. The LLM covers only free text, and its answer is checked against the email.
- **Group on the position part of the subject**, not the whole string: the brief's own examples differ in date, typo and comma spacing.
- **LINE Messaging API**: LINE Notify was shut down in 2025. The free plan has a monthly push quota, so there is a per-run push cap and a dry-run mode.
- **Standard library only**: nothing to install, easy to run in n8n or cron, and every line can be explained.
