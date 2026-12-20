from assistant.vector_store import (
    get_client,
    get_or_create_store,
    get_store,
)


def main():
    """Create and verify a Gemini File Search Store."""

    print("\n===== GEMINI FILE SEARCH STORE =====")

    client = get_client()

    try:
        store = get_or_create_store(client)

        # Verify that the store exists
        verified_store = get_store(client, store.name)

        print("\n===== STORE INFORMATION =====")

        print(f"Store name: {verified_store.name}")

        print(
            f"Display name: "
            f"{verified_store.display_name}"
        )

        print(
            f"Active documents: "
            f"{verified_store.active_documents_count or 0}"
        )

        print(
            f"Pending documents: "
            f"{verified_store.pending_documents_count or 0}"
        )

        print(
            f"Failed documents: "
            f"{verified_store.failed_documents_count or 0}"
        )

        print(
            f"Size in bytes: "
            f"{verified_store.size_bytes or 0}"
        )

        print("\n===== ENV CONFIGURATION =====")

        print(f"GEMINI_STORE_NAME={verified_store.name}")

        print("\nStore verification successful!")

    finally:
        client.close()


if __name__ == "__main__":
    main()