import os

from dotenv import load_dotenv
from google import genai


load_dotenv()


STORE_DISPLAY_NAME = "optibot-knowledge-base"
EMBEDDING_MODEL = "models/gemini-embedding-2"


def get_client():
    """Create a Gemini API client from environment variables."""

    api_key = (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("API_KEY", "").strip()
    )

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY or API_KEY is missing!"
        )

    return genai.Client(api_key=api_key)

def create_store(client):
    """Create a Gemini File Search Store."""

    store = client.file_search_stores.create(
        config={
            "display_name": STORE_DISPLAY_NAME,
            "embedding_model": EMBEDDING_MODEL,
        }
    )

    return store


def get_store(client, store_name):
    """Retrieve an existing File Search Store."""

    return client.file_search_stores.get(
        name=store_name
    )


def find_store(client):
    """Find an existing store by display name."""

    for store in client.file_search_stores.list():
        if store.display_name == STORE_DISPLAY_NAME:
            return store

    return None


def get_or_create_store(client):
    """Reuse an existing store or create a new one."""

    store_name = os.getenv("GEMINI_STORE_NAME", "").strip()

    # 1. Use the configured store
    if store_name:
        store = get_store(client, store_name)

        print("Using configured File Search Store.")

        return store

    # 2. Check for an existing store
    store = find_store(client)

    if store:
        print("Existing File Search Store found.")

        return store

    # 3. Create a new store
    store = create_store(client)

    print("New File Search Store created.")

    return store