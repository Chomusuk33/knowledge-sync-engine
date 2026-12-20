"""Per-article sync primitives. One writer per store; main.py owns persistence."""
from dataclasses import dataclass
from hashlib import sha256
import re
import time

from assistant.chunker import chunk_article
from assistant.uploader import upload_chunk, wait_for_document
from scraper.metadata import build_metadata, detect_change, generate_content_hash

LABEL = re.compile(r"([0-9]+)-part-[0-9]{3,}-[0-9a-f]{16}\.md")
ACTIVE = "STATE_ACTIVE"


def managed(row):
    return bool(row.get("uploaded_hash") or row.get("sync_pending"))


def stage_article(article, markdown, filename, records):
    """Call after saving the local article. Persist records before network writes."""
    aid = str(article["id"])
    digest = generate_content_hash(markdown)
    status = detect_change(aid, digest, records)
    previous = records.get(aid, {})
    row = build_metadata(article, digest, filename, previous)
    if status == "added" or previous.get("sync_pending"):
        row["sync_pending"] = True
    records[aid] = row
    return status


def inventory(client, store):
    """Read all pages once. Ignore documents outside this naming scheme."""
    groups = {}
    seen = set()
    for doc in client.file_search_stores.documents.list(parent=store):
        match = LABEL.fullmatch(doc.display_name or "")
        if not match:
            continue
        if not (doc.name or "").startswith(store + "/documents/") or doc.name in seen:
            raise ValueError("Invalid or repeated document ID")
        seen.add(doc.name)
        group = groups.setdefault(match[1], {})
        if doc.display_name in group:
            raise ValueError(f"Duplicate label: {doc.display_name}")
        group[doc.display_name] = doc
    return groups


@dataclass
class Delta:
    aid: str
    digest: str
    store: str
    wanted: dict
    found: dict

    @property
    def missing(self):
        return self.wanted.keys() - self.found.keys()

    @property
    def obsolete(self):
        return self.found.keys() - self.wanted.keys()

    @property
    def waiting(self):
        return {k for k in self.wanted.keys() & self.found.keys()
                if self.found[k].state != ACTIVE}


def plan_article(aid, row, markdown, groups, store):
    if not managed(row):
        return None
    digest = generate_content_hash(markdown)
    if not re.fullmatch("[0-9]+", aid) or row["content_hash"] != digest:
        raise ValueError(f"Invalid ID or local hash mismatch: {aid}")
    wanted = {}
    for i, text in enumerate(chunk_article(markdown), 1):
        suffix = sha256(text.encode("utf-8")).hexdigest()[:16]
        wanted[f"{aid}-part-{i:03d}-{suffix}.md"] = text
    if not wanted:
        raise ValueError("Empty chunk plan")
    return Delta(aid, digest, store, wanted, groups.get(aid, {}))


def apply_article(client, plan, row, *, delay=3):
    """Phase 4.4 hook. Never called by the preview CLI. Discard plan after use."""
    if not managed(row) or row["content_hash"] != plan.digest:
        raise ValueError("Stale local plan")
    store = plan.store
    for label, doc in plan.found.items():
        if (not label.startswith(plan.aid + "-part-") or doc.display_name != label
                or not doc.name.startswith(store + "/documents/")):
            raise ValueError("Unexpected remote document")
    if plan.obsolete and not row.get("uploaded_hash"):
        raise ValueError("Review conflicting remote version before first sync")
    for label in plan.obsolete:
        if plan.found[label].state != ACTIVE:
            raise ValueError(f"Review obsolete non-active document: {label}")
    for label in sorted(plan.waiting | plan.missing):
        if label in plan.found:
            name = plan.found[label].name
        else:
            name = upload_chunk(client, store, label, plan.wanted[label])
        doc = wait_for_document(client, name)
        if (doc.state != ACTIVE or doc.display_name != label or doc.name != name
                or not name.startswith(store + "/documents/")):
            raise RuntimeError(f"Unverified chunk: {label}")
        if label in plan.missing and delay:
            time.sleep(delay)
    # Only obsolete labels owned by this article, after replacements are ACTIVE.
    for label in sorted(plan.obsolete):
        client.file_search_stores.documents.delete(
            name=plan.found[label].name, config={"force": True}
        )
    row["uploaded_hash"] = plan.digest
    row.pop("sync_pending", None)
    return len(plan.missing), len(plan.obsolete)
