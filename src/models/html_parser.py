import asyncio
import logging
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from bs4.element import Tag

parser_logger = logging.getLogger("html_parser")

# ======================================
# Day 2: HTML Parsing and Data Extraction
# ======================================

class HTMLParser:
    async def parse_html(self, html: str, url: str) -> dict:
        loop = asyncio.get_event_loop()
        try:
            soup = await loop.run_in_executor(None, BeautifulSoup, html, "html.parser")
        except Exception as exc:
            parser_logger.warning(f"Failed to parse HTML for {url}: {exc}")
            soup = BeautifulSoup("", "html.parser")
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
        try:
            if selector:
                element = soup.select_one(selector)
                return element.get_text(strip=True) if element else ""
            return soup.get_text(strip=True)
        except Exception as exc:
            parser_logger.warning(f"Failed to extract text: {exc}")
            return ""

    def extract_metadata(self, soup: BeautifulSoup) -> dict[str, str]:
        try:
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
        except Exception as exc:
            parser_logger.warning(f"Failed to extract metadata: {exc}")
            return {"title": "", "description": "", "keywords": ""}

    def extract_images(self, soup: BeautifulSoup) -> list[dict[str, str]]:
        images: list[dict[str, str]] = []
        for img in soup.find_all("img"):
            try:
                if not isinstance(img, Tag):
                    continue
                src = img.get("src")
                if src is None:
                    continue
                images.append({"src": str(src), "alt": str(img.get("alt", ""))})
            except Exception as exc:
                parser_logger.warning(f"Failed to extract images: {exc}")
        return images

    def extract_headings(self, soup: BeautifulSoup) -> list[dict[str, str]]:
        headings: list[dict[str, str]] = []
        try:
            for tag in soup.find_all(["h1", "h2", "h3"]):
                if not isinstance(tag, Tag):
                    continue
                headings.append(
                    {"tag": str(tag.name), "text": tag.get_text(strip=True)}
                    )
        except Exception as exc:
            parser_logger.warning(f"Failed to extract headings: {exc}")
        return headings

    def extract_tables(self, soup: BeautifulSoup) -> list[dict[str, list[list[str]]]]:
        tables: list[dict[str, list[list[str]]]] = []
        try:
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
        except Exception as exc:
            parser_logger.warning(f"Failed to extract tables: {exc}")
        return tables

    def extract_lists(self, soup: BeautifulSoup) -> list[dict[str, object]]:
        lists: list[dict[str, object]] = []
        try:
            for list_tag in soup.find_all(["ul", "ol"]):
                if not isinstance(list_tag, Tag):
                    continue
                items = [li.get_text(strip=True) for li in list_tag.find_all("li")]
                lists.append({"tag": str(list_tag.name), "items": items})
        except Exception as exc:
            parser_logger.warning(f"Failed to extract lists: {exc}")
        return lists
