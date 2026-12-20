"""One-time Phase 3 reconciliation. Only documents.list is called on Gemini."""
import argparse
from datetime import datetime, timezone
import os

from assistant.vector_store import get_client
from scraper.metadata import METADATA_PATH, generate_content_hash, load_metadata, save_metadata
from scraper.storage import ARTICLES_DIR
from scripts.upload_articles import make_plan


def check_local(folder, records):
    paths = list(folder.glob("*.md"))
    if len(records) != 399 or len(paths) != len(records):
        raise ValueError("Expected the Phase 3 snapshot: 399 records and 399 files.")
    for path in paths:
        aid = path.name.partition("-")[0]
        record = records.get(aid)
        if not record or record.get("filename") != path.name:
            raise ValueError(f"Missing or mismatched metadata: {path.name}")
        if generate_content_hash(path.read_text(encoding="utf-8")) != record.get("content_hash"):
            raise ValueError(f"Local hash mismatch: {path.name}")
    plan = make_plan(folder, 30)  # Same YouTube-first ordering and labels as Phase 3
    labels = {label for parts in plan.values() for label in parts}
    if len(labels) != 70:
        raise ValueError(f"Expected 70 chunk labels, found {len(labels)}.")
    for aid, record in records.items():
        old = record.get("uploaded_hash")
        if old is not None and (aid not in plan or old != record["content_hash"]):
            raise ValueError(f"Unexpected previous upload state: {aid}")
    return plan, labels


def verify_documents(documents, store, expected):
    labels, names = set(), set()
    for doc in documents:
        name, label = doc.name or "", doc.display_name or ""
        if not name.startswith(store + "/documents/") or name in names:
            raise ValueError(f"Unexpected or duplicate resource: {name}")
        if label not in expected or label in labels:
            raise ValueError(f"Unexpected or duplicate chunk: {label}")
        if doc.state != "STATE_ACTIVE":
            raise ValueError(f"{label}: {doc.state}")
        names.add(name)
        labels.add(label)
    missing = expected - labels
    if missing:
        raise ValueError(f"Missing {len(missing)} chunk(s), e.g. {min(missing)}")


def sync(path, folder, store, apply, client_factory=get_client):
    original = path.read_bytes()
    records = load_metadata(path)
    plan, labels = check_local(folder, records)
    print(f"Store: {store}")
    print(f"Local records: {len(records)}")
    client = client_factory()
    try:
        documents = client.file_search_stores.documents.list(parent=store)
        verify_documents(documents, store, labels)
    finally:
        client.close()
    print(f"Matched articles: {len(plan)}/30 | ACTIVE documents: {len(labels)}/70")
    print(f"Outside initial scope: {len(records) - len(plan)}")
    edits = [aid for aid in plan if records[aid].get("uploaded_hash") is None]
    print(f"Already synced: {len(plan)-len(edits)} | Rows to update: {len(edits)}")
    if not apply or not edits:
        print("No local changes." if apply else "DRY RUN: no local changes.")
        return
    # Refuse to apply an inventory to a changed local snapshot.
    if path.read_bytes() != original or check_local(folder, records)[1] != labels:
        raise ValueError("Local snapshot changed. Retry without concurrent jobs.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = path.with_name(f"metadata.before-sync-{stamp}.bak")
    with backup.open("xb") as f:
        f.write(original)
    print(f"Backup: {backup}")
    for aid in edits:
        records[aid]["uploaded_hash"] = records[aid]["content_hash"]
    save_metadata(records, path)
    if load_metadata(path) != records:
        raise RuntimeError("Read-back mismatch. Check backup before continuing.")
    print(f"Saved and verified: {len(edits)} updates | Synced: {len(plan)}/30")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up and write local metadata")
    args = parser.parse_args()
    store = os.getenv("GEMINI_STORE_NAME", "").strip()
    if not store.startswith("fileSearchStores/") or store.count("/") != 1:
        parser.error("Check GEMINI_STORE_NAME in .env")
    try:
        sync(METADATA_PATH, ARTICLES_DIR, store, args.apply)
    except (ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(f"STOP: {exc}") from exc


if __name__ == "__main__":
    main()
