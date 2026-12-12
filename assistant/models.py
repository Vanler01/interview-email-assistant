"""Plain data objects passed between the pipeline steps."""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Email:
    message_id: str
    subject: str
    sender: str
    received: datetime | None
    text: str = ""   # text/plain part
    html: str = ""   # text/html part


@dataclass(frozen=True)
class Appointment:
    candidate: str
    position: str
    start: datetime
    source: str = field(default="", compare=False)  # message id, for tracing; ignored in dedupe


@dataclass
class Group:
    """All interview emails whose subject means the same position."""
    position: str                 # display name, e.g. "AI Engineer"
    key: str                      # normalised key, e.g. "ai engineer"
    emails: list[Email] = field(default_factory=list)
    appointments: list[Appointment] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # rows or emails that could not be read
