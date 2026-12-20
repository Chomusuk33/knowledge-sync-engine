import logging

from scraper.fetcher import fetch_articles
from scraper.converter import convert_article
from scraper.storage import save_article, ARTICLES_DIR

from scraper.metadata import (
    generate_content_hash,
    load_metadata,
    save_metadata,
    detect_change,
    build_metadata,
)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s - %(message)s"
    )

    articles = fetch_articles(limit=None)

    metadata = load_metadata()

    stats = {
        "added": 0,
        "updated": 0,
        "skipped": 0,
        "failed": 0
    }

    for article in articles:
        article_id = str(article["id"])

        try:
            markdown = convert_article(article)

            content_hash = generate_content_hash(
                markdown
            )

            existing = metadata.get(article_id)

            status = detect_change(
                article_id,
                content_hash,
                metadata
            )

            if status == "skipped":
                file_path = ARTICLES_DIR / existing["filename"]

                if not file_path.exists():
                    file_path = save_article(
                        article,
                        markdown
                    )

                    logging.info(
                        "Restored missing file: %s",
                        file_path.name
                    )

            else:
                file_path = save_article(
                    article,
                    markdown
                )

                # Remove an outdated filename after a title change
                if existing:
                    old_name = existing.get("filename")

                    if (
                        old_name
                        and old_name != file_path.name
                    ):
                        old_path = ARTICLES_DIR / old_name

                        if (
                            old_path.parent == ARTICLES_DIR
                            and old_name.startswith(
                                f"{article_id}-"
                            )
                            and old_path.suffix == ".md"
                        ):
                            old_path.unlink(missing_ok=True)

            metadata[article_id] = build_metadata(
                article=article,
                content_hash=content_hash,
                filename=file_path.name,
                existing=existing
            )

            stats[status] += 1

            logging.info(
                "[%s] %s",
                status.upper(),
                article["title"]
            )

        except Exception:
            stats["failed"] += 1

            logging.exception(
                "Failed to process article %s",
                article_id
            )

    save_metadata(metadata)

    pending_uploads = sum(
        1
        for item in metadata.values()
        if item["content_hash"] != item.get("uploaded_hash")
    )

    print("\n===== METADATA SUMMARY =====")

    print(f"Fetched: {len(articles)}")
    print(f"Added: {stats['added']}")
    print(f"Updated: {stats['updated']}")
    print(f"Skipped: {stats['skipped']}")
    print(f"Failed: {stats['failed']}")
    print(f"Pending uploads: {pending_uploads}")
    print(f"Total metadata records: {len(metadata)}")

    if stats["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()