
import logging
import time

import requests

API_URL = (
    "https://support.optisigns.com"
    "/api/v2/help_center/en-us/articles.json"
)

logger = logging.getLogger(__name__)


def fetch_articles(limit: int | None = 30) -> list[dict]:
    """
    Fetch articles from the OptiSigns Help Center.

    Args:
      limit: Maximum number of articles.
        None means fetch all articles.

    Returns:
      A list of article dictionaries.
    """
    if limit is not None and limit <= 0:
      raise ValueError("Limit must be greater than zero")

    articles = []
    next_page = API_URL
    page = 1

    with requests.Session() as session:
      while next_page:
        logger.info("Fetching page %s...", page)

        response = session.get(
          next_page,
          timeout=30
        )
        response.raise_for_status()

        data = response.json()
        page_articles = data["articles"]

        articles.extend(page_articles)

        logger.info(
          "Fetched %s articles. Total: %s",
          len(page_articles),
          len(articles)
        )

        if limit is not None and len(articles) >= limit:
          return articles[:limit]

        next_page = data.get("next_page")
        page += 1

        if next_page:
          time.sleep(0.5)

    return articles
