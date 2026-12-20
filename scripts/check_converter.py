import logging

from scraper.fetcher import fetch_articles
from scraper.converter import convert_article
from scraper.storage import save_article


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s - %(message)s"
    )

    articles = fetch_articles(limit=30)

    saved = 0
    failed = 0

    saved_paths = set()

    for index, article in enumerate(articles, start=1):
        try:
            markdown = convert_article(article)

            file_path = save_article(
                article,
                markdown
            )

            saved_paths.add(file_path)
            saved += 1

            print(
                f"[{index}/{len(articles)}] "
                f"Saved: {file_path.name}"
            )

            if index == 1:
                print("\n===== MARKDOWN PREVIEW =====")
                print(markdown[:2000])
                print("============================\n")

        except Exception:
            failed += 1

            logging.exception(
                "Failed to convert article %s",
                article.get("id")
            )

    print("\n===== CONVERSION SUMMARY =====")
    print(f"Fetched articles: {len(articles)}")
    print(f"Saved articles: {saved}")
    print(f"Unique files: {len(saved_paths)}")
    print(f"Failed articles: {failed}")

    if failed or len(saved_paths) < 30:
        raise SystemExit(1)

    print("Conversion completed successfully!")


if __name__ == "__main__":
    main()