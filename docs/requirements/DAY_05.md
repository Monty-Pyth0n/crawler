---
Theme: "[[DAY_05 | Error Handling and Automatic Retries]]"
Day: 5
Status: Done
Last version: v0.5.2
---
# **Error Handling and Automatic Retries**
## 🎯 Goal for the day:

>💡Implement a reliable error-handling system with automatic retries and exponential backoff.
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
| 1      | `RetryStrategy` class           | [x]  |
| 2      | Error classification            | [x]  |
| 3      | Retry strategies                | [x]  |
| 4      | Integration with `AsyncCrawler` | [x]  |
| 5      | HTTP status handling            | [x]  |
| 6      | Timeouts and their handling     | [x]  |
| 7      | Circuit breaker (optional)      | [x]  |
| 8      | Detailed error logging          | [x]  |
| 9      | Error statistics                | [x]  |
| 10     | Demonstration                   | [x]  |
| 11     | Testing                         | [x]  |

## 📋 Requirements

### 1. `RetryStrategy` class
Create a class to manage retries:
- `__init__(self, max_retries: int = 3, backoff_factor: float = 2.0, retry_on: list = None)`
- `async def execute_with_retry(self, coro, *args, **kwargs)` — execute with retries
- 📈 Use exponential backoff between attempts.
- ⚙️ Support configurable error types for retries.
- 
### 2. Error classification
Define the following error types:
- ⏰ **`TransientError`** — temporary errors (_timeouts, 503, 429_)
- ❌ **`PermanentError`** — permanent errors (_404, 403, 401_)
- 🌐 **`NetworkError`** — network errors (_connection refused, DNS_)
- 📄 **`ParseError`** — parsing errors

### 3. Retry strategies
Implement different strategies:
- 🔄 Retry only `TransientError` and `NetworkError`.
- 🚫 Do not retry `PermanentError`.
- 🔢 Limit the number of retries for each error type.
- ⚡ Use different backoff settings for different error types.

### 4. Integration with `AsyncCrawler`
Add the following to `AsyncCrawler`:
- `retry_strategy: RetryStrategy`
- 🔄 Automatic retries when fetching fails
- 📝 Logging of all attempts
- 💾 Storage of error details

### 5. HTTP status handling
- 🚫 **429** (_Too Many Requests_) — retry with an increased delay
- 🔄 **503** (_Service Unavailable_) — retry
- ❌ **404** (_Not Found_) — do not retry; mark as a permanent error
- 🚫 **403** (_Forbidden_) — do not retry
- ⚠️ **500** (_Server Error_) — retry a limited number of times

### 6. Timeouts and their handling
- ⏱️ Configurable timeouts (_connect, read, total_)
- 📈 Increase timeouts on retries.
- ⚠️ Handle `asyncio.TimeoutError`.

### 7. Circuit breaker (optional)
Implement a simple circuit breaker:
- 📊 Track the error rate for each domain.
- 🚫 Temporarily block a domain when its error rate is high.
- ✅ Automatically recover after a period of time.

### 8. Detailed error logging
Log:
- 🏷️ Error type
- 🔗 URL where the error occurred
- 🔢 Attempt number
- ⏰ Time until the next attempt
- 🎯 Final result (_success or failure_)

### 9. Error statistics
Track:
- 📊 Total number of errors by type
- ✅ Number of successful retries
- ⏱️ Average time spent on retries
- 📋 List of URLs with permanent errors

### 10. Demonstration
Create a script that:
- 🌐 Crawls sites with different types of errors
- 🔄 Demonstrates automatic retries
- 📊 Displays error statistics
- 📄 Saves an error report
- 
**Example:**
```python
retry_strategy = RetryStrategy(
    max_retries=3,
    backoff_factor=2.0,
    retry_on=[TransientError, NetworkError]
)

# Automatically retries on a timeout or 503
result = await retry_strategy.execute_with_retry(
    crawler.fetch_url, "https://example.com"
)
```

### 11. Testing
- ⏰ Test retries on timeouts.
- 🔄 Test retries on 503 errors.
- 🚫 Verify that 404 errors are not retried.
- 📈 Test exponential backoff.
- 📊 Verify error statistics.

## 🎉 Success criteria
- ✅ Errors are classified correctly.
- 🔄 Retries work for temporary errors.
- 🚫 Permanent errors are not retried.
- 📈 Exponential backoff is applied.
- 📊 Error statistics are tracked correctly.

## 👨‍🏫 Mentor reviews

::::{tab-set}
:::{tab-item} 1
Привет! База нормальная, но есть обязательные правки:  
  
• Лимит `max_pages` по-прежнему превышается: несколько воркеров одновременно проходят проверку `max_pages_reached`, после чего каждый без повторной проверки добавляет результат. В воспроизводимом сценарии с пятью параллельными стартовыми URL вызов с `max_pages=1` вернул пять страниц. Нужна атомарная проверка и резервирование доступного слота до начала обработки либо повторная проверка внутри `results_lock`. (`src/models/crawler.py`:394–445)  
  
• Таймауты не повторяются в основной конфигурации дня 5: `fetch_url()` преобразует таймаут в `CrawlerTimeoutError`, но этот класс не наследуется от `TransientError`, а демонстрационная стратегия повторяет только `TransientError` и `NetworkError`. Даже при ручном добавлении `CrawlerTimeoutError` все попытки используют прежний таймаут — увеличение реализовано лишь в неиспользуемом `HttpClient`. (`src/exceptions.py`:11–13, `src/models/crawler.py`:262–275, `src/main.py`:290–294, `src/models/http_client.py`:134–169)  
  
• Список URL с постоянными ошибками не работает при реальном краулинге: `RetryStrategy` извлекает URL только из `args`, но `AsyncCrawler` передаёт замыкание `_fetch_once` без аргументов. Поэтому даже при 404 `permanent_error_urls` остаётся пустым. Кроме того, при наличии URL туда попадает любая исчерпанная ошибка, включая временную, а не только `PermanentError`. (`src/models/crawler.py`:271–275, `src/models/retry_strategy.py`:164–189)

---
#### Исправлено:
1. Лимит `max_pages` не превышается добавлена атомарная проверка и резервирование доступного слота до начала обработки src\models\crawler.py:454-459
2. Теперь `CrawlerTimeoutError` наследник `TransientError`. Увеличен таймаут на каждой повторной попытке в `fetch_url()` и в `_fetch_once()` передаются kwargs. Добавлена функция `_fetch_with_retry_timeout()` (`src/models/crawler.py`:272-312)
3. Проверка на PermanentError. Теперь `RetryStrategy` может извлечь URL из `args` как `"https://example.com/page"` и зарегистрировать его. Теперь все `_fetch_once()` принимают `url` как первый позиционный параметр
:::

:::{tab-item} 2
Привет! Хороший прогресс, осталось закрыть эти моменты:  
  
• `crawl()` зависает после освобождения слота неудачным запросом: предикат `Condition.wait_for()` объявлен как `lambda processed=processed, reserved=reserved`, поэтому сохраняет старые значения счётчиков. В сценарии `max_pages=1`, когда первый запрос завершается ошибкой, ожидающие воркеры не видят уменьшение `reserved` и остаются заблокированными навсегда. Используй замыкание без аргументов по умолчанию: `lambda: ... processed + reserved < max_pages`. (`src/models/crawler.py`:473–479)  
  
• URL постоянных ошибок теряется в интеграции с `fetch_url()`: `execute_with_retry()` вызывается с замыканием `_attempt` без аргумента `url`, поэтому извлечение URL из `args` всегда возвращает пустую строку. В результате после HTTP 404 запрос корректно не повторяется, но `permanent_error_urls` остаётся пустым, а обязательный отчёт дня 5 неверен. Передавай URL в `RetryStrategy` явно либо добавь отдельный параметр контекста. (`src/models/crawler.py`:297–316, `src/models/retry_strategy.py`:164–186)

---
#### Исправлено:
1. `lambda()` заменена на `_slot_available()`. Функция читает актуальные значения `processed` и `reserved` через замыкание enclosing scope при каждом вызове `wait_for() (`src/models/crawler.py`:461–468)
2. `_attempt()` теперь принимает `url: str` параметр и теперь `url` передаётся явно в `execute_with_retry` (`src/models/crawler.py`:297, 318)

:::
::::