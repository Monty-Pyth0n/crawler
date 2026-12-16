---
Theme: "[[DAY_04 | Rate Limiting and Politeness Rules]]"
Day: 4
Status:
  - In progress
Last version: v0.0.
---
# **Rate Limiting and Politeness Rules**
## 🎯 Goal for the day:

>💡Implement request rate limiting and follow politeness rules when crawling.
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

| Number | Task                            | Done |
| ------ | ------------------------------- | ---- |
| 1      | `RateLimiter` class             | [x]  |
| 2      | Integration with `AsyncCrawler` | [x]  |
| 3      | Parsing `robots.txt`            | [x]  |
| 4      | Respecting `robots.txt`         | [x]  |
| 5      | Configurable delays             | [x]  |
| 6      | User-Agent management           | [х]  |
| 7      | Rate monitoring                 | [х]  |
| 8      | Demonstration                   | [х]  |
| 9      | Testing                         | [х]  |

## 📋 Requirements
### 1. `RateLimiter` class
Create a class for limiting request rates:
- `__init__(self, requests_per_second: float = 1.0, per_domain: bool = True)`
- `async def acquire(self, domain: str = None)` — wait for permission to make a request
- 🔄 Support separate limits for each domain.
- 🌍 Support a global limit (_when_ _`per_domain=False`_).
### 2. Integration with `AsyncCrawler`
- ➕ Add `RateLimiter` to `AsyncCrawler`.
- ⏱️ Apply limits before each request.
- ⚙️ Support configurable delays between requests.
### 3. Parsing `robots.txt`
Create a `RobotsParser` class:
- `async def fetch_robots(self, base_url: str) -> dict` — fetch `robots.txt`
- `can_fetch(self, url: str, user_agent: str = "*") -> bool` — check whether access is allowed
- `get_crawl_delay(self, user_agent: str = "*") -> float` — get the delay specified in `robots.txt`
- 💾 Cache rules for each domain.
### 4. Respecting `robots.txt`
- 🔍 Check `robots.txt` before each request.
- 🚫 Respect `Disallow` rules.
- ⏰ Use delays specified by `Crawl-delay`.
- 📝 Log blocked URLs.
### 5. Configurable delays
Implement:
- ⏱️ A minimum delay between requests (`min_delay`)
- 🎲 A random delay to simulate human behavior (`jitter`)
- 📈 Exponential backoff when errors occur
### 6. User-Agent management
- 🤖 Configurable User-Agent
- 🔄 User-Agent rotation (_optional_)
- 📋 Respect `robots.txt` rules for the specific User-Agent
### 7. Rate monitoring
Track and display:
- ⚡ Current request rate (_requests per second_)
- ⏱️ Average delay between requests
- 🚫 Number of URLs blocked by `robots.txt`
### 8. Demonstration
Create a script that:
- 🌐 Crawls a website while respecting `robots.txt`
- 🚦 Applies rate limiting
- 📊 Displays delay statistics
- 🚫 Demonstrates the blocking of disallowed URLs
**Example configuration:**
```python
crawler = AsyncCrawler(
    max_concurrent=5,
    requests_per_second=2.0,  # 2 requests per second
    respect_robots=True,
    min_delay=0.5,  # at least 0.5 seconds between requests
    user_agent="MyBot/1.0"
)
```
### 9. Testing
- ✅ Test rate limiting for a single domain.
- ✅ Test rate limiting across multiple domains.
- ✅ Test `robots.txt` parsing.
- ✅ Test the blocking of disallowed URLs.
- ✅ Verify that delays are respected.

## 🎉 Success criteria
- ✅ Rate limiting works correctly.
- 📋 `robots.txt` is parsed and respected.
- ⏱️ Delays between requests are respected.
- 🚫 Disallowed URLs are blocked.
- 📊 Delay statistics are displayed.

## 👨‍🏫 Mentor reviews

```tabs
tab: 1

```