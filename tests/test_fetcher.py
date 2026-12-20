from unittest.mock import MagicMock, patch

import pytest
import requests

from scraper.fetcher import fetch_articles


@patch("scraper.fetcher.time.sleep")
@patch("scraper.fetcher.requests.Session")
def test_pagination(mock_session, mock_sleep):
    session = (
        mock_session.return_value
        .__enter__.return_value
    )

    response_1 = MagicMock()

    response_1.json.return_value = {
        "articles": [
            {"id": 1},
            {"id": 2}
        ],
        "next_page": "https://example.com/page2"
    }

    response_2 = MagicMock()

    response_2.json.return_value = {
        "articles": [
            {"id": 3},
            {"id": 4}
        ],
        "next_page": None
    }

    session.get.side_effect = [
        response_1,
        response_2
    ]

    articles = fetch_articles(limit=3)

    assert len(articles) == 3

    assert [a["id"] for a in articles] == [
        1, 2, 3
    ]

    assert session.get.call_count == 2

    session.get.assert_called_with(
        "https://example.com/page2",
        timeout=30
    )


@patch("scraper.fetcher.requests.Session")
def test_http_error(mock_session):
    session = (
        mock_session.return_value
        .__enter__.return_value
    )

    response = MagicMock()

    response.raise_for_status.side_effect = (
        requests.HTTPError("500 Server Error")
    )

    session.get.return_value = response

    with pytest.raises(requests.HTTPError):
        fetch_articles(limit=30)

@pytest.mark.parametrize("limit", [0, -1, -100])
def test_invalid_limit(limit):
    """Reject invalid article limits."""

    with pytest.raises(ValueError):
        fetch_articles(limit=limit)


@patch("scraper.fetcher.requests.Session")
def test_fetch_all_articles(mock_session):
    """Verify fetching all available articles."""

    session = (
        mock_session.return_value
        .__enter__.return_value
    )

    response = MagicMock()

    response.json.return_value = {
        "articles": [
            {"id": 1},
            {"id": 2},
            {"id": 3}
        ],
        "next_page": None
    }

    session.get.return_value = response

    articles = fetch_articles(limit=None)

    assert len(articles) == 3
    assert session.get.call_count == 1