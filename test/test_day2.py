from src.parsing.html_parser import HTMLParser

# ======================================
# Day 2: HTML Parsing and Data Extraction
# ======================================

async def test_parse_html_valid(default_crawler):
    """Test parsing valid HTML."""
    html = """
        <html>
            <head><title>Test Page</title></head>
            <body>
                <h1>Heading</h1>
                <p>Some text</p>
                <a href="/page1">Link 1</a>
                <a href="https://example.com/page2">Link 2</a>
            </body>
        </html>
        """
    parsed = await default_crawler._parser.parse_html(html, "https://example.com")
    assert parsed["url"] == "https://example.com"
    assert parsed["metadata"]["title"] == "Test Page"
    assert "Heading" in parsed["text"]
    assert "Some text" in parsed["text"]
    assert len(parsed["links"]) == 2


async def test_parse_html_malformed(default_crawler):
    """Test handling malformed HTML."""
    html = "<html><body><p>Unclosed paragraph"
    parsed = await default_crawler._parser.parse_html(html, "https://example.com")
    assert parsed["url"] == "https://example.com"
    assert "Unclosed paragraph" in parsed["text"]


def test_extract_links():
    """Test link extraction."""
    from bs4 import BeautifulSoup

    parser = HTMLParser()
    soup = BeautifulSoup(
        '<html><body><a href="/relative">Relative</a><a href="https://other.com">External</a></body></html>',
        "html.parser",
    )
    links = parser.extract_links(soup, "https://example.com")
    assert "https://example.com/relative" in links
    assert "https://other.com" in links


def test_relative_url_conversion():
    """Verify relative URL conversion."""
    from bs4 import BeautifulSoup

    parser = HTMLParser()
    soup = BeautifulSoup(
        """
        <html>
            <body>
                <a href="/about">About</a><a href="contact">Contact</a>
            </body>
        </html>
        """,
        "html.parser",
    )
    links = parser.extract_links(soup, "https://example.com")
    assert "https://example.com/about" in links
    assert "https://example.com/contact" in links
