import re


MAX_WORDS = 450


def chunk_article(markdown: str) -> list[str]:
    """
    Split a Markdown article into smaller chunks.

    Strategy:
    - Maximum 450 words per chunk.
    - Prefer paragraph boundaries.
    - Preserve article title and source URL.
    - No overlapping content.
    """

    # 1. Normalize line endings
    text = markdown.replace("\r\n", "\n").strip()

    # 2. Extract title, source URL and article body
    parts = text.split("\n\n", 2)

    if len(parts) != 3:
        raise ValueError("Expected title, Article URL and body")

    title, source, body = parts

    # 3. Validate article header
    if not title.startswith("# ") or not source.startswith(
        "Article URL: https://"
    ):
        raise ValueError("Invalid article header")

    # 4. Calculate available words for article content
    header = f"{title}\n\n{source}\n\n"

    budget = MAX_WORDS - len(header.split())

    if budget < 1 or not body.strip():
        raise ValueError("Header too long or empty body")

    chunks = []

    rest = body.strip()

    # 5. Split article content
    while rest:

        words = list(re.finditer(r"\S+", rest))

        end = len(rest)

        if len(words) > budget:

            # Find the maximum allowed word boundary
            limit = words[budget].start()

            # Prefer the last complete paragraph
            boundary = rest.rfind("\n\n", 0, limit)

            end = boundary if boundary > 0 else limit

        # 6. Preserve title and URL in every chunk
        chunk = header + rest[:end].rstrip() + "\n"

        chunks.append(chunk)

        # 7. Continue with the remaining content
        rest = rest[end:].lstrip()

    return chunks