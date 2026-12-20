import pytest

from scraper.converter import (
    clean_html,
    html_to_markdown,
    generate_slug,
    convert_article,
)


def test_remove_unwanted_html():
    html = """
    <script>alert('test')</script>
    <style>body {color: red;}</style>
    <nav>Navigation</nav>
    <p style="color:red">Hello World</p>
    """

    result = clean_html(html)

    assert "<script" not in result
    assert "<style" not in result
    assert "<nav" not in result
    assert "style=" not in result
    assert "Navigation" not in result
    assert "Hello World" in result


def test_preserve_headings():
    html = """
    <h1>Heading One</h1>
    <h2>Heading Two</h2>
    <h3>Heading Three</h3>
    """

    result = html_to_markdown(clean_html(html))

    assert "# Heading One" in result.splitlines()
    assert "## Heading Two" in result.splitlines()
    assert "### Heading Three" in result.splitlines()


def test_preserve_relative_links():
    html = '<a href="/hc/en-us/articles/123">Read more</a>'

    result = html_to_markdown(clean_html(html))

    assert "[Read more](/hc/en-us/articles/123)" in result


def test_preserve_code_blocks():
    html = (
        '<pre><code class="language-python">'
        'if True:\n    print("Hello")'
        '</code></pre>'
    )

    result = html_to_markdown(clean_html(html))

    assert result.count("```") >= 2
    assert 'if True:\n    print("Hello")' in result


def test_preserve_internal_anchors():
    html = """
    <a href="#Setup">Go to Setup</a>
    <p><a name="Setup"></a></p>
    <h2>Setup Instructions</h2>
    """

    result = html_to_markdown(clean_html(html))

    assert "[Go to Setup](#Setup)" in result
    assert '<a id="Setup"></a>' in result


def test_generate_slug():
    title = "How to Add a YouTube Video?"

    result = generate_slug(title)

    assert result == "how-to-add-a-youtube-video"


def test_empty_article():
    article = {
        "id": 123,
        "title": "Empty Article",
        "html_url": "https://example.com/123",
        "body": ""
    }

    with pytest.raises(ValueError):
        convert_article(article)

def test_empty_html():
    """Verify empty HTML handling."""

    assert clean_html("") == ""
    assert html_to_markdown("") == ""


def test_convert_complete_article():
    """Verify complete Markdown document generation."""

    article = {
        "id": 123,
        "title": "YouTube Guide",
        "html_url": "https://example.com/youtube",
        "body": "<h2>Setup</h2><p>Add a video.</p>"
    }

    result = convert_article(article)

    assert result.startswith("# YouTube Guide")
    assert "Article URL: https://example.com/youtube" in result
    assert "## Setup" in result
    assert "Add a video." in result


def test_preserve_images():
    """Verify image URL and alternative text."""

    html = '<img src="/images/setup.png" alt="Setup Guide">'

    result = html_to_markdown(clean_html(html))

    assert "![Setup Guide](/images/setup.png)" in result


def test_preserve_tables():
    """Verify table content preservation."""

    html = """
    <table>
        <tr>
            <th>Feature</th>
            <th>Status</th>
        </tr>
        <tr>
            <td>YouTube</td>
            <td>Supported</td>
        </tr>
    </table>
    """

    result = html_to_markdown(clean_html(html))

    assert "Feature" in result
    assert "Status" in result
    assert "YouTube" in result
    assert "Supported" in result
    assert "|" in result


def test_clean_span_wrapper():
    """Remove unnecessary span without losing text."""

    html = '<span style="color:red">Important content</span>'

    result = clean_html(html)

    assert "<span" not in result
    assert "Important content" in result


def test_markdown_deterministic():
    """Verify identical input generates identical Markdown."""

    html = """
    <a href="#Setup">Setup</a>
    <p><a name="Setup"></a></p>
    <h2>Setup Instructions</h2>
    """

    result_1 = html_to_markdown(clean_html(html))
    result_2 = html_to_markdown(clean_html(html))

    assert result_1 == result_2