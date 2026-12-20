"""Run the daily job once. Use --dry-run before the first write. Single writer."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import time
import logging
import os
from pathlib import Path

from assistant.delta import apply_article, inventory, managed, plan_article, stage_article
from assistant.vector_store import get_client
from scraper.converter import convert_article, generate_slug
from scraper.fetcher import fetch_articles
from scraper.metadata import load_metadata, save_metadata

DATA = Path(__file__).resolve().parent / "data"
log = logging.getLogger("optibot")


def prepare(articles, records, stats):
    texts, renamed = {}, []
    for article in articles:
        aid = str(article["id"])
        if not aid.isdecimal() or aid in texts:
            raise ValueError(f"Invalid or duplicate article ID: {aid}")
        text = convert_article(article)
        filename = f"{aid}-{generate_slug(article['title'])}.md"
        old = records.get(aid, {}).get("filename")
        status = stage_article(article, text, filename, records)
        stats[status] += 1
        texts[aid] = text
        if old and old != filename:
            if Path(old).name != old or not old.startswith(aid + "-") or not old.endswith(".md"):
                raise ValueError(f"Invalid previous filename for {aid}")
            renamed.append(old)
        if status != "skipped":
            log.info("%s article=%s managed=%s", status, aid, managed(records[aid]))
    return texts, renamed


def checkpoint(folder, records, texts, renamed):
    articles = folder / "articles"
    articles.mkdir(parents=True, exist_ok=True)
    for aid, text in texts.items():
        path = articles / records[aid]["filename"]
        payload = text.encode("utf-8")
        if not path.exists() or path.read_bytes() != payload:
            temp = path.with_suffix(".md.tmp")
            temp.write_bytes(payload)
            temp.replace(path)
    save_metadata(records, folder / "metadata.json")
    for old in renamed:
        (articles / old).unlink(missing_ok=True)


def run(folder, store, dry_run, max_uploads, delay, stats, *, require_no_delta=False):
    stats["stage"] = "baseline"
    path = folder / "metadata.json"
    records = load_metadata(path)
    if not records or not any(managed(r) for r in records.values()):
        raise ValueError("Missing synchronized baseline. Restore persistent data/ from Phase 4.2.")
    if not store.startswith("fileSearchStores/") or store.count("/") != 1:
        raise ValueError("Check GEMINI_STORE_NAME")
    stats["stage"] = "zendesk"
    articles = fetch_articles(limit=None)
    stats["fetched"] = len(articles)
    if not articles:
        raise ValueError("Zendesk returned no articles")
    stats["stage"] = "convert"
    texts, renamed = prepare(articles, records, stats)
    ids = {aid for aid, row in records.items() if managed(row)}
    stats["managed"] = len(ids)
    stats["outside"] = len(records) - len(ids)
    if ids - texts.keys():
        raise ValueError(f"Managed articles missing from feed: {sorted(ids - texts.keys())[:5]}")
    stats["stage"] = "gemini_client"
    client = get_client()
    try:
        stats["stage"] = "store_inventory"
        groups = inventory(client, store)
        if groups.keys() - ids:
            raise ValueError("Remote article IDs outside managed scope. Check store and metadata.")
        stats["stage"] = "delta_plan"
        plans = []
        for aid in sorted(ids):
            row = records[aid]
            plan = plan_article(aid, row, texts[aid], groups, store)
            stats["expected"] += len(plan.wanted)
            if (not plan.missing and not plan.obsolete and not plan.waiting
                    and row.get("uploaded_hash") == plan.digest and not row.get("sync_pending")):
                stats["remote_skipped"] += 1
                continue
            plans.append(plan)
            stats["planned_uploads"] += len(plan.missing)
            stats["planned_deletes"] += len(plan.obsolete)
            stats["waiting"] += len(plan.waiting)
            log.info("article=%s upload=%d delete=%d waiting=%d", aid, len(plan.missing),
                     len(plan.obsolete), len(plan.waiting))
        if stats["planned_uploads"] > max_uploads:
            log.warning("Plan exceeds upload cap of %d chunks", max_uploads)
            if not dry_run:
                raise ValueError("No changes applied. Review --dry-run before increasing --max-uploads.")
        if require_no_delta and plans:
            raise ValueError("Remote sync required. Run --dry-run and review the plan.")
        if dry_run:
            return
        # Save pending articles before any remote mutation. On retry, re-list the store.
        stats["stage"] = "local_checkpoint"
        checkpoint(folder, records, texts, renamed)
        for plan in plans:
            stats["article_id"] = plan.aid
            stats["stage"] = "sync_article"
            log.info("Syncing article=%s", plan.aid)
            uploaded, removed = apply_article(client, plan, records[plan.aid], delay=delay)
            stats["uploaded"] += uploaded
            stats["deleted"] += removed
            stats["stage"] = "save_metadata"
            save_metadata(records, path)
            stats["completed"] += 1
    finally:
        client.close()


def describe_error(exc, stats):
    code = getattr(exc, "code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    if not isinstance(code, int):
        code = None
    hints = {
        429: "Quota or rate limit. Check limits and retry only when available.",
        503: "Service unavailable. Wait, then check --dry-run.",
        403: "Check access to the configured project and store.",
        404: "Check the requested resource and store name.",
    }
    hint = hints.get(code, "Review the failed stage and run --dry-run before retrying.")
    if stats["stage"] == "delta_plan" and isinstance(exc, ValueError):
        hint = "Check planned changes, --require-no-delta and --max-uploads using --dry-run."
    if isinstance(exc, TimeoutError):
        hint = "Operation timed out. Check remote state before retrying."
    if isinstance(exc, ValueError) and stats["stage"] == "baseline":
        hint = "Check the Phase 4.2 metadata baseline and GEMINI_STORE_NAME."
    # Avoid copying SDK exceptions, headers or source text into shareable logs.
    return dict(stage=stats["stage"], article_id=stats.get("article_id"),
                type=type(exc).__name__, http_code=code, hint=hint)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Read source and store; write logs only")
    mode.add_argument("--require-no-delta", action="store_true",
                      help="Run normally only if no article needs remote sync")
    parser.add_argument("--max-uploads", type=int, default=10)
    parser.add_argument("--delay", type=float, default=3)
    args = parser.parse_args()
    if args.max_uploads < 0 or not 0 <= args.delay <= 3600:
        parser.error("Invalid upload cap or delay")
    folder = DATA / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    start = datetime.now(timezone.utc)
    tick = time.monotonic()
    stamp = start.strftime("%Y%m%dT%H%M%S%fZ")
    logfile = folder / f"pipeline-{stamp}.log"
    target = folder / ("last-preview.json" if args.dry_run else "last-run.json")
    handlers = [logging.StreamHandler(), logging.FileHandler(logfile, encoding="utf-8")]
    log.setLevel(logging.INFO)
    log.propagate = False
    for handler in handlers:
        fmt = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
        fmt.converter = time.gmtime
        handler.setFormatter(fmt)
        log.addHandler(handler)
    stats = Counter()
    stats["stage"] = "startup"
    error = None
    mode_name = "DRY_RUN" if args.dry_run else ("GUARDED_APPLY" if args.require_no_delta else "APPLY")
    log.info("Mode=%s log=%s", mode_name, logfile.name)
    try:
        try:
            run(DATA, os.getenv("GEMINI_STORE_NAME", "").strip(), args.dry_run,
                args.max_uploads, args.delay, stats, require_no_delta=args.require_no_delta)
        except (Exception, KeyboardInterrupt) as exc:
            error = describe_error(exc, stats)
            log.error("Stopped: %s. Counts may be partial.", error)
        status = "FAILED" if error else ("PREVIEW" if args.dry_run else "SUCCESS")
        fields = ("fetched added updated skipped managed outside expected remote_skipped "
                  "planned_uploads planned_deletes waiting completed uploaded deleted").split()
        report = dict(started_utc=start.isoformat(), duration_seconds=round(time.monotonic()-tick, 2),
                      mode=mode_name, status=status, exit_code=int(bool(error)), log=logfile.name,
                      counts_partial=bool(error), error=error)
        report.update({key: stats[key] for key in fields})
        try:
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            tmp.replace(target)
        except OSError:
            log.error("FAILED: cannot save %s. Earlier report may be stale.", target.name)
            return 1
        log.info("Fetched=%d added=%d updated=%d skipped=%d",
                 stats["fetched"], stats["added"], stats["updated"], stats["skipped"])
        log.info("Managed=%d outside=%d expected_chunks=%d remote_skipped=%d",
                 stats["managed"], stats["outside"], stats["expected"], stats["remote_skipped"])
        log.info("Plan: uploads=%d deletes=%d waiting=%d",
                 stats["planned_uploads"], stats["planned_deletes"], stats["waiting"])
        log.info("Completed syncs=%d uploaded_chunks=%d deleted_chunks=%d",
                 stats["completed"], stats["uploaded"], stats["deleted"])
        log.info("Status=%s exit_code=%d duration=%.2fs report=%s",
                 status, report["exit_code"], report["duration_seconds"], target.name)
        return report["exit_code"]
    finally:
        for handler in handlers:
            log.removeHandler(handler)
            handler.close()


if __name__ == "__main__":
    raise SystemExit(main())
