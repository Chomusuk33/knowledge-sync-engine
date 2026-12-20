
from pathlib import Path

from bs4 import BeautifulSoup

from scraper.fetcher import fetch_articles
from scraper.converter import clean_html


def main():
    articles = fetch_articles(limit=1)

    article = articles[0]

    original_html = article["body"]
    cleaned_html = clean_html(original_html)

    original_soup = BeautifulSoup(
        original_html, "html.parser"
    )

    cleaned_soup = BeautifulSoup(
        cleaned_html, "html.parser"
    )

    print("===== ARTICLE =====")
    print(f"Title: {article['title']}")

    print("\n===== ORIGINAL HTML =====")
    print(original_html[:1000])

    print("\n===== CLEANED HTML =====")
    print(cleaned_html[:1000])

    print("\n===== CLEANING STATISTICS =====")
    print(f"Original length: {len(original_html)}")
    print(f"Cleaned length: {len(cleaned_html)}")

    reduction = (
        1 - len(cleaned_html) / len(original_html)
    ) * 100

    print(f"Size reduction: {reduction:.2f}%")

    print("\n===== STRUCTURE CHECK =====")

    for tag in [
        "h1", "h2", "h3", "h4", "h5", "h6",
        "a", "img", "pre", "code", "table"
    ]:
        before = len(original_soup.find_all(tag))
        after = len(cleaned_soup.find_all(tag))

        print(f"{tag}: {before} -> {after}")

    print("\n===== VALIDATION =====")

    assert not cleaned_soup.find(
        ["script", "style", "nav", "footer"]
    )

    assert not cleaned_soup.find(
        attrs={"style": True}
    )

    original_links = [
        tag.get("href")
        for tag in original_soup.find_all("a")
    ]

    cleaned_links = [
        tag.get("href")
        for tag in cleaned_soup.find_all("a")
    ]

    assert original_links == cleaned_links

    assert original_soup.get_text(
        " ", strip=True
    ) == cleaned_soup.get_text(
        " ", strip=True
    )

    print("All validation checks passed!")

    output_dir = Path("data/debug")
    output_dir.mkdir(parents=True, exist_ok=True)

    (output_dir / "original.html").write_text(
        original_html, encoding="utf-8"
    )

    (output_dir / "cleaned.html").write_text(
        cleaned_html, encoding="utf-8"
    )

    print("\nDebug files saved to data/debug/")


if __name__ == "__main__":
    main()
