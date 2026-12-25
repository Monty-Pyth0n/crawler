from datetime import datetime
from typing import TypedDict

# ======================================
# Day 6: Data Storage and File Operations
# ======================================

class CrawlResult(TypedDict):
    url: str
    title: str
    text: str
    links: list[str]
    metadata: dict
    crawled_at: datetime
    status_code: int
    content_type: str
