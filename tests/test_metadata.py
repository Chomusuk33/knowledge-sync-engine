from scraper.metadata import (
    generate_content_hash,
    detect_change,
    save_metadata,
    load_metadata,
    build_metadata,
)
import pytest

def test_hash_consistency():
    content = "OptiSigns documentation"

    hash_1 = generate_content_hash(content)
    hash_2 = generate_content_hash(content)

    assert hash_1 == hash_2
    assert len(hash_1) == 64


def test_detect_added():
    metadata = {}

    result = detect_change(
        "123",
        "new_hash",
        metadata
    )

    assert result == "added"


def test_detect_updated():
    metadata = {
        "123": {
            "content_hash": generate_content_hash(
                "Old article content"
            )
        }
    }

    new_hash = generate_content_hash(
        "Updated article content"
    )

    result = detect_change(
        "123",
        new_hash,
        metadata
    )

    assert result == "updated"


def test_detect_skipped():
    content_hash = generate_content_hash(
        "Same article content"
    )

    metadata = {
        "123": {
            "content_hash": content_hash
        }
    }

    result = detect_change(
        "123",
        content_hash,
        metadata
    )

    assert result == "skipped"


def test_save_and_load_metadata(tmp_path):
    file_path = tmp_path / "metadata.json"

    metadata = {
        "123": {
            "title": "Test Article",
            "content_hash": "abc123"
        }
    }

    save_metadata(metadata, file_path)

    result = load_metadata(file_path)

    assert file_path.exists()
    assert result == metadata


def test_preserve_upload_state():
    article = {
        "id": 123,
        "title": "Test Article",
        "html_url": "https://example.com/123",
        "updated_at": "2026-12-20T00:00:00Z"
    }

    existing = {
        "uploaded_hash": "old_hash",
        "remote_id": "remote_123"
    }

    result = build_metadata(
        article,
        "new_hash",
        "123-test-article.md",
        existing
    )

    assert result["content_hash"] == "new_hash"
    assert result["uploaded_hash"] == "old_hash"
    assert result["remote_id"] == "remote_123"

def test_load_missing_metadata(tmp_path):
    """Return an empty dictionary on first run."""

    file_path = tmp_path / "metadata.json"

    result = load_metadata(file_path)

    assert result == {}


def test_invalid_metadata_format(tmp_path):
    """Reject metadata with an invalid structure."""

    file_path = tmp_path / "metadata.json"

    file_path.write_text(
        '["invalid", "metadata"]',
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_metadata(file_path)