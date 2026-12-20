import re

from scraper.storage import ARTICLES_DIR
from scraper.metadata import (
    load_metadata,
    generate_content_hash,
)


def main():
    files = sorted(ARTICLES_DIR.glob("*.md"))
    metadata = load_metadata()

    stats = {
        "total_files": len(files),
        "empty_files": 0,
        "missing_title": 0,
        "missing_url": 0,
        "remaining_placeholders": 0,
        "unwanted_html": 0,
        "code_blocks": 0,
        "tables": 0,
        "images": 0,
        "youtube_articles": 0,
        "missing_metadata": 0,
        "hash_mismatch": 0,
        "missing_files": 0,
    }

    issues = []

    for file in files:
        content = file.read_text(encoding="utf-8")

        article_id = file.name.split("-", 1)[0]

        def report_issue(key):
            stats[key] += 1
            issues.append(f"{key}: {file.name}")

        if not content.strip():
            report_issue("empty_files")

        if not content.startswith("# "):
            report_issue("missing_title")

        if not re.search(
            r"^Article URL: https://support\.optisigns\.com/",
            content,
            re.MULTILINE
        ):
            report_issue("missing_url")

        if re.search(
            r"ANCHOR[a-f0-9]{32}END",
            content
        ):
            report_issue("remaining_placeholders")

        # Exclude fenced code blocks from HTML checks
        text_only = re.sub(
            r"```.*?```",
            "",
            content,
            flags=re.DOTALL
        )

        if re.search(
            r"<(script|style|nav|footer)\b",
            text_only,
            re.IGNORECASE
        ):
            report_issue("unwanted_html")

        if "```" in content:
            stats["code_blocks"] += 1

        if re.search(r"^\|.*\|", content, re.MULTILINE):
            stats["tables"] += 1

        if "![" in content:
            stats["images"] += 1

        if "youtube" in file.name.lower():
            stats["youtube_articles"] += 1

        record = metadata.get(article_id)

        if record is None:
            report_issue("missing_metadata")

        elif record["content_hash"] != generate_content_hash(
            content
        ):
            report_issue("hash_mismatch")

    for record in metadata.values():
        path = ARTICLES_DIR / record["filename"]

        if not path.is_file():
            stats["missing_files"] += 1
            issues.append(
                f"missing_files: {record['filename']}"
            )

    print("\n===== DATA QUALITY REPORT =====")

    for key, value in stats.items():
        print(f"{key}: {value}")

    print(f"metadata_records: {len(metadata)}")

    print("\n===== ISSUES =====")

    if issues:
        for issue in issues[:30]:
            print(issue)

        print(f"\nTotal issues: {len(issues)}")

    else:
        print("No issues detected.")

    print("\n===== YOUTUBE ARTICLES =====")

    for file in files:
        if "youtube" in file.name.lower():
            print(file.name)

    if issues or len(files) < 30:
        raise SystemExit(1)


if __name__ == "__main__":
    main()