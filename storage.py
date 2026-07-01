"""Session persistence. Writes one JSON file per completed interview.

Prototype-grade: local disk under ./transcripts. On Streamlit Community Cloud
this is ephemeral (fine for a demo); swap for a bucket/DB before real fielding.
"""
import json
import uuid
from pathlib import Path

TRANSCRIPT_DIR = Path(__file__).resolve().parent / "transcripts"


def save_session(session: dict, timestamp: str) -> str:
    """session should already contain mcq, module, history, snapshot, self_eval.
    timestamp is passed in (the app stamps it) so this stays pure/testable."""
    TRANSCRIPT_DIR.mkdir(exist_ok=True)
    sid = session.get("id") or uuid.uuid4().hex[:12]
    record = {"id": sid, "timestamp": timestamp, **session}
    path = TRANSCRIPT_DIR / f"interview_{timestamp}_{sid}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(path)
