---
Theme: "[[DAY_02 | HTML Parsing and Data Extraction]]"
Day: 2
Status:
  - Done
Last version: v0.2
---
# **HTML Parsing and Data Extraction**
## 🎯 Goal for the day:

>💡Add functionality for parsing HTML content and extracting structured data.
---
```meta-bind-button
label: Update table
icon: refresh-cw
style: default
actions:
  - type: runTemplaterFile
    templateFile: templates/UpdateTable
```
## 📊 Task Checklist

| Number | Task                          | Done |
| ------ | ----------------------------- | ---- |
| 1      | Install parsing libraries     | [x]  |
| 2      | Create the `HTMLParser` class | [x]  |
| 3      | Integrate with `AsyncCrawler` | [x]  |
| 4      | Handle relative link          | [x]  |
| 5      | Extract specific data         | [x]  |
| 6      | Handle parsing errors         | [x]  |
| 7      | Demonstration                 | [x]  |
| 8      | Testing                       | [x]  |

## 📋 Requirements
### 1. Install parsing libraries
```bash
pip install beautifulsoup4 lxml
```

### 2. Create the `HTMLParser` class
Create an `HTMLParser` class with the following methods:
- `async def parse_html(self, html: str, url: str) -> dict` — parse HTML
- `extract_links(self, soup: BeautifulSoup, base_url: str) -> list[str]` — extract all links
- `extract_text(self, soup: BeautifulSoup, selector: str = None) -> str` — extract text
- `extract_metadata(self, soup: BeautifulSoup) -> dict` — extract metadata (_title, description, keywords_)
  
### 3. Integrate with `AsyncCrawler`
Extend `AsyncCrawler`:
- Add an `async def fetch_and_parse(self, url: str) -> dict` method.
- The method should return a dictionary with the following fields:
    - `url` — original URL
    - `title` — page title
    - `text` — main text
    - `links` — list of links (_absolute URLs_)
    - `metadata` — metadata

### 4. Handle relative link
- 🔄 Convert relative links to absolute URLs.
- 🔍 Filter out external links (_optional_).
- ✅ Validate URLs before adding them.

### 5. Extract specific data
Implement methods to extract:
- 🖼️ All images with their `src` and `alt` attributes
- 📰 All headings (_h1, h2, h3_)
- 📊 Tables with data
- 📝 Lists (_ul, ol_)

### 6. Handle parsing errors
- ⚠️ Handle malformed HTML.
- 📝 Log warnings during parsing.
- 🔄 Return partial results when errors occur.

### 7. Demonstration
Create a script that:
- 📥 Fetches and parses several pages
- 🔗 Extracts headings and links
- 💾 Displays the results in a structured, readable format
- 📊 Shows statistics (_number of links, text length_)

**Example output:**
```json
{ 
	"url": "https://example.com", 
	"title": "Example Domain", 
	"text_length": 1234, 
	"links_count": 5, 
	"links": ["https://example.com/page1", ...], 
	"images_count": 2 
}
```

### 8. Testing
- ✅ Test parsing valid HTML.
- ⚠️ Test handling malformed HTML.
- 🔗 Test link extraction.
- 🔄 Verify relative URL conversion.

## 🎉 Success criteria
- ✅ HTML is parsed correctly.
- 📊 Data is extracted accurately.
- 🔄 Relative links are converted to absolute URLs.
- 🛡️ Parsing errors do not crash the program.
