---
Theme: "[[DAY_05 | Error Handling and Automatic Retries]]"
Day: 5
Status: Not started
Last version: v0.0.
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

| Number | Task | Done |
|---|---|---|
| 1 | `RetryStrategy` class | [x] |
| 2 | Error classification | [x] |
| 3 | Retry strategies | [x] |
| 4 | Integration with `AsyncCrawler` | [x] |
| 5 | HTTP status handling | [x] |
| 6 | Timeouts and their handling | [x] |
| 7 | Circuit breaker (optional) | [х] |
| 8 | Detailed error logging | [x] |
| 9 | Error statistics | [x] |
| 10 | Demonstration | [х] |
| 11 | Testing | [x] |

## 📋 Requirements
### 1. `RetryStrategy` class
Create a class to manage retries:
- `__init__(self, max_retries: int = 3, backoff_factor: float = 2.0, retry_on: list = None)`
- `async def execute_with_retry(self, coro, *args, **kwargs)` — execute with retries
- 📈 Use exponential backoff between attempts.
- ⚙️ Support configurable error types for retries.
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

```tabs
tab: 1

```