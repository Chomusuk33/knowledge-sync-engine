"""Upload only the YouTube guide to the existing store."""
import os

from assistant.vector_store import get_client, get_store
from assistant.uploader import upload_article
from scraper.storage import ARTICLES_DIR


def main():
    matches = list(ARTICLES_DIR.glob("360051014713-*.md"))
    if len(matches) != 1:
        raise ValueError(f"Expected one YouTube guide. Found {len(matches)}.")
    store_name = os.getenv("GEMINI_STORE_NAME", "").strip()
    if not store_name.startswith("fileSearchStores/"):
        raise ValueError("Check GEMINI_STORE_NAME in .env")
    client = get_client()
    try:
        store = get_store(client, store_name)
        print(f"Store: {store.name}")
        upload_article(client, store.name, matches[0])
    finally:
        client.close()


if __name__ == "__main__":
    main()
