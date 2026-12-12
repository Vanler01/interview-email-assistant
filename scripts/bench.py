"""Benchmark: accuracy on the samples, fuzzy-threshold evidence, speed on 1,000 emails, LLM requests used.
Run: python scripts/bench.py
"""
import os
import random
import statistics
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from assistant import extract as ex                       # noqa: E402
from assistant.__main__ import mock_llm, run              # noqa: E402
from assistant.grouping import FUZZY_MIN, normalise_position  # noqa: E402
from assistant.models import Email                        # noqa: E402
from assistant.notify import LineNotifier                 # noqa: E402
from assistant.sources import from_folder                 # noqa: E402

# Ground truth written by hand from the sample emails (not from program output).
TRUTH = {
    ("AI Engineer", "Siriporn Mee", "2026-07-29 10:00"), ("AI Engineer", "Nattapong Kaew", "2026-07-29 15:00"),
    ("AI Engineer", "Kanya Srisuk", "2026-07-30 09:00"), ("AI Engineer", "Peter Lim", "2026-07-30 10:30"),
    ("AI Engineer", "Somchai Rattana", "2026-07-30 13:30"), ("AI Engineer", "Arthit Boonmee", "2026-07-31 09:30"),
    ("AI Engineer", "Wanida Chaiyo", "2026-07-31 14:00"), ("AI Engineer", "Ploy Chanthra", "2026-07-31 14:00"),
    ("Sales & Marketing Trainee", "John Carter", "2026-07-30 10:00"),
    ("Sales & Marketing Trainee", "Malee Thongdee", "2026-07-30 11:00"),
    ("Sales & Marketing Trainee", "Nicha Wongsa", "2026-08-01 10:30"),     # free text (needs LLM)
    ("Sales & Marketing Trainee", "Tanawat Suksan", "2026-08-01 09:15"),   # free text (needs LLM)
    ("Data Analyst Intern", "Krit Phan", "2026-07-30 16:00"),
}  # David Tan has time "TBD" -> correct behaviour is to report, not to list him


def score(llm):
    ex.llm_calls = 0
    with open(os.devnull, "w") as null:
        old, sys.stdout = sys.stdout, null
        try:
            groups = run(from_folder(ROOT / "samples"), llm, LineNotifier(dry_run=True), show_log=False)
        finally:
            sys.stdout = old
    got = {(g.position, a.candidate, a.start.strftime("%Y-%m-%d %H:%M")) for g in groups for a in g.appointments}
    tp = len(got & TRUTH)
    return tp / len(got), tp / len(TRUTH), ex.llm_calls, len(groups)


def fuzzy_table():
    base = normalise_position("AI Engineer")
    pairs = ["AI Enginer", "AI  Engineer", "A.I. Engineer", "AI Engineering", "Senior AI Engineer",
             "AI Engineer Trainee", "Data Engineer", "Sales & Marketing Trainee"]
    return [(p, SequenceMatcher(None, base, normalise_position(p)).ratio()) for p in pairs]


def speed(n=1000):
    rnd = random.Random(7)
    samples = from_folder(ROOT / "samples")
    positions = ["AI Engineer", "Data Analyst Intern", "Sales & Marketing Trainee", "QA Tester", "DevOps Intern"]
    emails = []
    for i in range(n):
        s = rnd.choice([e for e in samples if e.html or "|" in e.text])
        pos = rnd.choice(positions)
        day = rnd.randint(1, 28)
        subj = f"Interview Appointment for {pos} on {day}th Aug, 2026"
        emails.append(Email(f"m{i}", subj, s.sender, None, s.text, s.html))
    runs = []
    for _ in range(5):
        t = time.perf_counter()
        with open(os.devnull, "w") as null:
            old, sys.stdout = sys.stdout, null
            try:
                run(emails, None, LineNotifier(dry_run=True), show_log=False)
            finally:
                sys.stdout = old
        runs.append(time.perf_counter() - t)
    return n, statistics.median(runs), min(runs), max(runs)


def main():
    print(f"Machine: {os.uname().machine} · Python {sys.version.split()[0]}\n")
    print("## Accuracy on samples (13 true rows, 9 emails)\n\n| mode | precision | recall | LLM requests | groups |\n|---|---|---|---|---|")
    for name, llm in (("code only (--llm off)", None), ("code + LLM fallback (mock)", mock_llm)):
        p, r, calls, g = score(llm)
        print(f"| {name} | {p:.0%} | {r:.0%} ({round(r * len(TRUTH))}/{len(TRUTH)}) | {calls} | {g} |")
    print(f"\n## Fuzzy match ratio vs 'AI Engineer' (threshold {FUZZY_MIN})\n\n| subject position | ratio | joins? |\n|---|---|---|")
    for p, r in fuzzy_table():
        print(f"| {p} | {r:.2f} | {'yes' if r >= FUZZY_MIN else 'no'} |")
    n, med, lo, hi = speed()
    print(f"\n## Speed (code path, no LLM)\n\n{n} emails: median {med * 1000:.0f} ms (min {lo * 1000:.0f}, max {hi * 1000:.0f}, 5 runs)"
          f" → {med / n * 1e6:.0f} µs per email")


if __name__ == "__main__":
    main()
