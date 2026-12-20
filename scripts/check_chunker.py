from assistant.chunker import chunk_article, MAX_WORDS
from scraper.storage import ARTICLES_DIR


YOUTUBE_ARTICLE_ID = "360051014713"


def main():

    print("\n===== CHUNKING REPORT =====")

    files = sorted(ARTICLES_DIR.glob("*.md"))

    total_files = len(files)
    total_chunks = 0

    chunk_sizes = []
    issues = []

    youtube_chunks = []

    for file in files:

        try:
            markdown = file.read_text(encoding="utf-8")

            chunks = chunk_article(markdown)

            total_chunks += len(chunks)

            # Save YouTube chunks for preview
            if file.name.startswith(
                f"{YOUTUBE_ARTICLE_ID}-"
            ):
                youtube_chunks = chunks

            # Verify each chunk
            for index, chunk in enumerate(chunks, start=1):

                word_count = len(chunk.split())

                chunk_sizes.append(word_count)

                if word_count > MAX_WORDS:
                    issues.append(
                        f"Oversized chunk: {file.name} #{index}"
                    )

                if not chunk.startswith("# "):
                    issues.append(
                        f"Missing title: {file.name} #{index}"
                    )

                if "Article URL: https://" not in chunk:
                    issues.append(
                        f"Missing URL: {file.name} #{index}"
                    )

            # Verify that no body words were lost or duplicated
            original_body = markdown.strip().split(
                "\n\n", 2
            )[2]

            reconstructed_body = "\n".join(
                chunk.split("\n\n", 2)[2]
                for chunk in chunks
            )

            if original_body.split() != reconstructed_body.split():
                issues.append(
                    f"Content mismatch: {file.name}"
                )

        except (ValueError, OSError) as error:
            issues.append(f"{file.name}: {error}")

    if not files:
        issues.append("No Markdown files found.")

    if not youtube_chunks:
        issues.append("YouTube article not found.")

    print(f"Total files: {total_files}")
    print(f"Total chunks: {total_chunks}")
    print(f"Maximum allowed words: {MAX_WORDS}")

    if total_files:
        print(
            f"Average chunks per file: "
            f"{total_chunks / total_files:.2f}"
        )

    if chunk_sizes:
        print(f"Largest chunk: {max(chunk_sizes)} words")
        print(f"Smallest chunk: {min(chunk_sizes)} words")

        print(
            f"Average chunk size: "
            f"{sum(chunk_sizes) / len(chunk_sizes):.2f} words"
        )

    print("\n===== YOUTUBE ARTICLE =====")

    print(f"Total chunks: {len(youtube_chunks)}")

    for index, chunk in enumerate(youtube_chunks, start=1):

        print(
            f"\n--- Chunk {index} "
            f"({len(chunk.split())} words) ---"
        )

        print(chunk[:350])

    print("\n===== ISSUES =====")

    if issues:
        for issue in issues[:20]:
            print(issue)

        print(f"\nTotal issues: {len(issues)}")

        raise SystemExit(1)

    print("No issues detected.")


if __name__ == "__main__":
    main()