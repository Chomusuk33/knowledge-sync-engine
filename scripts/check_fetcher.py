
import logging

from scraper.fetcher import fetch_articles


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s - %(message)s"
    )

    articles = fetch_articles(limit=60)

    print("\n===== FETCH RESULTS =====")
    print(f"Total articles: {len(articles)}")

    unique_ids = {article["id"] for article in articles}

    print(f"Unique articles: {len(unique_ids)}")
    print(f"Duplicate articles: {len(articles) - len(unique_ids)}")

    print("\nFirst 5 articles:")

    for article in articles[:5]:
        print(f"\nID: {article['id']}")
        print(f"Title: {article['title']}")
        print(f"URL: {article['html_url']}")
        print(f"Updated at: {article['updated_at']}")

    first_article = articles[0]

    print("\n===== HTML BODY PREVIEW =====")
    print(first_article.get("body", "")[:1000])


if __name__ == "__main__":
    main()
