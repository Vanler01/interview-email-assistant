"""AI Assistant: interview-appointment emails -> merged summary per position -> LINE.

  python -m assistant --demo                  # sample emails, print LINE messages (no account needed)
  python -m assistant --demo --llm mock       # also show the LLM fallback path with a fake model
  python -m assistant --imap --send           # real mailbox -> real LINE push (needs .env)
"""
import argparse
import json
import os
import sys
from pathlib import Path

from . import extract as ex
from .grouping import group_emails, parse_subject
from .models import Appointment
from .notify import LineNotifier
from .sources import from_folder, from_imap
from .summarize import finalise, format_group, split_for_line

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path) -> None:
    """Tiny .env reader (KEY=VALUE lines) so no extra package is needed."""
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                v = v.split(" #", 1)[0]  # drop trailing "   # comment" (as in .env.example)
                v = v.strip().strip('"')
                if v:  # an empty value means "not set"
                    os.environ.setdefault(k.strip(), v)


def mock_llm(prompt: str) -> str:
    """Stand-in model for demos and tests: reads 'Name ... on DD Mon YYYY at HH:MM' sentences.
    It lets the fallback path, the JSON parsing and the anti-hallucination guard run without quota."""
    import re
    out = []
    for m in re.finditer(r"([A-Z][a-z]+ [A-Z][a-z]+)[^.\n]*?on (\d{1,2} \w{3,9} \d{4}) at (\d{1,2}[:.]\d{2})", prompt):
        d = ex.parse_date(m.group(2))
        out.append({"candidate": m.group(1), "date": d.isoformat() if d else "", "time": m.group(3)})
    return json.dumps(out)


def run(emails, llm, notifier, show_log=True) -> list:
    groups, skipped = group_emails(emails)
    for g in groups:
        for e in g.emails:
            position, date_text = parse_subject(e.subject)
            rows, problems, method = ex.extract(e, position, date_text, llm)
            # rows are filed under the group found from the subject (a table's own
            # "Position" column is only informative)
            g.appointments += [Appointment(r.candidate, position, r.start, r.source) for r in rows]
            g.problems += problems
            if show_log:
                print(f"[read] {e.subject[:70]:70} -> {len(rows)} rows via {method}", file=sys.stderr)
        finalise(g)
    if show_log:
        for e in skipped:
            print(f"[skip] {e.subject[:70]:70} (not an interview appointment)", file=sys.stderr)
        for g in groups:
            for p in g.problems:
                print(f"[warn] {p}", file=sys.stderr)
    messages = []
    for g in sorted(groups, key=lambda g: g.position):
        messages += split_for_line(format_group(g))
    notifier.send(messages)
    if show_log:
        print(f"[done] groups={len(groups)} skipped={len(skipped)} llm_requests={ex.llm_calls} "
              f"line_pushes={notifier.pushes}{' (dry-run)' if notifier.dry_run else ''}", file=sys.stderr)
    return groups


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="assistant", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group()
    src.add_argument("--demo", action="store_true", help="read samples/*.eml (default)")
    src.add_argument("--folder", type=Path, help="read *.eml from this folder")
    src.add_argument("--imap", action="store_true", help="read the mailbox in IMAP_* env vars")
    p.add_argument("--llm", choices=["off", "mock", "gemini"], default="off", help="fallback for emails without a table")
    p.add_argument("--send", action="store_true", help="really push to LINE (default: dry-run print)")
    a = p.parse_args(argv)
    load_env(ROOT / ".env")

    emails = from_imap() if a.imap else from_folder(a.folder or ROOT / "samples")
    llm = {"off": None, "mock": mock_llm, "gemini": ex.gemini}[a.llm]
    run(emails, llm, LineNotifier(dry_run=not a.send))
    return 0


if __name__ == "__main__":
    sys.exit(main())
