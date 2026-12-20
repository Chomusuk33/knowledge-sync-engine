"""Upload the application chunks of one Markdown article to Gemini File Search."""
from hashlib import sha256
from io import BytesIO
import time

from assistant.chunker import chunk_article


def wait_for_document(client, name, timeout=180):
    deadline = time.monotonic() + timeout
    while True:
        doc = client.file_search_stores.documents.get(name=name)
        if doc.state == "STATE_ACTIVE":
            return doc
        if doc.state == "STATE_FAILED":
            raise RuntimeError(f"Indexing failed: {name}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Document still processing: {name}")
        time.sleep(3)


def upload_chunk(client, store_name, label, text):
    with BytesIO(text.encode("utf-8")) as stream:
        op = client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=store_name,
            file=stream,
            config={
                "display_name": label,
                "mime_type": "text/markdown",
                "chunking_config": {
                    "white_space_config": {
                        "max_tokens_per_chunk": 512,
                        "max_overlap_tokens": 0,
                    }
                },
            },
        )
    deadline = time.monotonic() + 180
    while not op.done:
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Upload still processing: {op.name}")
        time.sleep(3)
        op = client.operations.get(op)
    if op.error:
        raise RuntimeError(f"Upload failed for {label}: {op.error}")
    if not op.response or not op.response.document_name:
        raise RuntimeError(f"Missing document name for {label}. Check the store.")
    return op.response.document_name


def upload_article(client, store_name, path):
    markdown = path.read_text(encoding="utf-8")
    chunks = chunk_article(markdown)
    if not chunks:
        raise ValueError("No chunks to upload")
    prefix = path.name.split("-", 1)[0] + "-part-"
    parts = {}
    for index, text in enumerate(chunks, 1):
        digest = sha256(text.encode("utf-8")).hexdigest()[:16]
        parts[f"{prefix}{index:03d}-{digest}.md"] = text

    print(f"Source: {path.name} | Local chunks: {len(parts)}", flush=True)
    existing = {}
    for doc in client.file_search_stores.documents.list(parent=store_name):
        label = doc.display_name or ""
        if not label.startswith(prefix):
            continue
        if label not in parts or label in existing:
            raise RuntimeError(f"Different version or duplicate in store: {label}. "
                               "Review before uploading. No documents deleted.")
        existing[label] = doc.name

    new = reused = 0
    names = []
    try:
        for label, text in parts.items():
            found = label in existing
            print(f"{'Checking' if found else 'Uploading'} {label}", flush=True)
            name = existing[label] if found else upload_chunk(client, store_name, label, text)
            doc = wait_for_document(client, name)
            if doc.display_name != label or not doc.name.startswith(store_name + "/documents/"):
                raise RuntimeError(f"Unexpected document: {doc.name}")
            names.append(doc.name)
            if found:
                reused += 1
            else:
                new += 1
            print(f"STATE_ACTIVE | {doc.name}", flush=True)
    finally:
        print("\n===== UPLOAD REPORT =====")
        print("Source files selected: 1")
        print(f"Source files fully indexed: {int(len(names) == len(parts))}")
        print(f"Application chunks active: {len(names)}/{len(parts)}")
        print(f"Newly uploaded and active: {new}")
        print(f"Existing and active: {reused}")
        print(f"Unconfirmed chunks: {len(parts) - len(names)}")
    return names
