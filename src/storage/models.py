from datetime import datetime
from typing import TypedDict


class CrawlResult(TypedDict):
    url: str
    title: str
    text: str
    links: list[str]
    metadata: dict
    crawled_at: datetime
    status_code: int
    content_type: str
