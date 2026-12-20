---
Theme: "[[DAY_04 | Rate Limiting and Politeness Rules]]"
Day: 4
Status:
  - Done
Last version: v0.4.1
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
| 6      | User-Agent management           | [x]  |
| 7      | Rate monitoring                 | [x]  |
| 8      | Demonstration                   | [x]  |
| 9      | Testing                         | [x]  |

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

::::{tab-set}
:::{tab-item} 1
Привет, хорошо. Стоит пересмотреть эти недочеты:  
  
• Пул воркеров всё ещё может превращаться в последовательный обход: `crawl()` считает очередь завершённой, если она пуста всего 0,2 секунды, не учитывая выполняющиеся запросы. Если стартовая страница загружается дольше, `queue.close()` завершает ожидающих воркеров; найденные затем ссылки обрабатывает только оставшийся воркер. При проверке со стартовым запросом длительностью 0,6 секунды максимальная конкурентность дальнейшего обхода составила один запрос. Завершай обход только когда одновременно пусты очередь и набор выполняющихся задач, например через счётчик незавершённых задач и аналог `join()`/`task_done()`. (`src/models/crawler.py`:397–410, `src/models/crawler.py`:474–484)  
  
• Параметр `max_pages` не ограничивает количество страниц: условие проверяется только управляющим циклом, а воркеры после `queue.close()` продолжают извлекать элементы, пока heap не опустеет. В проверке с `max_pages=2` было обработано 9 страниц. Нужна атомарная выдача разрешения на обработку страницы и остановка добавления/получения URL после достижения лимита. (`src/models/crawler.py`:308–380, 397–410, 474–482)  
  
• `min_delay` и `Crawl-delay` нарушаются конкурентными запросами одного домена: несколько воркеров читают одно значение `_last_request_time`, одновременно ожидают одинаковую задержку и затем отправляют запросы практически одновременно. Например, после первого запроса два параллельных запроса при `min_delay=0.2` стартуют с разницей около 0 секунд. Расчёт ожидания и обновление времени необходимо защищать отдельным lock для каждого домена либо объединить с доменным `RateLimiter`. (`src/models/crawler.py`:133–140, 149–186)

---
#### Исправлено:
1. **`CrawlerQueue.__init__`** — добавлены `_unfinished_tasks` (счётчик незавершённых задач) и `_all_done` (событие, сигнализирующее об окончании всех задач). Также `join()` используется в `crawl()` для ожидания завершения всех задач
2. Добавлена атомарная проверка лимита `max_pages`. Создано событие **`max_pages_reached = asyncio.Event()`** —  для сигнализации о достижении лимита страниц
3. Добавлены `_domain_locks` (per-domain locks) в `AsyncCrawler.__init__`. Добавлен метод `_get_domain_lock(domain)` для получения блокировки домена. Также в `crawl()` worker добавлены локальные `crawl_domain_locks` для защиты `last_request_time`.
:::
::::