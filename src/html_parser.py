import asyncio
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from bs4.element import Tag


class HTMLParser:
    async def parse_html(self, html: str, url: str) -> dict:
        loop = asyncio.get_event_loop()
        soup = await loop.run_in_executor(None, BeautifulSoup, html, "html.parser")
        return {
            "url": url,
            "links": self.extract_links(soup, url),
            "text": self.extract_text(soup),
            "metadata": self.extract_metadata(soup),
        }

    def extract_links(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        links: list[str] = []
        base_domain = urlparse(base_url).netloc
        for anchor in soup.find_all("a", href=True):
            if not isinstance(anchor, Tag):
                continue
            href = anchor.get("href")
            if href is None:
                continue
            absolute_url = urljoin(base_url, str(href))
            parsed = urlparse(absolute_url)
            if not parsed.scheme or not parsed.netloc:
                continue
            if parsed.netloc != base_domain:
                continue
            links.append(absolute_url)
        return links

    def extract_text(self, soup: BeautifulSoup, selector: str | None = None) -> str:
        if selector:
            element = soup.select_one(selector)
            return element.get_text(strip=True) if element else ""
        return soup.get_text(strip=True)

    def extract_metadata(self, soup: BeautifulSoup) -> dict[str, str]:
        title_tag = soup.find("title")
        title = title_tag.get_text(strip=True) if title_tag else ""

        description_tag = soup.find("meta", attrs={"name": "description"})
        description = (
            str(description_tag.get("content", ""))  # type: ignore[union-attr]
            if description_tag
            else ""
        )

        keywords_tag = soup.find("meta", attrs={"name": "keywords"})
        keywords = (
            str(keywords_tag.get("content", ""))  # type: ignore[union-attr]
            if keywords_tag
            else ""
        )

        return {
            "title": title,
            "description": description,
            "keywords": keywords,
        }
