---
Theme: "[[DAY_03 | Managing Concurrency and Queues]]"
Day: 3
Status:
  - Done
Last version: v0.3.1
---
# **Managing Concurrency and Queues**
## 🎯 Goal for the day:

>💡Implement a system for managing concurrency, task queues, and workload.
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

| Number | Task                     | Done |
| ------ | ------------------------ | ---- |
| 1      | `CrawlerQueue` class     | [x]  |
| 2      | `SemaphoreManager` class | [x]  |
| 3      | Extended `AsyncCrawler`  | [x]  |
| 4      | State management         | [x]  |
| 5      | Crawl depth control      | [x]  |
| 6      | URL filtering            | [x]  |
| 7      | Progress and statistics  | [x]  |
| 8      | Demonstration            | [x]  |
| 9      | Testing                  | [x]  |

## 📋 Requirements

### 1. `CrawlerQueue` class
Create a class to manage the URL queue:
- `add_url(self, url: str, priority: int = 0)` — add a URL with a priority
- `async def get_next(self) -> str | None` — get the next URL
- `mark_processed(self, url: str)` — mark a URL as processed
- `mark_failed(self, url: str, error: str)` — mark a URL as failed
- `get_stats(self) -> dict` — return queue statistics

### 2. `SemaphoreManager` class
Implement semaphore management:
- 🚦 Limit the number of simultaneous requests to a single domain.
- ⚡ Set a global concurrency limit.
- 📊 Track active tasks.

### 3. Extended `AsyncCrawler`
Add the following to `AsyncCrawler`:
- `async def crawl(self, start_urls: list[str], max_pages: int = 100)` — the main crawling method
- 📋 Use a queue to manage URLs.
- ➕ Automatically add discovered links to the queue.
- 📏 Limit crawl depth (`max_depth`).
- 🔍 Filter out already visited URLs.

### 4. State management
Implement:
- `visited_urls: set` — a set of visited URLs
- `failed_urls: dict` — a dictionary of failed URLs and their errors
- `processed_urls: dict` — a dictionary of processed URLs and their results

### 5. Crawl depth control
- 📏 Use a `max_depth` parameter to limit depth.
- 📊 Track the current depth of each URL.
- ⏭️ Skip links that exceed the maximum depth.

### 6. URL filtering
Implement filters for:
- 🏠 Same domain only (`same_domain_only`)
- ❌ Excluding specific patterns (`exclude_patterns`)
- ✅ Including only specific patterns (`include_patterns`)

### 7. Progress and statistics
Display in real time:
- 📄 Number of processed pages
- ⏳ Number of URLs in the queue
- ❌ Number of errors
- ⚡ Processing speed (_pages per second_)

#### 8. Demonstration
Create a script that:
- 📍 Starts with one or more seed URLs
- 🌐 Crawls a website with a depth limit
- 📊 Displays progress in real time
- 💾 Saves all discovered data

**Example usage:**
```python
async def main():
	crawler = AsyncCrawler(max_concurrent=10, max_depth=2)
	results = await crawler.crawl(
		start_urls=["https://example.com"], 
		max_pages=50, 
		same_domain_only=True
	)
	print(f"Processed: {len(results)} pages")
	
asyncio.run(main())
```

### 9. Testing
- ✅ Test the priority queue.
- 📏 Test the depth limit.
- 🔍 Test URL filtering.
- 🚫 Verify that there are no duplicates in `visited_urls`.

## 🎉 Success criteria
- ✅ The queue manages URLs correctly.
- 🚦 Concurrency is controlled using semaphores.
- 📏 Crawl depth is limited.
- 🚫 Duplicate URLs are not processed more than once.
- 📊 Statistics are displayed correctly.

## 👨‍🏫 Mentor reviews

::::{tab-set}
:::{tab-item} 1
Есть замечания по реализации — посмотри пж:  
  
- Обход дня 3 выполняется строго последовательно: `crawl()` использует обычный список и в каждой итерации сразу ожидает `fetch_and_parse()`. Поэтому одновременно обрабатывается только одна страница, `CrawlerQueue` и `SemaphoreManager` вообще не участвуют в обходе, а обязательные глобальное и доменное ограничения конкурентности фактически не реализованы. Организуй пул асинхронных воркеров, получение URL через `CrawlerQueue` и применение `SemaphoreManager` по домену запроса. (`src/models/crawler.py`:104–120, 183–250)
:::
::::




