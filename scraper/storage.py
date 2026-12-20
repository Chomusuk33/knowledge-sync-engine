from pathlib import Path

from scraper.converter import generate_slug


ARTICLES_DIR = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "articles"
)


def save_article(
    article: dict,
    markdown: str,
    output_dir: Path = ARTICLES_DIR
) -> Path:
    """
    Save a Markdown article to disk.
    """
    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    article_id = article["id"]
    slug = generate_slug(article["title"])

    filename = f"{article_id}-{slug}.md"

    file_path = output_dir / filename

    file_path.write_text(
        markdown,
        encoding="utf-8",
        newline="\n"
    )

    return file_path