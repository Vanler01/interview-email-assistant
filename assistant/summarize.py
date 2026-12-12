"""Step 3: merge rows per position, drop duplicates, sort oldest -> newest, format the LINE text."""
from collections import Counter

from .models import Group

THAI_DAYS = ["จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส.", "อา."]
LINE_LIMIT = 5000  # LINE Messaging API: max characters per text message


def finalise(group: Group) -> Group:
    seen, unique = set(), []
    for a in sorted(group.appointments, key=lambda a: (a.start, a.candidate.casefold())):
        key = (a.candidate.casefold(), a.start)
        if key not in seen:          # the same row in a forwarded / repeated email
            seen.add(key)
            unique.append(a)
    group.appointments = unique
    # display name = the spelling used most often in subjects
    names = Counter(a.position for a in unique) or Counter([group.position])
    group.position = names.most_common(1)[0][0]
    return group


def format_group(group: Group) -> str:
    lines = [f"📋 สรุปนัดสัมภาษณ์: {group.position}",
             f"ทั้งหมด {len(group.appointments)} คน · จาก {len(group.emails)} อีเมล"]
    day = None
    for a in group.appointments:
        if a.start.date() != day:
            day = a.start.date()
            lines.append(f"\n🗓 {THAI_DAYS[day.weekday()]} {day:%d %b %Y}")
        lines.append(f"  {a.start:%H:%M}  {a.candidate}")
    if group.problems:
        lines.append(f"\n⚠️ ต้องตรวจเอง {len(group.problems)} รายการ:")
        lines += [f"  • {p}" for p in group.problems]
    return "\n".join(lines)


def split_for_line(text: str, limit: int = LINE_LIMIT) -> list[str]:
    """Split on line breaks so no message exceeds LINE's limit."""
    parts, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > limit and cur:
            parts.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    return parts + [cur] if cur else parts
