# 📋 Overall Assignment: Asynchronous Web Crawler

## 🎯 **Project Goal**

Develop a high-performance asynchronous web crawler that can efficiently collect data from many web pages in parallel, handle errors, follow crawling etiquette, and save results. All parts of the project must use asynchronous programming in Python (`asyncio, aiohttp`).

## 📋 Overall project concept

You will develop a modular asynchronous crawler that supports:
- 🌐 Parallel downloading of many web pages
- 📄 Parsing HTML content and extracting data
- ⚡️ Concurrency management and request rate limiting
- 🔄 Error handling and automatic retries
- 💾 Saving data to files and databases
- 🤖 Respecting `robots.txt` and delays between requests
- 🔧 Extensibility for different types of websites and data

## 🏗️Key concepts

The project should account for:
- ⚡️ Asynchronous programming (`async/await`)
- 🔄 Concurrency and parallelism
- 💾 Resource management (_connection pooling_)
- ⚠️ Exception handling in an asynchronous context
- 📝 Structured logging
- 🧪 Testing asynchronous code
- ⚡️ Performance and optimization
Each stage builds on the previous functionality, adding complexity and extending the architecture.

## 🛠️ Technology stack

- **asyncio** — the core library for asynchronous programming
- **aiohttp** — an asynchronous HTTP client
- **aiofiles** — asynchronous file operations
- **BeautifulSoup4** or **lxml** — HTML parsing
- **aiosqlite** or **asyncpg** — asynchronous database operations (_optional_)

## 📋 General requirements

1. ⚡️ All network operations must be asynchronous.
2. 🔄 Use connection pooling for HTTP requests.
3. 🚦 Implement rate limiting to follow crawling etiquette.
4. ⚠️ Handle timeouts and network errors.
5. 📝 Log all important events.
6. 🏗️ Organize the code into modules and classes.
7. 🧪 Prepare the code for testing.

## 🎉 Completion criteria

By the end of the 7 days, the crawler should be able to:
- 🌐 Download hundreds of pages concurrently
- 📄 Parse HTML and extract structured data
- ⏰️ Observe delays between requests
- 🔄 Handle errors and retry failed requests
- 💾 Save results to files and/or a database
- 🤖 Work with `robots.txt`
- 📊 Show operational statistics (_successful/failed requests, speed_)