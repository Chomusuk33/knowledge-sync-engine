"""Export only public article IDs, SHA-256 digests and pending flags for the daily job."""
import json
import re
import sys
from pathlib import Path


def export(source, destination, initial=False):
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not raw:
        raise ValueError("Missing metadata")
    clean = {}
    for article_id, row in raw.items():
        if not re.fullmatch("[0-9]+", article_id):
            raise ValueError("Invalid article ID")
        local = row["content_hash"]
        remote = row.get("uploaded_hash")
        pending = row.get("sync_pending", False)
        for digest in [local] + ([] if remote is None else [remote]):
            if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Invalid SHA-256 digest")
        if not isinstance(pending, bool):
            raise ValueError("Invalid pending flag")
        clean[article_id] = dict(content_hash=local, uploaded_hash=remote, sync_pending=pending)
    synced = sum(r["uploaded_hash"] == r["content_hash"] for r in clean.values())
    managed = sum(bool(r["uploaded_hash"] or r["sync_pending"]) for r in clean.values())
    pending = sum(r["sync_pending"] for r in clean.values())
    print(f"Articles={len(clean)} managed={managed} synced={synced} pending={pending}")
    if not managed:
        raise ValueError("No managed articles")
    if initial and (len(clean), managed, synced, pending) != (399, 30, 30, 0):
        raise ValueError("Unexpected initial snapshot. Check the Phase 5 baseline.")
    if source.resolve() == destination.resolve():
        raise ValueError("Use a separate destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(clean, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "seed":
        target = Path("data/cloud-seed/state.json")
        if target.exists():
            raise SystemExit("Seed already exists. Inspect it before continuing.")
        export(Path("data/metadata.json"), target, True)
    elif len(sys.argv) == 4 and sys.argv[1] == "export":
        export(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit("Use seed or export SOURCE DESTINATION")
