from scraper.storage import save_article


def test_save_markdown(tmp_path):
    """Verify Markdown file creation and content."""

    article = {
        "id": 123,
        "title": "How to Add YouTube Video"
    }

    markdown = (
        "# How to Add YouTube Video\n\n"
        "Article URL: https://example.com/123\n\n"
        "Test content.\n"
    )

    file_path = save_article(
        article,
        markdown,
        output_dir=tmp_path
    )

    assert file_path.exists()
    assert file_path.is_file()

    assert file_path.name == (
        "123-how-to-add-youtube-video.md"
    )

    assert file_path.read_text(
        encoding="utf-8"
    ) == markdown


def test_create_missing_directory(tmp_path):
    """Verify automatic directory creation."""

    output_dir = tmp_path / "data" / "articles"

    article = {
        "id": 456,
        "title": "Test Article"
    }

    assert not output_dir.exists()

    file_path = save_article(
        article,
        "# Test Article",
        output_dir=output_dir
    )

    assert output_dir.exists()
    assert file_path.exists()


def test_overwrite_existing_article(tmp_path):
    """Verify that updated content replaces old content."""

    article = {
        "id": 789,
        "title": "Updated Article"
    }

    first_path = save_article(
        article,
        "Original content",
        output_dir=tmp_path
    )

    second_path = save_article(
        article,
        "Updated content",
        output_dir=tmp_path
    )

    assert first_path == second_path

    assert second_path.read_text(
        encoding="utf-8"
    ) == "Updated content"

    assert len(list(tmp_path.glob("*.md"))) == 1


def test_unicode_content(tmp_path):
    """Verify UTF-8 encoding support."""

    article = {
        "id": 999,
        "title": "Unicode Test"
    }

    markdown = (
        "# OptiSigns\n\n"
        "Hướng dẫn sử dụng màn hình.\n"
        "日本語テスト\n"
        "안녕하세요"
    )

    file_path = save_article(
        article,
        markdown,
        output_dir=tmp_path
    )

    assert file_path.read_text(
        encoding="utf-8"
    ) == markdown


def test_same_title_different_ids(tmp_path):
    """Verify that articles with identical titles do not collide."""

    article_1 = {
        "id": 101,
        "title": "Setup Guide"
    }

    article_2 = {
        "id": 102,
        "title": "Setup Guide"
    }

    path_1 = save_article(
        article_1,
        "Content A",
        output_dir=tmp_path
    )

    path_2 = save_article(
        article_2,
        "Content B",
        output_dir=tmp_path
    )

    assert path_1 != path_2
    assert path_1.exists()
    assert path_2.exists()

    assert len(list(tmp_path.glob("*.md"))) == 2