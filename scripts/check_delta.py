"""Preview the saved local snapshot. No scraping, writes, upload or deletion."""
import argparse
import os
from collections import Counter
from pathlib import Path

from assistant.delta import inventory, managed, plan_article
from assistant.vector_store import get_client
from scraper.metadata import load_metadata
from scraper.storage import ARTICLES_DIR


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--remote", action="store_true", help="List Gemini documents read-only")
    args = parser.parse_args()
    records = load_metadata()
    if not records or not any(managed(r) for r in records.values()):
        raise SystemExit("No managed metadata. Check data/metadata.json.")
    store = os.getenv("GEMINI_STORE_NAME", "").strip()
    if args.remote and not store.startswith("fileSearchStores/"):
        raise SystemExit("Check GEMINI_STORE_NAME")
    rows = {}
    for aid, row in records.items():
        if not managed(row):
            continue
        filename = row["filename"]
        if Path(filename).name != filename or not filename.startswith(aid + "-"):
            raise ValueError(f"Invalid filename: {aid}")
        text = (ARTICLES_DIR / filename).read_text(encoding="utf-8")
        rows[aid] = plan_article(aid, row, text, {}, store)
    print("READ-ONLY PREVIEW | saved snapshot, no Zendesk fetch")
    print(f"Local records: {len(records)} | Managed: {len(rows)} | Outside: {len(records)-len(rows)}")
    print("Expected chunks:", sum(len(p.wanted) for p in rows.values()))
    pending = sum(records[k].get("uploaded_hash") != p.digest for k, p in rows.items())
    print("Local hashes pending:", pending)
    if not args.remote:
        print("Local only. Remote state unknown.")
        return
    print("Store:", store)
    client = get_client()
    try:
        groups = inventory(client, store)
    finally:
        client.close()
    counts = Counter()
    for aid, plan in rows.items():
        plan.found = groups.get(aid, {})
        counts["missing"] += len(plan.missing)
        counts["obsolete"] += len(plan.obsolete)
        counts["non_active"] += len(plan.waiting)
        if plan.missing or plan.obsolete or plan.waiting:
            print(f"Review {aid}: missing={len(plan.missing)} obsolete={len(plan.obsolete)} "
                  f"non_active={len(plan.waiting)}")
        elif records[aid].get("uploaded_hash") == plan.digest:
            counts["skip"] += 1
    outside = len(groups.keys() - rows.keys())
    print(f"Managed articles ready to skip: {counts['skip']}/{len(rows)}")
    print(f"Missing chunks: {counts['missing']} | Obsolete: {counts['obsolete']} | "
          f"Non-active expected: {counts['non_active']}")
    print(f"Remote article IDs outside scope: {outside}")
    print("Uploads: 0 | Deletes: 0 | Metadata writes: 0")
    if outside or counts["skip"] != len(rows):
        raise SystemExit("Differences detected. Review before Phase 4.4.")


if __name__ == "__main__":
    main()
