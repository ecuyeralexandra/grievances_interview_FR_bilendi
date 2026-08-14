"""Session persistence. Writes one JSON file per completed interview.

Local disk under /home/interviews/transcripts. On Azure App Service /home is the
persistent mount, so records survive restarts and redeploys — unlike
/home/site/wwwroot, which is replaced on every deploy. It is NOT backed up:
download before deleting the App Service.
"""
import json
import uuid
from pathlib import Path

TRANSCRIPT_DIR = Path("/home/interviews/transcripts")


def save_session(session: dict, timestamp: str) -> str:
    """session should already contain mcq, module, history, snapshot, self_eval.
    timestamp is passed in (the app stamps it) so this stays pure/testable."""
    TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    sid = session.get("id") or uuid.uuid4().hex[:12]
    record = {"id": sid, "timestamp": timestamp, **session}
    path = TRANSCRIPT_DIR / f"interview_{timestamp}_{sid}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(path)