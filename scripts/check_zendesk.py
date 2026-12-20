
import requests

API_URL = (
    "https://support.optisigns.com"
    "/api/v2/help_center/en-us/articles.json"
)


def main():
    try:
        response = requests.get(API_URL, timeout=30)

        print(f"Status code: {response.status_code}")

        response.raise_for_status()

        data = response.json()
        articles = data.get("articles", [])

        print("Zendesk API connection successful!")
        print(f"Total articles: {data.get('count', 'Unknown')}")
        print(f"Articles on this page: {len(articles)}")
        print(f"Next page: {data.get('next_page')}")

        print("\nFirst 5 articles:")

        for article in articles[:5]:
            print(f"\nID: {article['id']}")
            print(f"Title: {article['title']}")
            print(f"URL: {article['html_url']}")
            print(f"Updated at: {article['updated_at']}")

    except requests.RequestException as error:
        print(f"Request failed: {error}")

    except ValueError as error:
        print(f"Invalid JSON response: {error}")


if __name__ == "__main__":
    main()
