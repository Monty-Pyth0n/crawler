---
Theme: "[[DAY_06 | Data Storage and File Operations]]"
Day: 6
Status: Not started
Last version: v0.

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
| 1      | Install libraries                              | [ ]  |
| 2      | Create the `DataStorage` class                 | [ ]  |
| 3      | Create `JSONStorage`                           | [ ]  |
| 4      | Create `CSVStorage`                            | [ ]  |
| 5      | Create `SQLiteStorage` (or PostgreSQL storage) | [ ]  |
| 6      | Define the data structure                      | [ ]  |
| 7      | Integrate with `AsyncCrawler`                  | [ ]  |
| 8      | Handle storage errors                          | [ ]  |
| 9      | Optimize performance                           | [ ]  |
| 10     | Demonstration                                  | [ ]  |
| 11     | Testing                                        | [ ]  |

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

```tabs
tab: 1

```