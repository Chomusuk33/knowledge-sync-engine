import hashlib
import json
from pathlib import Path


METADATA_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "metadata.json"
)


def generate_content_hash(content: str) -> str:
    """Generate a SHA-256 hash from Markdown content."""

    return hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()


def load_metadata(
    path: Path = METADATA_PATH
) -> dict:
    """Load existing article metadata."""

    if not path.exists():
        return {}

    with path.open("r", encoding="utf-8") as file:
        metadata = json.load(file)

    if not isinstance(metadata, dict):
        raise ValueError("Invalid metadata format")

    return metadata


def save_metadata(
    metadata: dict,
    path: Path = METADATA_PATH
) -> None:
    """Save metadata using an atomic file replacement."""

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = path.with_suffix(".tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(
            metadata,
            file,
            ensure_ascii=False,
            indent=2
        )

    temp_path.replace(path)


def detect_change(
    article_id: str,
    content_hash: str,
    metadata: dict
) -> str:
    """Classify an article as added, updated or skipped."""

    existing = metadata.get(article_id)

    if existing is None:
        return "added"

    if existing.get("content_hash") != content_hash:
        return "updated"

    return "skipped"


def build_metadata(
    article: dict,
    content_hash: str,
    filename: str,
    existing: dict | None = None
) -> dict:
    """Build metadata while preserving upload state."""

    existing = existing or {}

    return {
        "title": article["title"],
        "url": article["html_url"],
        "updated_at": article["updated_at"],
        "content_hash": content_hash,
        "filename": filename,
        "uploaded_hash": existing.get("uploaded_hash"),
        "remote_id": existing.get("remote_id"),
    }