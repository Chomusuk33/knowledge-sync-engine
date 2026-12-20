"""Run one live query and check retrieval evidence and citations."""
import os
import re
import sys

from assistant.chatbot import ask
from assistant.vector_store import get_client
from scraper.storage import ARTICLES_DIR

QUESTION = "How do I add a YouTube video?"
ARTICLE_ID = "360051014713"


def check(response, expected_url):
    if not response.candidates or not response.text:
        raise RuntimeError("No answer returned. Check model access and response status.")
    answer = response.text
    print("\n===== ORIGINAL ANSWER =====\n" + answer)
    metadata = response.candidates[0].grounding_metadata
    chunks = metadata.grounding_chunks or [] if metadata else []
    supports = metadata.grounding_supports or [] if metadata else []
    matched = set()
    retrieved = 0
    print("\n===== FILE SEARCH EVIDENCE =====")
    for i, chunk in enumerate(chunks):
        ctx = chunk.retrieved_context
        if not ctx:
            continue
        retrieved += 1
        title, text, uri = ctx.title or "", ctx.text or "", ctx.uri or ""
        if (expected_url in text or expected_url == uri
                or title.startswith(ARTICLE_ID + "-part-")
                or f"/documents/{ARTICLE_ID}part" in uri):
            matched.add(i)
        print(f"[{i}] {title or uri or '(no title)'}")
        print("    " + " ".join(text.split())[:160])

    linked = {i for s in supports for i in (s.grounding_chunk_indices or [])}
    print(f"Retrieved contexts: {retrieved}")
    print(f"YouTube contexts: {len(matched)}")
    print(f"YouTube contexts referenced by grounding supports: {len(matched & linked)}")

    # Inspect the model's own answer. Never append or repair a citation.
    lines = [line for line in answer.splitlines() if "Article URL:" in line]
    urls = re.findall(r'https?://[^\s<>()\[\]*`"]+', "\n".join(lines))
    urls = {u.rstrip(".,;:") for u in urls}
    bullets = len(re.findall(r"(?m)^\s*(?:[-+*•]|\d+[.)])\s+", answer))
    print(f"Citation lines: {len(lines)} | List items: {bullets}")
    print(f"Expected URL (local reference only): {expected_url}")
    issues = []
    if not matched:
        issues.append("No verifiable YouTube context in grounding metadata.")
    if supports and not matched & linked:
        issues.append("Grounding supports do not reference the YouTube contexts.")
    if not supports:
        print("Note: no segment-level grounding supports returned. Review manually.")
    if not 1 <= len(lines) <= 3 or urls != {expected_url}:
        issues.append("Check Article URL lines against the original Markdown.")
    if bullets > 5:
        issues.append("More than five list items.")
    if issues:
        raise SystemExit("\nREVIEW: " + " ".join(issues))
    print("Source and format checks passed. Review the instructions for accuracy.")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    store_name = os.getenv("GEMINI_STORE_NAME", "").strip()
    if not store_name.startswith("fileSearchStores/"):
        raise ValueError("Check GEMINI_STORE_NAME in .env")
    files = list(ARTICLES_DIR.glob(f"{ARTICLE_ID}-*.md"))
    if len(files) != 1:
        raise ValueError("Expected one local YouTube article.")
    header = files[0].read_text(encoding="utf-8").split("\n\n", 2)[1]
    if not header.startswith("Article URL: https://support.optisigns.com/"):
        raise ValueError("Invalid source header.")
    expected_url = header.removeprefix("Article URL: ").strip()
    print(f"Store: {store_name}\nQuestion: {QUESTION}")
    client = get_client()
    try:
        response = ask(client, store_name, QUESTION)
        check(response, expected_url)
    finally:
        client.close()


if __name__ == "__main__":
    main()
