"""Step 4: send to LINE.

LINE Notify was shut down in 2025, so this uses the LINE Messaging API (push message from an
Official Account). The free plan has a monthly push quota, so every push is counted
and there is a hard cap per run.
Dry-run (default) prints the message instead of sending.
"""
import json
import os
import urllib.request

PUSH_URL = "https://api.line.me/v2/bot/message/push"
MAX_PUSH_PER_RUN = int(os.environ.get("LINE_MAX_PUSH_PER_RUN", "10"))


class LineNotifier:
    def __init__(self, dry_run: bool = True):
        self.dry_run = dry_run
        self.pushes = 0
        self.token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")
        self.to = os.environ.get("LINE_TO", "")  # user ID or group ID of the people who need the summary
        if not dry_run and not (self.token and self.to):
            raise RuntimeError("LINE_CHANNEL_ACCESS_TOKEN / LINE_TO not set (see .env.example)")

    def send(self, texts: list[str]) -> None:
        # LINE accepts up to 5 message objects in one push request
        for i in range(0, len(texts), 5):
            batch = texts[i:i + 5]
            if self.dry_run:
                for t in batch:
                    print("──── LINE (dry-run) ────\n" + t + "\n")
                continue
            if self.pushes >= MAX_PUSH_PER_RUN:
                raise RuntimeError(f"push cap reached ({MAX_PUSH_PER_RUN}); not sending more")
            body = {"to": self.to, "messages": [{"type": "text", "text": t} for t in batch]}
            req = urllib.request.Request(
                PUSH_URL, data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"},
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                if r.status != 200:
                    raise RuntimeError(f"LINE push failed: HTTP {r.status}")
            self.pushes += 1
