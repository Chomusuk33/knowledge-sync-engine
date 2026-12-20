"""Initial import only. Reconcile against Gemini before every sequential run."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import logging
import os
import time

from assistant.chunker import chunk_article
from assistant.uploader import upload_chunk, wait_for_document
from assistant.vector_store import get_client
from scraper.storage import ARTICLES_DIR

log = logging.getLogger("optibot.import")
YOUTUBE = "360051014713"


def make_plan(folder, target):
    paths = sorted(folder.glob("*.md"),
                   key=lambda p: (not p.name.startswith(YOUTUBE + "-"), p.name))
    if not paths or not paths[0].name.startswith(YOUTUBE + "-"):
        raise ValueError("YouTube guide missing")
    if target is not None and not 1 <= target <= len(paths):
        raise ValueError(f"Choose --target from 1 to {len(paths)}")
    plan = {}
    for path in paths[:target]:
        aid = path.name.split("-", 1)[0]
        if not aid.isdigit() or aid in plan:
            raise ValueError(f"Invalid or duplicate article ID: {path.name}")
        chunks = chunk_article(path.read_text(encoding="utf-8"))
        if not chunks:
            raise ValueError(f"Empty article: {path.name}")
        plan[aid] = {}
        for i, text in enumerate(chunks, 1):
            digest = sha256(text.encode("utf-8")).hexdigest()[:16]
            plan[aid][f"{aid}-part-{i:03d}-{digest}.md"] = text
    return plan


def run(client, store, plan, mode, delay):
    expected = {label for parts in plan.values() for label in parts}
    existing = {}
    active = set()
    new = 0
    current = "store inventory"
    try:
        for doc in client.file_search_stores.documents.list(parent=store):
            label = doc.display_name or ""
            aid = label.partition("-part-")[0]
            if aid not in plan:
                continue
            if label not in expected or label in existing:
                raise ValueError(f"Duplicate or different version: {label}. Review store.")
            existing[label] = doc
            if doc.state == "STATE_ACTIVE":
                active.add(label)
        log.info("Already active=%d | Missing=%d | Other states=%d",
                 len(active), len(expected - existing.keys()), len(existing)-len(active))
        if mode == "verify":
            return 0 if active == expected else 1

        for aid, parts in plan.items():
            for label, text in parts.items():
                current = label
                if label in active:
                    continue
                if label in existing:
                    name = existing[label].name
                else:
                    log.info("Uploading %s", label)
                    name = upload_chunk(client, store, label, text)
                doc = wait_for_document(client, name)
                if doc.display_name != label or not doc.name.startswith(store + "/documents/"):
                    raise ValueError(f"Unexpected document: {doc.name}")
                active.add(label)
                new += int(label not in existing)
                log.info("STATE_ACTIVE %s %s", label, doc.name)
                if label not in existing and active != expected:
                    time.sleep(delay)
            log.info("Article %s ready | chunks=%d", aid, len(parts))
        return 0
    except Exception as exc:
        log.error("Stopped at %s | %s | code=%s", current, type(exc).__name__,
                  getattr(exc, "code", "n/a"))
        raise
    finally:
        ready = sum(set(parts) <= active for parts in plan.values())
        log.info("Source files fully indexed: %d/%d", ready, len(plan))
        log.info("Application chunks active: %d/%d", len(active), len(expected))
        log.info("Newly uploaded and active: %d", new)
        log.info("Existing and active: %d", len(active)-new)
        log.info("Unconfirmed chunks: %d", len(expected-active))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--target", type=int, help="Cumulative source file count, default 30")
    size.add_argument("--all", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--upload", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--delay", type=float, default=3.0)
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("Delay must be nonnegative")
    target = None if args.all else (30 if args.target is None else args.target)
    action = "upload" if args.upload else "verify" if args.verify else "plan"
    folder = ARTICLES_DIR.parent / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / f"{action}-{stamp}.log"
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(path, encoding="utf-8")])
    log.setLevel(logging.INFO)
    log.info("Mode=%s | Log=%s", action, path)
    plan = make_plan(ARTICLES_DIR, target)
    log.info("Selected files=%d | Local chunks=%d", len(plan), sum(map(len, plan.values())))
    if action == "plan":
        log.info("Local only. No API requests.")
        return 0
    store = os.getenv("GEMINI_STORE_NAME", "").strip()
    if not store.startswith("fileSearchStores/"):
        parser.error("Check GEMINI_STORE_NAME in .env")
    log.info("Store=%s", store)
    client = get_client()
    try:
        return run(client, store, plan, action, args.delay)
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
