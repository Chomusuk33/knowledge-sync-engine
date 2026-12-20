import re
from html import escape
from uuid import uuid4
from bs4 import BeautifulSoup
from markdownify import markdownify as md


REMOVE_TAGS = {
  "script",
  "style",
  "noscript",
  "nav",
  "footer",
  "header",
  "form",
  "button",
}

KEEP_ATTRIBUTES = {
  "href",
  "src",
  "alt",
  "title",
  "id",
  "name",
  "colspan",
  "rowspan",
}


def clean_html(html: str) -> str:
  """
  Remove unnecessary HTML elements and attributes
  while preserving meaningful article content.
  """
  if not html:
    return ""

  soup = BeautifulSoup(html, "html.parser")

  # 1. Remove unwanted elements and their content
  for tag in soup.find_all(REMOVE_TAGS):
    tag.decompose()

  # 2. Remove unnecessary HTML attributes
  for tag in soup.find_all(True):
    tag.attrs = {
      key: value
      for key, value in tag.attrs.items()
      if key in KEEP_ATTRIBUTES
      or (
        tag.name in ("pre", "code")
        and key == "class"
      )
    }

  # 3. Remove unnecessary span wrappers
  for span in soup.find_all("span"):
    if not span.get("id") and not span.get("name"):
      span.unwrap()

  return str(soup).strip()

def html_to_markdown(html: str) -> str:
  """ 
  Convert cleaned HTML to Markdown while preserving
  headings, links, code blocks and internal anchors.
  """
  if not html:
    return ""

  soup = BeautifulSoup(html, "html.parser")

  # Collect internal link targets
  targets = {
    link["href"][1:]
    for link in soup.find_all("a", href=True)
    if link["href"].startswith("#")
    and len(link["href"]) > 1
  }

  # Preserve anchor targets during Markdown conversion
  anchors = {}

  for tag in soup.find_all(True):
    anchor_id = tag.get("name") or tag.get("id")

    if not anchor_id or anchor_id not in targets:
      continue

    token = f"ANCHOR{uuid4().hex}END"

    anchors[token] = (
      f'<a id="{escape(anchor_id, quote=True)}"></a>'
    )

    tag.insert_before(token)

  markdown = md(
    str(soup),
    heading_style="ATX",
    bullets="-",
    strong_em_symbol="*",
  )

  # Restore anchor targets
  for token, anchor in anchors.items():
    markdown = markdown.replace(
      token,
      f"\n\n{anchor}\n\n"
    )

  return markdown.strip()

def generate_slug(title: str) -> str:
  """
  Generate a filesystem-safe slug from an article title.
  """
  slug = title.lower().strip()

  slug = re.sub(r"[^a-z0-9]+", "-", slug)

  slug = slug.strip("-")

  return slug[:100].rstrip("-") or "article"

def convert_article(article: dict) -> str:
  """
  Convert a Zendesk article into a Markdown document.
  """
  title = article["title"].strip()
  url = article["html_url"]
  body = article.get("body") or ""

  cleaned_html = clean_html(body)

  markdown_body = html_to_markdown(cleaned_html)

  if not markdown_body:
    raise ValueError(
      f"Empty article content: {article['id']}"
    )

  return (
    f"# {title}\n\n"
    f"Article URL: {url}\n\n"
    f"{markdown_body}\n"
  )