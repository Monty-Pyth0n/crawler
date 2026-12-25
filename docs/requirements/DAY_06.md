---
Theme: "[[DAY_06 | Data Storage and File Operations]]"
Day: 6
Status: Done
Last version: v0.6.1

---
# Data Storage and File Operations

## 🎯 Goal for the day:

>💡Implement asynchronous storage of collected data in files and databases.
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

| Number | Task                                           | Done |
| ------ | ---------------------------------------------- | ---- |
| 1      | Install libraries                              | [x]  |
| 2      | Create the `DataStorage` class                 | [x]  |
| 3      | Create `JSONStorage`                           | [x]  |
| 4      | Create `CSVStorage`                            | [x]  |
| 5      | Create `SQLiteStorage` (or PostgreSQL storage) | [x]  |
| 6      | Define the data structure                      | [x]  |
| 7      | Integrate with `AsyncCrawler`                  | [x]  |
| 8      | Handle storage errors                          | [x]  |
| 9      | Optimize performance                           | [x]  |
| 10     | Demonstration                                  | [x]  |
| 11     | Testing                                        | [x]  |

## 📋 Requirements

### 1. Install libraries
```
pip install aiofiles aiosqlite  # or asyncpg for PostgreSQL
```

### 2. Create the `DataStorage` class
Create an abstract base class with:
- `async def save(self, data: dict)` — save data
- `async def close(self)` — close the connection
- Support for different formats (JSON, CSV, SQLite)

### 3. Create `JSONStorage`
Implement JSON storage with:
- `async def save(self, data: dict)` — append data to a JSON file
- Use of `aiofiles` for asynchronous writing
- Support for formatted output
- Handling of large data volumes through line-by-line writing

### 4. Create `CSVStorage`
Implement CSV storage with:
- Automatic header detection
- Asynchronous row writing
- Support for different encodings
- Handling of special characters

### 5. Create `SQLiteStorage` (or `PostgreSQLStorage`)
Implement database storage with:
- `async def init_db(self)` — create tables
- `async def save(self, data: dict)` — insert data
- Use of `aiosqlite` or `asyncpg`
- Support for batch inserts to improve performance
- Indexes for fast lookups

### 6. Define the data structure
Standardize the format of stored data:
```
{
    "url": str,
    "title": str,
    "text": str,
    "links": list[str],
    "metadata": dict,
    "crawled_at": datetime,
    "status_code": int,
    "content_type": str,
}
```

### 7. Integrate with `AsyncCrawler`
Add to `AsyncCrawler`:
- `storage: DataStorage` — the storage object
- Automatic saving after each page is processed
- Batch saving for optimization (optional)

### 8. Handle storage errors
- Retry failed write operations
- Log storage errors
- Continue running when storage errors occur, without crashing

### 9. Optimize performance
- Use batch database inserts
- Buffer file writes
- Write asynchronously without blocking the main thread

### 10. Demonstration
Create a script that:
- Crawls a website
- Saves data to JSON, CSV, and SQLite
- Displays statistics about saved data
- Demonstrates reading the saved data

**Example usage:**
```
# JSON storage
json_storage = JSONStorage("results.json")
crawler = AsyncCrawler(storage=json_storage)

# SQLite storage
db_storage = SQLiteStorage("crawler.db")
crawler = AsyncCrawler(storage=db_storage)

await crawler.crawl(start_urls=["https://example.com"])
await crawler.close()
```

### 11. Testing
- Test saving to JSON
- Test saving to CSV
- Test saving to a database
- Test handling write errors
- Verify the integrity of saved data

## 🎉 Success criteria
- Data is saved asynchronously
- Multiple formats are supported
- Storage errors are handled
- Storage performance is optimized
- Saved data can be read and used

## 👨‍🏫 Mentor reviews

::::{tab-set}
:::{tab-item} 1
Добрый день! Есть несколько моментов, которые стоит исправить:  

• Ошибка загрузки останавливает worker и может повесить обход. При `max_concurrent=1` первый ответ `404` завершает единственный worker. Если в очереди есть ещё URL, `queue.join()` продолжает ждать. Подтвердил это на двух URL с имитацией ошибки первого запроса. После фиксации ошибки worker должен освободить слот и перейти к следующему URL. (`.../engine/crawl_engine.py`:127–135, 192–228)  
  
• Обычный обход не может сохранить результат в PostgreSQL. `save()` создаёт пул, но не вызывает `init_db()`, поэтому в новой БД таблица отсутствует. Даже с готовой таблицей `metadata` передаётся как `dict` в `JSONB` без сериализации или настроенного кодека. При любой ошибке вставки `_flush_batch()` повторно захватывает уже удерживаемую `_batch_lock`, из-за чего зависают и запись, и `close()`. Зависание подтвердил с имитацией ошибки драйвера. Инициализируй схему перед первой записью, настрой кодирование `JSONB` и возвращай пакет в буфер под уже взятой блокировкой. (`.../storage/postgresql_storage.py`:68–100, 112–174)  
  
• В хранилища не попадает обязательная структура дня 6. `fetch_and_parse()` возвращает пять полей, а `CrawlEngine` сохраняет результат как есть. В итоге `crawled_at`, `status_code` и `content_type` отсутствуют в файлах и записываются как `NULL` в БД. Собирай статус и тип содержимого из HTTP-ответа и добавляй время обхода перед сохранением. Для JSON сериализуй `datetime`, например в ISO 8601. (`src/crawler.py`:169–180, `.../http/http_client.py`:99–108, `.../engine/crawl_engine.py`:148–155, `.../storage/json_storage.py`:55–60)  
  
• Ошибка записи в JSON или CSV теряет весь пакет. Оба хранилища очищают буфер до записи и при сбое только логируют исключение. В CSV флаг записи заголовка выставляется ещё до открытия файла, поэтому после временного сбоя следующая запись может создать файл без заголовка. Добавь ограниченные повторы и подтверждай запись пакета и заголовка после успешного сброса. (`.../storage/json_storage.py`:62–97, `.../storage/csv_storage.py`:59–74, 91–121)  
  
• Файлы дня 6 некорректно читаются в штатных сценариях. `JSONStorage` по умолчанию пишет многострочные объекты, хотя формат JSONL требует один объект на строку. Демо читает JSON до сброса буфера, поэтому при первом запуске не видит свежих записей. При повторном запуске CSV получает ещё один заголовок, а чтение через `splitlines()` считает переносы внутри полей отдельными записями. Сделай JSONL построчным по умолчанию, сбрасывай буферы перед чтением, учитывай существующий заголовок CSV и читай файл через `csv.DictReader`. Добавь в демо запись и чтение через PostgreSQL, чтобы показать все три формата. (`.../storage/json_storage.py`:29–35, 55–63, `.../storage/csv_storage.py`:42–44, 91–108, `.../demos/day6_demo.py`:15–29, 78–110)  
  
• После рефакторинга отчёт дня 5 снова теряет URL постоянных ошибок. `HttpClient` передаёт в `execute_with_retry()` замыкание без аргументов, а стратегия ищет URL в `args`. Подтвердил, что после ответа `404` список `permanent_error_urls` остаётся пустым. Передавай URL явно и запрети повтор `PermanentError` в самой стратегии, включая конфигурацию по умолчанию. (`.../http/http_client.py`:152–170, `.../http/retry_strategy.py`:94–99, 162–188)

---
#### Исправлено:
1. Вызов `_process_url` обёрнут во внутренний `try/except`. Исключение перехватывается (ошибка уже залогирована внутри `_process_url`), `finally` внешнего блока корректно освобождает зарезервированный слот и семафор, worker продолжает цикл к следующему URL.

2. Добавлен вызов await `self.init_db()` перед `_ensure_pool()`. Добавлен `json.dumps(row.get("metadata", {}), ensure_ascii=False)` с проверкой на `None`. Убран повторный `async with self._batch_lock`, теперь буфер восстанавливается напрямую: `self._batch = batch + self._batch`.
   
3. Добавлены параметр `with_info`: bool, возвращающий (text, status_code, content_type) если True (default=False - только text). Используется `getattr(response, "headers", {})` для совместимости с тестовыми моками. Добавлена функция `_json_default()` для сериализации `datetime` в ISO 8601 через `json.dumps(default=...)`. (src/http/http_client.py, src/crawler.py, src/storage/json_storage.py)

4. Буфер очищается только после успешной записи на диск. Добавлены ограниченные повторы записи (3 попытки, задержка 0.1с). CSV флаг _header_written устанавливается только после успешной сериализации.Общая логика вынесена в BufferedDataStorage (устранено дублирование между JSON и CSV). (src/storage/json_storage.py, src/storage/csv_storage.py, src/storage/data_storage.py, src/utilis.py)

5. JSONStorage (src/storage/json_storage.py:32): default indent изменён с 2 на None — теперь пишет компактный JSONL (один объект на строку) по умолчанию. CSVStorage (src/storage/csv_storage.py:3, 44-46): _header_written инициализируется на основе существующего файла — предотвращает дублирование заголовка при повторном запуске. Демо (demos/day6_demo.py): Добавлен await json_storage.close() перед чтением JSON (сброс буфера). Чтение CSV через csv.DictReader вместо splitlines(). Добавлена запись и чтение через PostgreSQL (с graceful fallback).

6. URL теперь передаётся явно в execute_with_retry(_single_request, url=url) вместо поиска в args замыкания. (src/http/http_client.py:181)
_should_retry() возвращает False для PermanentError — постоянные ошибки никогда не повторяются. (src/http/retry_strategy.py:94-99)
execute_with_retry принимает именованный параметр url: str = ""; удалён хрупкий поиск URL в args; permanent_error_urls заполняется корректно. (src/http/retry_strategy.py:122-224)
:::
::::