---
Theme: "[[DAY_01 | Basic Asynchronous HTTP Client]]"
Day: 1
Status:
  - Done
Last version: v0.1.1
---
# **Basic Asynchronous HTTP Client**
## 🎯 Goal for the day:

>💡Create a basic asynchronous HTTP client for downloading web pages using `aiohttp`.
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

| Number | Task                                  | Done |
| ------ | ------------------------------------- | ---- |
| 1      | Install dependencies                  | [x]  |
| 2      | Create the basic `AsyncCrawler` class | [x]  |
| 3      | Use `aiohttp.ClientSession`           | [x]  |
| 4      | Handle errors                         | [x]  |
| 5      | Basic logging                         | [x]  |
| 6      | Demonstration                         | [x]  |
| 7      | Testing                               | [x]  |

## 📋 Requirements
### 1. Install dependencies

Install the required libraries:

```bash
pip install aiohttp aiofiles
```

### 2. Create the basic `AsyncCrawler` class

Create an `AsyncCrawler` class with these methods:

- `__init__(self, max_concurrent: int = 10)` — initialize the crawler with a concurrency limit
- `async def fetch_url(self, url: str) -> str` — download a single page
- `async def fetch_urls(self, urls: list[str]) -> dict[str, str]` — download a list of URLs in parallel
- `async def close(self)` — close the session

### 3. Use `aiohttp.ClientSession`

- 🌐 Create a session with timeouts (_connect, read_)
- 🔗 Use connection pooling
- ✅ Close the session properly after use

### 4. Handle errors

Handle the following exceptions:

- ❌ `aiohttp.ClientError` — network errors
- ⏰ `asyncio.TimeoutError` — timeouts
- 🚫 `aiohttp.ClientResponseError` — HTTP errors (_404, 500, etc._)

### 5. Basic logging

Log:

- ▶️ When a URL download starts
- ✅ When a download completes successfully
- ⚠️ Errors, including the URL and error type

### 6. Demonstration

Create a script that:

- 📥 Downloads _5–10_ different URLs in parallel
- 📊 Displays the status of each request
- ⏱️ Measures the total execution time
- 🚀 Demonstrates the advantage of parallel downloading  
    **Example usage:**

```python
async def main():
    crawler = AsyncCrawler(max_concurrent=5)
    urls = [
        "https://example.com",
        "https://httpbin.org/delay/1",
        "https://httpbin.org/delay/2",
    ]
    results = await crawler.fetch_urls(urls)
    await crawler.close()
    print(f"Downloaded {len(results)} pages")

asyncio.run(main())
```

### 7. Testing

- ✅ Test downloading valid URLs
- ❌ Test handling nonexistent URLs
- ⏰ Test timeouts
- ⚡️ Compare sequential and parallel download times

## 🎉 Success criteria

- ✅ The class downloads pages asynchronously and correctly
- 🛡️ Errors are handled without crashing the program
- 📝 Logging works
- ⚡️ Parallel downloading is faster than sequential downloading

## 👨‍🏫 Mentor reviews

::::{tab-set}
:::{tab-item} 1
- Реальные таймауты не обрабатываются: импорт пользовательского `TimeoutError` перекрывает asyncio.`TimeoutError`, поэтому таймаут от `aiohttp` выходит из `fetch_url()` без преобразования и нужного логирования. Текущий тест этого не замечает, поскольку сам выбрасывает пользовательское исключение. Импортируй его под именем вроде `CrawlerTimeoutError`, перехватывай `asyncio.TimeoutError`, а затем выбрасывай `CrawlerTimeoutError`. Также для требуемого read timeout укажи `sock_read` в `aiohttp.ClientTimeout`. (src/models.py:5, 14, 39–43; test/test_main.py:7, 86–106)
:::
::::



