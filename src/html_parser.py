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

    def extract_images(self, soup: BeautifulSoup) -> list[dict[str, str]]:
        images: list[dict[str, str]] = []
        for img in soup.find_all("img"):
            if not isinstance(img, Tag):
                continue
            src = img.get("src")
            if src is None:
                continue
            images.append({"src": str(src), "alt": str(img.get("alt", ""))})
        return images

    def extract_headings(self, soup: BeautifulSoup) -> list[dict[str, str]]:
        headings: list[dict[str, str]] = []
        for tag in soup.find_all(["h1", "h2", "h3"]):
            if not isinstance(tag, Tag):
                continue
            headings.append({"tag": str(tag.name), "text": tag.get_text(strip=True)})
        return headings

    def extract_tables(self, soup: BeautifulSoup) -> list[dict[str, list[list[str]]]]:
        tables: list[dict[str, list[list[str]]]] = []
        for table in soup.find_all("table"):
            if not isinstance(table, Tag):
                continue
            rows: list[list[str]] = []
            for row in table.find_all("tr"):
                if not isinstance(row, Tag):
                    continue
                cells = [cell.get_text(strip=True)
                         for cell in row.find_all(["th", "td"])
                         ]
                rows.append(cells)
            tables.append({"data": rows})
        return tables

    def extract_lists(self, soup: BeautifulSoup) -> list[dict[str, object]]:
        lists: list[dict[str, object]] = []
        for list_tag in soup.find_all(["ul", "ol"]):
            if not isinstance(list_tag, Tag):
                continue
            items = [li.get_text(strip=True) for li in list_tag.find_all("li")]
            lists.append({"tag": str(list_tag.name), "items": items})
        return lists
